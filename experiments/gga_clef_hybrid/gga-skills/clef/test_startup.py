import ast
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

from controller_runtime import load_runtime
from clef.build_budget_experiment import embedded_files
from clef.build_startup_submission import FROZEN, build
from clef.startup import BackgroundHybrid, make_startup_agent


class StartupTest(unittest.TestCase):
    def test_loading_and_failure_do_not_block_original_probe_actions(self):
        release = threading.Event()
        def initialize():
            if not release.wait(timeout=5):
                raise TimeoutError('test initializer was not released')
            raise RuntimeError('test load failure')
        reports = []
        startup = BackgroundHybrid(initialize, lambda status, error: reports.append((status, error)))
        self.addCleanup(release.set)
        runtime = load_runtime()
        runtime['Action'] = lambda tool, params=None: SimpleNamespace(tool=tool, params=params or {})
        agent = make_startup_agent(runtime, startup)()
        image = io.BytesIO()
        Image.new('RGB', (400, 400)).save(image, format='JPEG')
        obs = SimpleNamespace(elapsed_s=0, info={'description': 'test'}, image=image.getvalue(), last_action={})
        first = agent.step(obs, [])
        self.assertFalse(startup.done.is_set())
        self.assertIn(first.tool, ('sequence', 'press_key', 'hold_keys', 'click', 'wait'))
        obs.elapsed_s = 0.2
        self.assertEqual(agent.step(obs, []).tool, 'skip')
        release.set()
        self.assertTrue(startup.done.wait(timeout=5))
        self.assertEqual(startup.error, 'test load failure')
        self.assertEqual(reports[0][0], 'failed')
        obs.elapsed_s = 1.0
        agent.step(obs, [])
        self.assertEqual(agent.probe_index, 2)
        obs.elapsed_s = 0
        agent.step(obs, [])
        self.assertEqual(agent.probe_index, 1)

    def test_handoff_releases_inputs_and_constructs_hybrid_only_once(self):
        class Hybrid:
            def __init__(self):
                self.resets = 0
            def step(self, obs, tools):
                return SimpleNamespace(tool='skip')
            def reset_game(self):
                self.resets += 1
        startup = BackgroundHybrid(lambda: Hybrid, lambda status, error: None)
        self.assertTrue(startup.done.wait(timeout=5))
        runtime = load_runtime()
        runtime['Action'] = lambda tool, params=None: SimpleNamespace(tool=tool, params=params or {})
        agent = make_startup_agent(runtime, startup)()
        self.assertEqual(agent.step(None, []).tool, 'wait')
        hybrid = agent.hybrid
        self.assertEqual(agent.step(None, []).tool, 'skip')
        self.assertIs(agent.hybrid, hybrid)
        agent.reset_game()
        self.assertEqual(hybrid.resets, 1)

    def test_frozen_players_and_prompts_unchanged_and_cells_compile(self):
        before = FROZEN.read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'notebook.ipynb'
            build(output)
            notebook = json.loads(output.read_text())
        self.assertEqual(FROZEN.read_bytes(), before)
        original = embedded_files(json.loads(before))
        modified = embedded_files(notebook)
        self.assertEqual({k: modified[k] for k in original}, original)
        for index, cell in enumerate(notebook['cells']):
            if cell['cell_type'] != 'code':
                continue
            source = ''.join(cell['source'])
            if source.startswith('%%writefile'):
                source = source.split('\n', 1)[1]
            compile(source, f'cell-{index}', 'exec', flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        codes = [''.join(c['source']) for c in notebook['cells'] if c['cell_type'] == 'code']
        serve = codes[-1]
        self.assertIn('server=official_server.GGAInferenceServer()', serve)
        self.assertNotIn('MANAGER.wait_until', serve)
        self.assertNotIn('coach.future.result(', serve)
        self.assertIn("report['supervisor_protocol_valid']=True", serve)
        self.assertIn("assert probe.hybrid.coach.events", serve)
        setup = next(s for s in codes if s.startswith('# Background hybrid loading:'))
        tree = ast.parse(setup)
        # Model waits/loads belong inside initialize_hybrid, never at cell scope.
        self.assertFalse(any(isinstance(node, (ast.While, ast.For)) for node in tree.body))
        self.assertNotIn('HYBRID_EXPERIMENT', '\n'.join(codes))


if __name__ == '__main__':
    unittest.main(verbosity=2)
