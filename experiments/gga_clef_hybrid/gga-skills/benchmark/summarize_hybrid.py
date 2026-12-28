"""Summarize actual GPU experiment results without treating proxies as Kaggle scores."""
import argparse
import collections
import json
import statistics
from pathlib import Path


def summarize(source, destination):
    reports=json.loads(Path(source).read_text())
    measured_fps=[r['game_fps'] for results in reports.values() for r in results]
    fps=round(statistics.median(measured_fps)) if measured_fps else 'unknown'
    lines=['# Actual Qwen + CLEF local-game experiment\n',
           'Development games only; these numbers are not comparable with the reported 0.429 leaderboard score. '
           'The initial screening has one seed and 30 seconds per episode. '
           'All modes use the same game implementation and initial seed.\n',
           '| Mode | Game | Progress | Failures | CLEF median ms | Coach accepted / errors | Applied plan versions |',
           '| --- | --- | ---: | ---: | ---: | --- | ---: |']
    for label,results in reports.items():
        for result in results:
            raw=result['raw']
            statuses=collections.Counter(e['status'] for e in result.get('coach',[]))
            latency=result.get('decision',{}).get('median_latency_s')
            lines.append('| '+ ' | '.join(map(str,[label,result['game'],raw['progress'],raw['failures'],
                          round(latency*1000,1) if latency is not None else 'n/a',
                          str(statuses['accepted'])+' / '+str(statuses['error']),
                          result.get('hybrid',{}).get('plan_version',0)]))+' |')
    lines += ['\nProgress means bricks cleared in Breakout, paddle returns in Pong, and best apples in one life in Snake. '
              'Do not average these raw counts across games. Compare progress jointly with failures and latency.\n',
              'The direct condition is CLEF with its raw action menu. Prompt supplies supervisor instructions and command choices. '
              'Functions allows supervisor-authored/configured code in the CLEF menu. '
              'These conditions test the proposed architecture, not the complete original 0.429 agent.\n',
              f'The measured median game rate is approximately {fps} FPS, with a 5 Hz target input loop. '
              'The competition uses 20 FPS and 5 Hz decisions. '
              'Repeat with multiple seeds and longer episodes before choosing an official submission. '
              'The Qwen server disables its MTP drafter and caps KV tokens to fit alongside CLEF; this changes its latency.\n']
    Path(destination).write_text('\n'.join(lines)+'\n')
    return destination


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('destination')
    args=parser.parse_args()
    print(summarize(args.source,args.destination))
