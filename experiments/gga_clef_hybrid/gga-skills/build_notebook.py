"""Build a standalone Kaggle notebook without changing the downloaded original."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'gga-agent-0-429.ipynb'
OUTPUT = HERE / 'gga-agent-skills.ipynb'


def build():
    notebook = json.loads(SOURCE.read_text())
    library = (HERE / 'skill_library.py').read_text()
    # Locate the definition, not a fixed cell index.
    position = next(i for i, c in enumerate(notebook['cells'])
                    if c['cell_type'] == 'code' and 'class QwenAgent:' in ''.join(c['source']))
    markdown = '''## Reusable controller skills

The coach retrieves two relevant templates from a ten-skill catalog, configures
them using `SKILL: {"name": "...", "params": {...}}` and `CODE: skill`, or edits
their source using the existing `CODE:` mechanism. Skills use the original
controller compiler, dry run, execution budget and fallback behavior.

Includes aim/retreat, threat dodging, paddle following, unlimited-move merge
cycling, collection, lane avoidance, altitude control, simple runner jumping,
bounded grid pathfinding, and target clicking. A 32-archetype approach index
describes familiar mechanics and required extensions; it is not 32 solved games.
Colours and controls must be established from observations. Missing
objects release inputs, then hand back to the actor. Runtime feedback reports
activations, rejections and handbacks, not success probabilities or rewards.
SKILL_REVIEW retains bounded per-game experience. Edited code retains its parent
skill and is included in coach feedback for further revision.

This is a rule-based skill library, not a trained FastDecisionModel. No leaderboard
gain has been measured. The original four sample-game solvers are still enabled;
evaluate the general agent separately to measure generalization.

No additional dataset is needed for this cell. Keep the original notebook's model,
competition and serving-cache inputs attached. Run all cells in order on Kaggle.
'''
    notebook['cells'][position + 1:position + 1] = [
        {'cell_type': 'markdown', 'metadata': {}, 'source': markdown.splitlines(True)},
        {'cell_type': 'code', 'metadata': {}, 'execution_count': None, 'outputs': [],
         'source': (library + '\n\ninstall_skill_layer(globals())\n').splitlines(True)},
    ]
    for cell in notebook['cells']:
        if cell['cell_type'] == 'code':
            cell['outputs'] = []
            cell['execution_count'] = None
    notebook.get('metadata', {}).pop('papermill', None)
    kaggle = notebook.setdefault('metadata', {}).setdefault('kaggle', {})
    kaggle['isGpuEnabled'] = True
    kaggle['accelerator'] = 'nvidiaRtxPro6000'
    # The downloaded notebook pins a CPU container image. Retaining that pin
    # exposes device nodes but omits the injected NVIDIA userspace libraries.
    # Let Kaggle select its current GPU-compatible image instead.
    kaggle.pop('dockerImageVersionId', None)
    preflight = '''# Fail before extracting large caches if this session cannot use CUDA.
import json, subprocess
from pathlib import Path
import torch
gpu_check = subprocess.run(['nvidia-smi'], text=True, capture_output=True)
print(gpu_check.stdout or gpu_check.stderr)
gpu_report = {'torch': torch.__version__, 'compiled_cuda': torch.version.cuda,
              'cuda_available': torch.cuda.is_available(), 'nvidia_smi_code': gpu_check.returncode}
if gpu_report['cuda_available']:
    gpu_report['device'] = torch.cuda.get_device_name(0)
Path('/kaggle/working/gpu-preflight.json').write_text(json.dumps(gpu_report, indent=2))
print('GPU preflight:', gpu_report)
if gpu_check.returncode or not gpu_report['cuda_available']:
    raise RuntimeError('Kaggle GPU runtime is unavailable. Remove inherited container image pins and select RTX Pro 6000.')
'''
    first_code = next(i for i, cell in enumerate(notebook['cells']) if cell['cell_type'] == 'code')
    notebook['cells'].insert(first_code, {
        'cell_type': 'code', 'metadata': {}, 'execution_count': None, 'outputs': [],
        'source': preflight.splitlines(True),
    })
    notebook['cells'][0]['source'] = (
        '# GGA with reusable controller skills\n\n'
        'Modified locally from `gga-agent-0-429.ipynb`. The source notebook reports '
        '0.429; this modified version has not been scored.\n\n'
        + ''.join(notebook['cells'][0]['source'])
    ).splitlines(True)
    OUTPUT.write_text(json.dumps(notebook, indent=1, ensure_ascii=False) + '\n')
    return OUTPUT


if __name__ == '__main__':
    print(build())
