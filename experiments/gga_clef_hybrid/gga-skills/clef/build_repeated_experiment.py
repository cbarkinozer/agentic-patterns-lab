"""Freeze V4 with three matched repeats; preserve the V3 builder and artifacts."""
import json
from pathlib import Path

from clef.build_budget_experiment import build


def build_repeated(seconds=45, seeds=(0, 1), repeats=3):
    if repeats < 3:
        raise ValueError('confirmation requires at least three fixed-seed repeats')
    notebook = json.loads(build(seconds=seconds, seeds=seeds).read_text())
    changed = False
    for cell in notebook['cells']:
        source = ''.join(cell['source'])
        if cell['cell_type'] != 'code' or 'HYBRID_EXPERIMENT' not in source:
            continue
        old = '    for repetition,seed in enumerate(EXPERIMENT_SEEDS):\n'
        if source.count(old) != 1:
            raise ValueError('experiment loop changed; inspect before freezing')
        source = source.replace(old,
            '    EXPERIMENT_REPEATS=' + repr(repeats) + '\n'
            '    schedule=[(repeat,seed) for repeat in range(EXPERIMENT_REPEATS) for seed in EXPERIMENT_SEEDS]\n'
            '    for repetition,(repeat,seed) in enumerate(schedule):\n')
        source = source.replace("str(HYBRID_ROOT/'results'/label)",
                                "str(HYBRID_ROOT/'results'/label/('repeat_'+str(repeat)))")
        source = source.replace('                        results.append(result)\n',
                                "                        result['repeat']=repeat\n                        results.append(result)\n")
        source = source.replace('budget-experiment.json', 'repeated-experiment.json')
        cell['source'] = source.splitlines(True)
        changed = True
    if not changed:
        raise ValueError('missing experiment cell')
    notebook['cells'][0]['source'] = [
        '# Private V4: matched fixed-seed repeats\n\n',
        f'{repeats} repeats per game/seed/arm, {seconds} seconds, seeds {list(seeds)}. '
        'Prompt, legacy functions, and repaired budgeted functions; rotating arm order. '
        'Launch helpers disabled, schema transport disabled. Same-seed repeats measure '
        'end-to-end variation including real-time scheduling. No official submission.\n']
    output = Path(__file__).resolve().parents[1] / 'gga-repeated-experiment.ipynb'
    output.write_text(json.dumps(notebook, indent=1) + '\n')
    return output


if __name__ == '__main__':
    print(build_repeated())
