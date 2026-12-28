import ast
import json
import tempfile
import unittest
from pathlib import Path

from benchmark.summarize_repeated import summarize
from clef.build_repeated_experiment import build_repeated


class RepeatedTests(unittest.TestCase):
    def test_frozen_notebook_has_repeat_identity_and_separate_artifacts(self):
        notebook = json.loads(build_repeated().read_text())
        cells = [''.join(cell['source']) for cell in notebook['cells'] if cell['cell_type'] == 'code']
        for source in cells:
            if source.startswith('%%writefile '):
                source = source.split('\n', 1)[1]
            compile(source, '<notebook>', 'exec', flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        experiment = next(source for source in cells if 'HYBRID_EXPERIMENT' in source)
        self.assertIn('EXPERIMENT_REPEATS=3', experiment)
        self.assertIn("result['repeat']=repeat", experiment)
        self.assertIn('repeated-experiment.json', experiment)
        self.assertIn("'--launch-helper','off'", experiment)
        self.assertNotIn('--coach-json-schema', experiment)

    def test_summary_pairs_repeats_and_rejects_duplicates_or_missing(self):
        reports = {arm: [{'game': 'snake', 'seed': 0, 'repeat': repeat,
                         'raw': {'progress': repeat + offset, 'failures': 1}}
                        for repeat in range(3)]
                   for arm, offset in [('prompt', 0), ('functions', 1), ('budgeted', 2)]}
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'results.json'
            destination = Path(directory) / 'RESULTS.md'
            source.write_text(json.dumps(reports))
            summarize(source, destination)
            self.assertIn('2.000 / 0.000 / 2–2', destination.read_text())
            reports['budgeted'].append(reports['budgeted'][0])
            source.write_text(json.dumps(reports))
            with self.assertRaisesRegex(ValueError, 'duplicate'):
                summarize(source, destination)
            reports['budgeted'] = reports['budgeted'][:2]
            source.write_text(json.dumps(reports))
            with self.assertRaisesRegex(ValueError, 'unmatched'):
                summarize(source, destination)
