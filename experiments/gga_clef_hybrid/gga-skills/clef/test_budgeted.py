import ast
import io
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from controller_runtime import load_runtime
from clef.budgeted import BudgetedPlayer, BudgetCoach, skill_contracts, validate_proposal
from clef.build_budget_experiment import build,embedded_files
from benchmark.run import Coach


def option(name='follow',effect='control',code='def control(s):\n    return "hold ArrowRight"'):
    return {'name':name,'description':'Follow the visible target precisely','code':code,'guards':[],
            'contract':{'purpose':'Follow moving target with current input','when':'Target is visible and identified',
                        'avoid':'Menu or missing target observations','success':'Player follows target position',
                        'failure':'Target disappears or player gets stuck','effect':effect,'lease_s':0.6,'max_eval_ms':30}}


class BudgetedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.runtime=load_runtime()

    def setUp(self):
        self.requests=[]
        def choose(m,p,request,**kwargs):
            self.requests.append(request)
            choices=request['questions']['action']['criteria']
            choice='follow' if 'follow' in choices else 'wait'
            return {'answers':{'action':{'choice':choice,'confidence':0.7}}}
        self.player=BudgetedPlayer((None,None,choose),self.runtime,'test game')
        self.addCleanup(self.player.close)
        self.view=np.zeros((256,256,3),dtype=np.int16)
        stream=io.BytesIO(); Image.new('RGB',(256,256)).save(stream,format='PNG')
        self.frames=[stream.getvalue()]

    def plan(self,options=None):
        return {'plan':{'instructions':'Follow target when suitable; otherwise wait.','options':options or [option()]}}

    def test_real_catalog_bounds_and_invalid_grid(self):
        catalog=skill_contracts()
        self.assertEqual(catalog['grid_path']['parameters']['cols']['max'],12)
        bad=option();bad.pop('code');bad['skill']={'name':'grid_path','params':{'cols':25}}
        with self.assertRaisesRegex(ValueError,'cols'):validate_proposal(self.plan([bad]))

    def test_contracts_unique_and_launch_requires_evidence(self):
        duplicate=option('other')
        with self.assertRaisesRegex(ValueError,'distinct'):validate_proposal(self.plan([option(),duplicate]))
        launch=option('launch',effect='launch');launch['contract']['lease_s']=0
        with self.assertRaisesRegex(ValueError,'stationary'):validate_proposal(self.plan([launch]))
        launch['guards']=[{'kind':'stationary','rgb':[200,40,40]}]
        validate_proposal(self.plan([launch]))

    def states(self,current,previous):
        return (self.runtime['CtlState'](current,previous,{},0,0,''),
                self.runtime['CtlState'](previous,None,{},0,0,''))

    def test_stationary_guard_filters_motion_and_requires_stable_history(self):
        stationary=self.view.copy();stationary[120:126,150:156]=[200,40,40]
        moving=self.view.copy();moving[120:126,180:186]=[200,40,40]
        guard=[{'kind':'stationary','rgb':[200,40,40],'max_w':40,'max_h':40,'stable_s':0.4}]
        current,old=self.states(moving,stationary)
        self.assertFalse(self.player._guard('launch',guard,current,old,0)[0])
        current,old=self.states(stationary,stationary)
        self.assertFalse(self.player._guard('launch',guard,current,old,0.2)[0])
        self.assertTrue(self.player._guard('launch',guard,current,old,0.7)[0])
        current,old=self.states(self.view,stationary)
        self.assertFalse(self.player._guard('launch',guard,current,old,0.8)[0])
        current,old=self.states(stationary,stationary)
        self.assertFalse(self.player._guard('launch',guard,current,old,1)[0])

    def test_lease_commits_current_function_without_extra_clef_requests(self):
        tool=option(code="def control(s):\n    s.mem['calls']=s.mem.get('calls',0)+1\n    return 'hold ArrowRight'")
        self.player.apply(self.plan([tool]),0)
        self.player.step(0,self.frames,self.view,None)
        self.player.decision.future.result(timeout=2)
        self.assertEqual(self.player.functions['follow'].mem,{})
        self.assertEqual(self.player.step(0.2,self.frames,self.view,self.view),'hold ArrowRight')
        self.assertIsNone(self.player.decision.future)
        for now in (0.4,0.6):
            self.assertEqual(self.player.step(now,self.frames,self.view,self.view),'hold ArrowRight')
        self.assertEqual(self.player.functions['follow'].mem,{'calls':3})
        self.assertEqual(self.player.decision.calls,1)
        self.assertEqual(self.player.counts['lease_ticks'],2)
        self.assertNotIn('contracts',self.requests[0]['state']['function_observations'])
        self.assertEqual(self.player.step(1,self.frames,self.view,self.view),'wait 100')
        self.assertEqual(self.player.counts['lease_expirations'],1)

    def test_guard_loss_interrupts_lease_and_scene_cut_releases(self):
        tool=option();tool['guards']=[{'kind':'visible','rgb':[200,40,40]}]
        visible=self.view.copy();visible[120:126,150:156]=[200,40,40]
        self.player.apply(self.plan([tool]),0)
        self.player.step(0,self.frames,visible,None)
        self.player.decision.future.result(timeout=2)
        self.player.step(0.2,self.frames,visible,visible)
        self.assertEqual(self.player.step(0.4,self.frames,self.view,visible),'wait 100')
        self.assertEqual(self.player.counts['lease_aborts'],1)

    def test_low_remaining_time_blocks_new_coach_work(self):
        args=SimpleNamespace(mode='hybrid',hybrid_variant='budgeted',max_calls=4,coach_every=10,max_age=20)
        coach=BudgetCoach(args,'brief',None);self.addCleanup(coach.close)
        with patch.object(coach,'call',return_value=({},{})):
            self.assertIsNone(coach.poll(44,self.frames,{'budget':{'remaining_s':1},'plan_version':0}))
            self.assertEqual(coach.calls,0)
            coach.poll(0,self.frames,{'budget':{'remaining_s':45},'plan_version':0})
            coach.future.result(timeout=2)
            coach.poll(0.2,self.frames,{'budget':{'remaining_s':44},'plan_version':1})
            coach.poll(10,self.frames,{'budget':{'remaining_s':35},'plan_version':1})
            self.assertEqual(coach.calls,1)

    def test_v3_build_contains_all_arms_and_equal_launch_conditions(self):
        notebook=json.loads(build().read_text())
        files=embedded_files(notebook)
        self.assertIn('clef/budgeted.py',files)
        for i,c in enumerate(notebook['cells']):
            if c['cell_type']=='code':
                source=''.join(c['source'])
                if source.startswith('%%writefile'):source=source.split('\n',1)[1]
                compile(source,f'cell-{i}','exec',flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        experiment=next(''.join(c['source']) for c in notebook['cells'] if 'HYBRID_EXPERIMENT' in ''.join(c['source']))
        self.assertIn("'--launch-helper','off'",experiment)
        self.assertIn("('budgeted','hybrid','budgeted')",experiment)
        self.assertIn('EXPERIMENT_SEEDS=[0, 1]',experiment)
        all_code='\n'.join(''.join(c['source']) for c in notebook['cells'] if c['cell_type']=='code')
        self.assertTrue('(13.5 if RERUN else 50) * 60' in all_code,'experimental wait differs; rerun retains strict limit')
        self.assertFalse('threading.Thread(target=precache' in all_code,'duplicate whole-checkpoint prefetch must be absent')

    def test_legacy_supervisor_payload_is_byte_identical_to_frozen_v2(self):
        frozen=json.loads((ROOT.parent/'runs/co_resident_v2/notebook.ipynb').read_text())
        source=embedded_files(frozen)['benchmark/run.py']
        namespace={'__file__':str(ROOT/'benchmark/run.py'),'__name__':'frozen_reference'}
        exec(compile(source,'frozen-v2','exec'),namespace)
        args=SimpleNamespace(mode='hybrid',hybrid_variant='functions',model='test',backend='local',
                             api_base='http://localhost/v1',api_timeout=5)
        captured=[]
        def endpoint(request,timeout):
            captured.append(request.data)
            return io.BytesIO(json.dumps({'choices':[{'message':{'content':'{}'}}]}).encode())
        import urllib.request
        for cls in (namespace['Coach'],Coach):
            coach=cls(args,'same brief',None)
            with patch.object(urllib.request,'urlopen',endpoint):coach.call([b'png'],{'same':'runtime'})
            coach.close()
        self.assertEqual(captured[0],captured[1])


if __name__=='__main__': unittest.main(verbosity=2)
