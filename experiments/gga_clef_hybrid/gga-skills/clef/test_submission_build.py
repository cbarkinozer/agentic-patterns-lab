import ast
import json
import unittest
from pathlib import Path
from build_submission import build_submission


class SubmissionBuildTest(unittest.TestCase):
    def test_shared_gpu_settings_adapter_and_experiment_guard(self):
        original=Path(__file__).resolve().parents[2]/'gga-agent-0-429.ipynb'
        before=original.read_bytes()
        notebook=json.loads(build_submission().read_text())
        self.assertEqual(original.read_bytes(),before)
        codes=[]
        for i,c in enumerate(notebook['cells']):
            if c['cell_type']=='code':
                source=''.join(c['source'])
                codes.append(source)
                if source.startswith('%%writefile'):
                    source=source.split('\n',1)[1]
                compile(source,f'cell-{i}','exec',flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        setup=next(s for s in codes if 'MEMFRAC=0.80' in s)
        self.assertIn('SPEC=False',setup)
        self.assertIn('MAMBA_CACHE=8',setup)
        self.assertIn('"--max-total-tokens", "32768"',setup)
        self.assertIn('MODEL_AGENT = CompetitionHybridAgent','\n'.join(codes))
        experiment=next(s for s in codes if 'HYBRID_EXPERIMENT' in s)
        self.assertIn('if not RERUN:',experiment)
        self.assertIn('snake_reverse',experiment)
        self.assertIn('snake_edges',experiment)
        self.assertIn('GGAInferenceServer().run()',codes[-1])


if __name__=='__main__':
    unittest.main(verbosity=2)
