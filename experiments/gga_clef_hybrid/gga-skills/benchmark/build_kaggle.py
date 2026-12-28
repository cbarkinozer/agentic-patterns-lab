"""Embed the development benchmark into the existing GPU startup notebook."""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from build_notebook import build


def build_benchmark():
    notebook = json.loads(build().read_text())
    end = next(i for i, cell in enumerate(notebook['cells'])
               if 'install_skill_layer(globals())' in ''.join(cell['source']))
    notebook['cells'] = notebook['cells'][:end+1]
    notebook['cells'][0]['source'] = [
        '# GGA GPU development benchmark\n',
        '\nRun the original local Qwen serving stack on Kaggle, then compare idle, '
        'configured skills, and asynchronous coach + skills/code on three public '
        'CC0 browser examples. No OpenRouter or API key is required.\n',
        '\nThis measures a small development proxy, not the official competition '
        'score or unseen-game generalization. The original model/cache/competition '
        'inputs and RTX Pro 6000 accelerator must be attached. Internet stays off.\n',
    ]
    paths = ['skill_library.py', 'controller_runtime.py', 'benchmark/run.py',
             'clef/decision_backend.py', 'clef/hybrid.py']
    paths += [str(path.relative_to(ROOT)) for path in sorted((HERE/'games').iterdir())
              if path.suffix in ('.html', '.md')]
    if (HERE/'sources.json').exists():
        paths.append('benchmark/sources.json')
    files = {path: (ROOT/path).read_text() for path in paths}
    export = (
        'from pathlib import Path\nimport json\n'
        'BENCH_ROOT = Path("/kaggle/working/gga-skills")\n'
        'BENCH_FILES = json.loads(' + repr(json.dumps(files)) + ')\n'
        'for relative, content in BENCH_FILES.items():\n'
        '    destination = BENCH_ROOT / relative\n'
        '    destination.parent.mkdir(parents=True, exist_ok=True)\n'
        '    destination.write_text(content)\n'
        'print("Embedded benchmark files written:", len(BENCH_FILES))\n'
    )
    run = '''# Configuration: 18 x 60-second episodes, plus original model startup.
BENCH_SECONDS = 60
BENCH_SEEDS = [0, 1]
BENCH_MODES = ['idle', 'skills', 'coach']

import importlib.util
import sys
import urllib.request

if chromium.wait():
    raise RuntimeError('Chromium setup failed; inspect the original setup output')
MANAGER.wait_until(SERVE_AT_S)
with urllib.request.urlopen(FLASH_URL + '/v1/models', timeout=10) as response:
    print('Local model server ready:', response.status)

sys.path.insert(0, str(BENCH_ROOT))
spec = importlib.util.spec_from_file_location('gga_live_benchmark', BENCH_ROOT / 'benchmark/run.py')
benchmark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmark)

for mode in BENCH_MODES:
    args = benchmark.parser().parse_args([
        '--backend', 'local', '--model', SERVED_MODEL_NAME,
        '--api-base', FLASH_URL + '/v1', '--mode', mode,
        '--seconds', str(BENCH_SECONDS),
        '--seeds', *[str(seed) for seed in BENCH_SEEDS],
        '--output', str(BENCH_ROOT / 'benchmark/results' / mode),
    ])
    # Pass the real notebook runtime; no GPU/transport stubs are used here.
    await benchmark.main(args, runtime=globals())

reports = {}
for mode in BENCH_MODES:
    report_path = BENCH_ROOT / 'benchmark/results' / mode / 'results.json'
    reports[mode] = json.loads(report_path.read_text())
summary = {'kind': 'development proxy; not Kaggle score', 'conditions': reports}
summary_path = Path('/kaggle/working/gga-benchmark-results.json')
summary_path.write_text(json.dumps(summary, indent=2))
for mode, report in reports.items():
    print(mode, 'mean proxy index:', round(report['mean_proxy_index'], 4))
print('Download:', summary_path)
'''
    notebook['cells'] += [
        {'cell_type': 'markdown', 'metadata': {}, 'source': [
            '## Public example benchmark\n\n',
            'Breakout, Pong and Snake are CC0 examples by Steven Lambert '
            '(straker). The notebook embeds their source and provenance. '
            'Game loops target 60 Hz while the controller targets 5 Hz. '
            'Pong has a fixed automatic opponent. Only the scorer reads '
            'game state; the agent gets screenshots and controls.\n\n',
            'Idle is the do-nothing baseline. Skills uses manually configured '
            'paddle examples and intentionally has no Snake controller. Coach '
            'adds asynchronous local model requests and may configure skills '
            'or write controllers. Results are reported separately; '
            'the hand-configured skills are not a zero-shot baseline.\n\n',
            'This notebook runs a compact JSON coach protocol rather than '
            'the original full stateful coach/actor protocol. It tests the '
            'runtime and skill concept, not a complete original-versus-modified '
            'competition-agent ablation.\n',
        ]},
        {'cell_type': 'code', 'metadata': {}, 'execution_count': None, 'outputs': [], 'source': export.splitlines(True)},
        {'cell_type': 'code', 'metadata': {}, 'execution_count': None, 'outputs': [], 'source': run.splitlines(True)},
    ]
    output = ROOT/'gga-kaggle-benchmark.ipynb'
    output.write_text(json.dumps(notebook, indent=1, ensure_ascii=False)+'\n')
    return output


if __name__ == '__main__':
    print(build_benchmark())
