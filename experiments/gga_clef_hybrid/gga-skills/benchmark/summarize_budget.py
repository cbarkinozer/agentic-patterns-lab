"""Matched V3 summaries. No cross-genre raw-count average or Kaggle prediction."""
import argparse
import collections
import json
import statistics
from pathlib import Path


def summarize(source,destination):
    reports=json.loads(Path(source).read_text())
    indexes={arm:{(r['game'],r['seed']):r for r in results} for arm,results in reports.items()}
    if set(indexes)!={'prompt','functions','budgeted'}:
        raise ValueError('requires all three completed arms')
    if any(len(reports[arm])!=10 or len(index)!=10 for arm,index in indexes.items()):
        raise ValueError('requires ten distinct game/seed episodes per arm')
    keys=sorted(set.intersection(*(set(index) for index in indexes.values()))) if indexes else []
    if len(keys)!=10:
        raise ValueError('game/seed sets do not match')
    arms=list(reports)
    lines=['# V3 matched real-model results\n',
           'Actual Qwen supervisor + pinned CLEF head, Kaggle RTX Pro 6000. '
           '45 seconds per episode, seeds 0/1, 20 FPS / target 5 Hz. '
           'All automatic launch helpers OFF. Development progress is not a Kaggle score.\n',
           'Cells are **progress / failures**, in seed order. Units differ by game.\n',
           '| Game | '+ ' | '.join(arms)+' |','| --- | '+' | '.join('---' for _ in arms)+' |']
    games=sorted({game for game,_ in keys})
    for game in games:
        values=[]
        for arm in arms:
            values.append('; '.join(str(indexes[arm][key]['raw']['progress'])+' / '+str(indexes[arm][key]['raw']['failures'])
                                    for key in keys if key[0]==game))
        lines.append('| '+game+' | '+' | '.join(values)+' |')
    lines+=['\nBreakout progress is bricks, Pong is returns, Snake is best apples in one life.\n',
            '## Paired directional outcomes\n',
            'Progress is the primary outcome. Fewer failures are secondary: an '
            'agent that never launches and makes zero progress must not be called '
            'better for avoiding deaths. Counts are descriptive; two seeds/five '
            'related examples do not establish significance or generalization.\n']
    for reference in ('prompt','functions'):
        outcomes=collections.Counter()
        for key in keys:
            old=indexes[reference][key]['raw'];new=indexes['budgeted'][key]['raw']
            p=new['progress']-old['progress'];f=new['failures']-old['failures']
            result='progress_gain' if p>0 else 'progress_loss' if p<0 else 'equal_progress'
            outcomes[result]+=1
            if p==0 and new['progress']>0 and f<0:outcomes['fewer_failures_at_equal_positive_progress']+=1
            if p==0 and new['progress']==0:outcomes['zero_progress_both']+=1
        lines.append('- Budgeted versus '+reference+': '+', '.join(str(outcomes[k])+' '+k for k in
                     ('progress_gain','progress_loss','equal_progress','fewer_failures_at_equal_positive_progress','zero_progress_both'))+'.')
    lines+=['\n## Cost, latency and execution\n',
            '| Arm | Coach calls | Failed replies / plans | CLEF calls | Median episode CLEF latency (ms) | Largest tick gap (s) |',
            '| --- | ---: | ---: | ---: | ---: | ---: |']
    for arm,results in reports.items():
        invalid=sum(sum(e.get('status')=='error' for e in r['coach'])+
                    sum(e.get('event')=='reject' for e in r['events']) for r in results)
        medians=[r['decision']['median_latency_s'] for r in results if r['decision']['median_latency_s'] is not None]
        lines.append('| '+' | '.join(map(str,[arm,sum(r['api_calls'] for r in results),invalid,
            sum(r['decision']['calls'] for r in results),round(statistics.median(medians)*1000,1) if medians else 'n/a',
            max(r['max_tick_gap_s'] for r in results)]))+' |')
    counts=collections.Counter()
    for result in reports.get('budgeted',[]):counts.update(result.get('hybrid',{}).get('counters',{}))
    lines+=['\nBudgeted runtime counters (candidate checks and executions have different denominators):\n',
            '```json',json.dumps(dict(counts),indent=2),'```',
            '\nFailed replies/plans combine reply-validation/transport errors and plan-activation rejections. '
            'V3 performs parameter checks earlier, so API error counts alone are not comparable. '
            'Reported CLEF latency is the median of per-episode medians, not a pooled latency. '
            'Coach/decision warmup is excluded. Each variant shares the same maximum coach '
            'allowance; V3 may use fewer calls. Components changed together, so their '
            'individual causal effects remain unknown.\n',
            'No official submission was made; the reported 0.429 starting score has '
            'not been reproduced or exceeded by this local-game evaluation.\n']
    Path(destination).write_text('\n'.join(lines)+'\n')
    return destination


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source');parser.add_argument('destination')
    args=parser.parse_args()
    print(summarize(args.source,args.destination))
