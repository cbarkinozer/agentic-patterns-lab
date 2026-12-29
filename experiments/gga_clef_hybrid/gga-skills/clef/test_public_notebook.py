import ast
import json
import tempfile
import unittest
from pathlib import Path

from clef.build_budget_experiment import embedded_files
from clef.build_public_notebook import SCORED, build, code_sources


class PublicNotebookTest(unittest.TestCase):
    def test_reading_edition_keeps_scored_code_and_original_attribution(self):
        before = SCORED.read_bytes()
        scored = json.loads(before)
        with tempfile.TemporaryDirectory() as directory:
            notebook = build(directory)
            self.assertEqual(code_sources(notebook), code_sources(scored))
            self.assertEqual(SCORED.read_bytes(), before)
            for index, source in enumerate(code_sources(notebook)):
                if source.startswith('%%writefile'):
                    source = source.split('\n', 1)[1]
                compile(source, f'public-cell-{index}', 'exec', flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
            prose = '\n'.join(''.join(c['source']) for c in notebook['cells'] if c['cell_type'] == 'markdown')
            for cell in scored['cells']:
                if cell['cell_type'] == 'markdown':
                    self.assertIn(''.join(cell['source']), prose)
            self.assertIn('0.255', prose)
            self.assertIn('not reproduced in our environment', prose)
            self.assertIn('already had actor–coach', prose)
            self.assertIn('not an isolated', prose)
            files = embedded_files(scored)
            for path in (Path(directory) / 'src').rglob('*.py'):
                name = str(path.relative_to(Path(directory) / 'src'))
                self.assertEqual(path.read_text(), files[name])
            metadata = json.loads((Path(directory) / 'kernel-metadata.json').read_text())
            self.assertFalse(metadata['is_private'])
            self.assertEqual(metadata['kernel_sources'], ['ozertuu/gga-0-414-sglang-cache-builder',
                                                          'cbarkinozer/gga-clef-flash-cache'])
            self.assertTrue(all(not c['outputs'] for c in notebook['cells'] if c['cell_type'] == 'code'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
