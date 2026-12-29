"""Publish a reading edition without changing the scored executable cells."""
import copy
import hashlib
import json
from pathlib import Path

EXPERIMENT = Path(__file__).resolve().parents[2]
SCORED = EXPERIMENT / 'runs/startup_v5/notebook.ipynb'

INTRO = '''# Qwen thinks. CLEF chooses. Functions act.

A real-time GGA experiment · **0.255 public score** · one scored submission

This is a working supervisor–player experiment, shared for others to inspect
and improve. It has **not demonstrated an improvement** over its starting
notebook, and is not presented as a leading solution.

| Agent | Public score | Evidence |
| :--- | ---: | :--- |
| This hybrid | **0.255** | Submission **60647540**, executable version **2** |
| Starting notebook | 0.429 | Reported by its author; not reproduced in our environment |

The published reading edition preserves every executable cell from scored
version 2. Changes are explanations and collapsed source cells only; this
edition has not been submitted again.

## The instinct

A game keeps moving while a model thinks. Our hypothesis is that strategy,
immediate selection and deterministic execution benefit from different loops:

| Role | Work |
| :--- | :--- |
| **Qwen supervisor** | Infer rules, select skills, write functions and revise the menu |
| **CLEF player** | Choose a behavior from that menu using recent screenshots and function previews |
| **Function runtime** | Execute the chosen behavior on the newest frame; compile keyboard/mouse input |

Familiar mechanics supply starting templates, not fixed assumptions about a
custom game. The supervisor can tune colors and controls, edit code, or switch
approach as observations change. Successful compilation is not proof of good play.

The core call sequence, simplified here by omitting error handling and input
compilation, is:

```python
proposal = coach.poll(now, frames, feedback)
if proposal is not None:
    player.apply(proposal, now, samples, tracker)
command = player.step(now, frames, view, previous, tracker)
```

Inside `player.step`, functions are previewed, CLEF chooses, and the selected
function runs again on fresh pixels. CLEF uses its released trained decision
head; we did not train a new model. Both model requests run asynchronously.
Invalid plans retain the previous policy; stale decisions are discarded.

## What this result does and does not tell us

The hybrid completed an official evaluation. It scored **0.174 below** the
starting notebook's reported result. Without a matched baseline rerun, that
gap cannot identify CLEF's contribution. We have not established a speed gain,
generalization gain, or superiority to a controller-only player.

Our separate 90-episode development study used five small game variants, two
seeds and three repeats. Its budget-aware extension showed no consistent
advantage over the simpler function player; **that extension is not the player
scored here**. These examples are not the hidden competition games.

The four public practice games still use inherited scripted solvers. Their
contribution is part of the aggregate public score, so **0.255 is not an isolated
CLEF score**. Early-server validation passed at 97.5 seconds; both models took
about 32.9 minutes to finish loading in the development run. Startup probes keep
the server responsive, but late model readiness may hurt initial games. The
official rerun's detailed startup trace and per-game scores are unavailable.

The next useful tests are a matched original baseline, a controller-only
ablation, and repeated runs under the same budget. Potential remains a hypothesis.

## Reproduce and read

Copy this notebook with its attached sources, select **RTX Pro 6000**, keep
evaluation internet off, and run all cells. Save & Run writes a placeholder;
an official competition submission starts a separate scored evaluation.

Infrastructure cells are collapsed for readability, not removed. Expand them
to inspect the full implementation. The notebook exports the core modules to
`/kaggle/working/hybrid/`: start with `clef/competition_agent.py`, then
`clef/hybrid.py`, `clef/decision_backend.py` and `clef/startup.py`. CPU mocks and
startup smoke checks establish plumbing, not model quality.
'''

CREDITS = '''## Credits and scope of the contribution

The starting agent **already had actor–coach behavior and generated Python
controllers**. We are not claiming those ideas, the models, or a first-of-its-kind
architecture. Our experiment adds CLEF selection over a supervisor-defined menu
of skills/functions, the integration and the evaluations described above.

| Source | Contribution retained or used |
| :--- | :--- |
| [ozertuu / GGA Agent 0.429+](https://www.kaggle.com/code/ozertuu/gga-agent-0-429) | Starting notebook and integration; original reference score |
| [nihilisticneuralnet / QwenFN agent](https://www.kaggle.com/code/nihilisticneuralnet/gga-qwenfn-agent) | General-agent runtime and controller machinery |
| [lightningv08 / background coach](https://www.kaggle.com/code/lightningv08/0-294-qwen3-8-flash-next-125b-background-coach) | Upstream asynchronous coach lineage |
| [Tong Hui Kang / GGA Public Solver](https://www.kaggle.com/code/huikang/gga-public-solver) | Scripted public-practice solvers |
| [dfranzen / Pennyroyal](https://www.kaggle.com/datasets/dfranzen/pennyroyal-v253) and [ozertuu / serving cache](https://www.kaggle.com/code/ozertuu/gga-0-414-sglang-cache-builder) | Quantized Qwen serving environment and cache |
| [Cloudflare / CLEF-Flash](https://huggingface.co/Cloudflare/clef-flash) | Released 9B decision model and trained joint schema head; Apache-2.0 |

The inherited notebook also credits kindasomethin, kozykappa, Tufa Labs' Duck
harness and John Pezzulli's Pennyroyal work. Its source comments and original
notes are retained below. Qwen weights, CLEF weights, serving packages and copied
code retain their respective licenses/notices; this notebook does not relicense
third-party material or claim ownership of it.
'''


def markdown(text):
    return {'cell_type': 'markdown', 'metadata': {}, 'source': text.splitlines(True)}


def code_sources(notebook):
    return [''.join(c['source']) for c in notebook['cells'] if c['cell_type'] == 'code']


def build(destination):
    destination = Path(destination)
    source = json.loads(SCORED.read_text())
    notebook = copy.deepcopy(source)
    historical = '\n\n'.join(''.join(c['source']) for c in source['cells'] if c['cell_type'] == 'markdown')
    appendix = ('<details>\n<summary>Historical notebook notes and original credits</summary>\n\n'
                'These notes are preserved for attribution and history. They describe earlier '
                'versions and are not current claims about this hybrid. The result above is '
                'the result for this experiment.\n\n' + historical + '\n\n</details>\n')
    code = [copy.deepcopy(c) for c in source['cells'] if c['cell_type'] == 'code']
    for cell in code:
        cell['outputs'], cell['execution_count'] = [], None
        cell.setdefault('metadata', {}).update({'collapsed': True, 'jupyter': {'source_hidden': True}})
    notebook['cells'] = [markdown(INTRO), markdown(CREDITS), markdown(appendix),
                         markdown('## Full implementation\n\nRun these cells in order. All executable source is unchanged from scored version 2.\n')] + code
    notebook['metadata'].pop('papermill', None)
    if code_sources(notebook) != code_sources(source):
        raise ValueError('Publication must preserve all scored executable cells')
    destination.mkdir(parents=True, exist_ok=True)
    (destination / 'notebook.ipynb').write_text(json.dumps(notebook, indent=1) + '\n')
    metadata = json.loads((SCORED.parent / 'kernel-metadata.json').read_text())
    metadata.update(id='cbarkinozer/gga-qwen-clef-function-player-0-255',
                    title='GGA: Qwen + CLEF Function Player | 0.255', is_private=False)
    (destination / 'kernel-metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
    # Readable source files are a view of the tested embedded package, not a rewrite.
    from clef.build_budget_experiment import embedded_files
    files = embedded_files(source)
    selected = ['clef/competition_agent.py', 'clef/hybrid.py', 'clef/decision_backend.py',
                'clef/startup.py', 'skill_library.py', 'controller_runtime.py', 'benchmark/run.py']
    for name in selected:
        path = destination / 'src' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(files[name])
    hashes = {name: hashlib.sha256(files[name].encode()).hexdigest() for name in selected}
    manifest = {'status': 'prepared', 'kernel': metadata['id'], 'scored_version': 2,
                'submission_ref': 60647540, 'public_score': 0.255,
                'publication_method': 'Quick Save; prose/metadata only, no new evaluation',
                'executable_cells': len(code), 'executable_cells_unchanged': True,
                'scored_notebook_sha256': hashlib.sha256(SCORED.read_bytes()).hexdigest(),
                'public_notebook_sha256': hashlib.sha256((destination / 'notebook.ipynb').read_bytes()).hexdigest(),
                'source_sha256': hashes}
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return notebook


if __name__ == '__main__':
    build(EXPERIMENT / 'public')
