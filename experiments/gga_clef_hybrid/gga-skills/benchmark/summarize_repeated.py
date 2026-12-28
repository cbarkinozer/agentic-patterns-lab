"""Summarize matched repeats without pooling different games' score units."""
import argparse
import json
import statistics
from pathlib import Path


def describe(values):
    return f'{statistics.mean(values):.3f} / {statistics.stdev(values):.3f} / {min(values):g}–{max(values):g}'


def summarize(source, destination):
    reports = json.loads(Path(source).read_text())
    if set(reports) != {'prompt', 'functions', 'budgeted'}:
        raise ValueError('requires three completed arms')
    indexes = {}
    for arm, episodes in reports.items():
        index = {}
        for result in episodes:
            key = (result['game'], result['seed'], result['repeat'])
            if key in index:
                raise ValueError('duplicate episode')
            index[key] = result
        indexes[arm] = index
    keys = set(indexes['budgeted'])
    if not keys or any(set(index) != keys for index in indexes.values()):
        raise ValueError('unmatched or empty episode sets')
    groups = sorted({(game, seed) for game, seed, _ in keys})
    repeat_sets = [{repeat for g, s, repeat in keys if (g, s) == group} for group in groups]
    if len(repeat_sets[0]) < 3 or any(repeats != repeat_sets[0] for repeats in repeat_sets):
        raise ValueError('requires at least three identical repeat sets per game/seed')
    lines = ['# V4 repeated development results', '',
             'Cells: mean / sample SD / range. These are real-time end-to-end repeats, not Pass@3 or an official Kaggle score.', '',
             '| Game / seed | Metric | Prompt | Functions | Budgeted |',
             '| --- | --- | --- | --- | --- |']
    for game, seed in groups:
        group_keys = sorted(key for key in keys if key[:2] == (game, seed))
        for metric in ('progress', 'failures'):
            values = [describe([indexes[arm][key]['raw'][metric] for key in group_keys])
                      for arm in ('prompt', 'functions', 'budgeted')]
            lines.append(f'| {game} / {seed} | {metric} | ' + ' | '.join(values) + ' |')
    lines += ['', '| Game / seed | Paired budgeted − prompt progress | Paired budgeted − functions progress |',
              '| --- | --- | --- |']
    for game, seed in groups:
        group_keys = sorted(key for key in keys if key[:2] == (game, seed))
        values = [describe([indexes['budgeted'][key]['raw']['progress'] - indexes[arm][key]['raw']['progress']
                            for key in group_keys]) for arm in ('prompt', 'functions')]
        lines.append(f'| {game} / {seed} | ' + ' | '.join(values) + ' |')
    lines += ['', 'Progress is primary; fewer deaths with zero progress do not establish improvement. '
              'No raw score pooling across games. Pairing uses the frozen game/seed/repeat; '
              'model and scheduler randomness are not controlled. Three repeats provide limited precision. '
              'This comparison does not isolate individual repairs or establish a V3-to-V4 causal effect.']
    Path(destination).write_text('\n'.join(lines) + '\n')
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('destination')
    args = parser.parse_args()
    print(summarize(args.source, args.destination))
