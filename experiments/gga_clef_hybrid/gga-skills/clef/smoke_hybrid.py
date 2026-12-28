"""Live browser integration with MOCKED models. Not a CLEF quality measurement."""
import asyncio
import json
import sys
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'benchmark'))
import run as benchmark
from controller_runtime import load_runtime
from skill_library import render_skill
from playwright.async_api import async_playwright


async def smoke():
    output = ROOT/'benchmark/results/hybrid-mocked-live'
    output.mkdir(parents=True,exist_ok=True)
    args = benchmark.parser().parse_args([
        '--mode','hybrid','--backend','local','--model','mock-supervisor',
        '--seconds','5','--seeds','0','--games','breakout',
        '--coach-every','3','--max-calls','2','--output',str(output),
    ])
    requests = []
    def supervise(coach,frames,feedback):
        assert 'raw' not in feedback and 'progress' not in feedback
        requests.append(feedback)
        time.sleep(0.35)  # Real game must keep moving during this request.
        spec = benchmark.GAMES['breakout']['skill']
        option = {'name':'follow_ball','description':'Track the visible ball with the paddle'}
        if len(requests) == 1:
            option['skill'] = spec
        else:
            # Exercise an actual code replacement, not just text instructions.
            option['code'] = render_skill(spec['name'],dict(spec['params'],deadband=10))
        return {'plan':{'instructions':'Keep the ball in play. Follow it when visible; otherwise wait.',
                        'options':[option]},
                'review':{'decision':'edit' if len(requests)>1 else 'switch',
                          'evidence':'MOCK supervisor: exercising the update protocol, no quality claim.'}}, {'mock':True}

    def choice(model,processor,request,**kwargs):
        time.sleep(0.025)
        options = request['questions']['action']['criteria']
        selected = 'follow_ball' if 'follow_ball' in options else 'wait'
        return {'answers':{'action':{'choice':selected,'confidence':0.5}},'usage':{'mock':True}}

    runtime = load_runtime()
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True,args=['--mute-audio'])
        try:
            with patch.object(benchmark.Coach,'call',supervise):
                result = await benchmark.run_episode(browser,args,runtime,'breakout',0,output,(None,None,choice))
        finally:
            await browser.close()
    result['model'] = 'MOCK choice head; no CLEF model loaded'
    result['backend'] = 'mock'
    assert result['hybrid']['plan_version'] == 2, result['events']
    assert len(requests) == 2
    assert result['ticks_while_coach_pending'] > 0
    assert result['ticks_while_coach_pending'] <= result['ticks']
    assert result['raw']['frames'] > result['ticks']*5
    assert result['hybrid']['function_sources']['follow_ball'].startswith('P = ')
    report = {'kind':'live browser integration, BOTH MODELS MOCKED; not a gameplay-quality benchmark',
              'results':[result]}
    (output/'results.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'ticks':result['ticks'],'game_fps':result['game_fps'],
                      'max_tick_gap_s':result['max_tick_gap_s'],
                      'applied_plan_versions':result['hybrid']['plan_version'],
                      'ticks_while_model_pending':result['ticks_while_coach_pending'],
                      'report':str(output/'results.json')}))


if __name__ == '__main__':
    asyncio.run(smoke())
