"""Eight-second live-browser check with BOTH models mocked; CPU only."""
import asyncio
import json
import sys
import time
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from benchmark import run
from clef.budgeted import BudgetCoach
from controller_runtime import load_runtime


async def smoke():
    output=ROOT/'benchmark/results/budgeted-mocked-live'
    output.mkdir(parents=True,exist_ok=True)
    args=run.parser().parse_args(['--mode','hybrid','--hybrid-variant','budgeted',
        '--backend','local','--model','mock-supervisor','--launch-helper','off',
        '--game-fps','20','--seconds','8','--games','breakout','--max-calls','2'])
    def supervise(coach,frames,feedback):
        assert 'raw' not in feedback
        time.sleep(0.2)
        return {'plan':{'instructions':'Track visible ball; otherwise release.', 'options':[{
            'name':'follow_ball','description':'Move paddle to track the visible ball',
            'skill':run.GAMES['breakout']['skill'],
            'guards':[{'kind':'visible','rgb':[211,211,211],'max_w':40,'max_h':40}],
            'contract':{'purpose':'Track the ball with the controlled paddle',
                'when':'One visible ball and a controlled paddle', 'avoid':'Menus or lost ball observations',
                'success':'Paddle approaches the ball intercept', 'failure':'Ball is lost or paddle becomes stuck',
                'effect':'control','lease_s':0.6,'max_eval_ms':30}}]}}, {'mock':True}
    def choose(m,p,request,**kwargs):
        time.sleep(0.02)
        options=request['questions']['action']['criteria']
        choice='follow_ball' if 'follow_ball' in options else 'space' if 'space' in options else 'wait'
        return {'answers':{'action':{'choice':choice,'confidence':0.5}}}
    async with run.async_playwright() as pw:
        browser=await pw.chromium.launch(headless=True,args=['--mute-audio'])
        try:
            with patch.object(BudgetCoach,'call',supervise):
                result=await run.run_episode(browser,args,load_runtime(),'breakout',0,output,(None,None,choose))
        finally:await browser.close()
    result['model']='MOCK decision head; no CLEF loaded'
    result['coach_model']='MOCK supervisor'
    counters=result['hybrid']['counters']
    assert result['hybrid']['plan_version']>0
    assert counters.get('lease_ticks',0)>0,counters
    assert counters.get('function_executions',0)>0,counters
    assert result['raw']['frames']>70
    (output/'results.json').write_text(json.dumps({'kind':'BOTH MODELS MOCKED; live browser plumbing only','results':[result]},indent=2)+'\n')
    print(json.dumps({'fps':result['game_fps'],'ticks':result['ticks'],'counters':counters,'decision_calls':result['decision']['calls']}))


if __name__=='__main__':asyncio.run(smoke())
