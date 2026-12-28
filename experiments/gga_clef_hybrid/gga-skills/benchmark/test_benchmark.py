import ast
import asyncio
import json
import io
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import run
from build_kaggle import build_benchmark


class BenchmarkTest(unittest.TestCase):
    def test_scoring_anchors_and_rate_cap(self):
        for game in run.GAMES:
            source = run.instrument(game, 7)
            self.assertIn('window.__bench =', source)
            self.assertIn('window.__bench.frames++', source)
            self.assertIn('1000/60', source)
            self.assertIn('benchSeed = 7', source)
            self.assertNotIn('new Audio', source)
        self.assertIn('window.__bench.total = bricks.length', run.instrument('breakout', 1))
        self.assertIn('window.__bench.returns++', run.instrument('pong', 1))

    def test_background_coach_returns_without_waiting(self):
        args = SimpleNamespace(mode='mock', mock_delay=0.1, max_age=2,
                               max_calls=1, coach_every=20)
        coach = run.Coach(args, 'brief', None)
        start = time.monotonic()
        self.assertIsNone(coach.poll(0, [b'png'], {}))
        self.assertLess(time.monotonic()-start, 0.05)
        while not coach.future.done():
            time.sleep(0.01)
        result = coach.poll(0.2, [], {})
        self.assertEqual(result['action'], 'tap Space')
        self.assertEqual(coach.calls, 1)
        self.assertEqual(coach.events[-1]['status'], 'accepted')
        coach.close()

    def test_stale_reply_is_discarded(self):
        args = SimpleNamespace(mode='mock', mock_delay=0, max_age=1,
                               max_calls=1, coach_every=20)
        coach = run.Coach(args, 'brief', None)
        coach.poll(0, [], {})
        coach.future.result()
        self.assertIsNone(coach.poll(3, [], {}))
        self.assertEqual(coach.events[-1]['status'], 'stale')
        coach.close()

    def test_kaggle_notebook_syntax_and_embedded_assets(self):
        path = build_benchmark()
        notebook = json.loads(path.read_text())
        self.assertTrue(notebook['metadata']['kaggle']['isGpuEnabled'])
        self.assertFalse(notebook['metadata']['kaggle']['isInternetEnabled'])
        cells = notebook['cells']
        self.assertIn("'--backend', 'local'", ''.join(cells[-1]['source']))
        self.assertNotIn('GGAInferenceServer().run()', ''.join(cells[-1]['source']))
        self.assertIn('benchmark/games/snake.html', ''.join(cells[-2]['source']))
        for i, cell in enumerate(cells):
            if cell['cell_type'] == 'code':
                source = ''.join(cell['source'])
                if source.startswith('%%writefile'):
                    source = source.split('\n', 1)[1]
                compile(source, f'cell-{i}', 'exec', flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)

    def test_empty_command_preserves_input_and_wait_releases(self):
        events = []
        class Keyboard:
            async def down(self, key):
                events.append(('down', key))
            async def up(self, key):
                events.append(('up', key))
        page = SimpleNamespace(keyboard=Keyboard())
        runtime = {'parse_program': lambda command: [{'keys': ['ArrowLeft']}] if command.startswith('hold') else [{}]}
        inputs = run.Inputs(page, runtime, 400, 500)
        async def check():
            await inputs.apply('hold ArrowLeft')
            await inputs.apply('')
            self.assertEqual(events, [('down', 'ArrowLeft')])
            await inputs.apply('wait 100')
            self.assertEqual(events[-1], ('up', 'ArrowLeft'))
        asyncio.run(check())

    def test_mouse_hold_moves_to_canvas_coordinates_and_wait_releases(self):
        events = []
        class Mouse:
            async def move(self,x,y): events.append(('move',x,y))
            async def down(self,button): events.append(('down',button))
            async def up(self,button): events.append(('up',button))
        runtime = {'parse_program':lambda command: [{'buttons':['left'],'xy':(999,999)}] if command.startswith('hold') else [{}]}
        inputs = run.Inputs(SimpleNamespace(mouse=Mouse()),runtime,400,500,(8,12))
        async def check():
            await inputs.apply('hold Mouse 999 999')
            await inputs.apply('')
            await inputs.apply('wait 100')
        asyncio.run(check())
        self.assertEqual(events,[('move',408,512),('down','left'),('up','left')])

    def test_hybrid_coach_uses_plan_protocol_without_direct_action(self):
        args=SimpleNamespace(mode='hybrid',model='local-model',backend='local',
                             api_base='http://localhost:8001/v1',api_timeout=5)
        coach=run.Coach(args,'snake rules',None)
        self.addCleanup(coach.close)
        proposal={'plan':{'instructions':'Avoid reversal','options':[
            {'name':'turn_left','description':'Turn left when safe','command':'tap ArrowLeft'}]}}
        seen=[]
        def endpoint(request,timeout):
            seen.append(json.loads(request.data))
            return io.BytesIO(json.dumps({'choices':[{'message':{'content':json.dumps(proposal)}}]}).encode())
        with patch.object(run.urllib.request,'urlopen',endpoint):
            result,_=coach.call([b'png'],{'plan_version':0})
        self.assertEqual(result,proposal)
        self.assertIn('CLEF-Flash is the real-time player',seen[0]['messages'][0]['content'])
        self.assertEqual(seen[0]['max_tokens'],2600)


if __name__ == '__main__':
    unittest.main(verbosity=2)
