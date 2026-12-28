import io
import json
import sys
import threading
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from controller_runtime import load_runtime
from hybrid import HybridPlayer, validate_proposal, check_command


class HybridTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runtime = load_runtime()

    def setUp(self):
        self.requests = []
        self.choice = 'track'
        def model(m,p,request,**kwargs):
            self.requests.append(request)
            return {'answers':{'action':{'choice':self.choice,'confidence':0.7}}}
        self.player = HybridPlayer((None,None,model),self.runtime,'paddle game')
        self.addCleanup(self.player.close)
        stream = io.BytesIO()
        Image.new('RGB',(256,256)).save(stream,format='PNG')
        self.frames = [stream.getvalue()]
        self.view = np.zeros((256,256,3),dtype=np.int16)

    def plan(self, code=None):
        option = {'name':'track','description':'Follow target'}
        if code is None:
            option['skill'] = {'name':'paddle_follow','params':{'target_rgb':[200,40,40]}}
        else:
            option['code'] = code
        return {'plan':{'instructions':'Track the target only when visible; otherwise wait.',
                        'options':[option]}}

    def finish(self, now=0.2, view=None):
        self.player.decision.future.result(timeout=2)
        return self.player.step(now,self.frames,self.view if view is None else view,None)

    def test_function_is_clef_option_with_live_output(self):
        self.view[120:132,120:132] = (240,240,240)
        self.view[100:108,180:188] = (200,40,40)
        self.player.apply(self.plan(),0)
        self.assertEqual(self.player.step(0,self.frames,self.view,None),'wait 100')
        self.assertEqual(self.finish(),'hold ArrowRight')
        request = self.requests[0]
        self.assertIn('track',request['questions']['action']['criteria'])
        self.assertEqual(request['state']['coach_instructions'],self.player.plan['instructions'])
        self.assertEqual(request['state']['function_observations']['track']['proposed_input'],'hold ArrowRight')
        self.assertTrue(request['state']['function_observations']['track']['queries'])
        self.assertNotIn('raw',json.dumps(self.player.feedback()))

    def test_executes_current_pixels_not_old_preview(self):
        code = "def control(s):\n    b=s.nearest(s.find([200,40,40],tol=10),500,500)\n    return 'hold ArrowLeft' if b and b.x < 500 else 'hold ArrowRight'"
        self.player.apply(self.plan(code),0)
        self.player.step(0,self.frames,self.view,None)
        latest = self.view.copy()
        latest[100:110,20:30] = (200,40,40)
        self.assertEqual(self.finish(view=latest),'hold ArrowLeft')

    def test_preview_does_not_consume_function_memory(self):
        code = "def control(s):\n    s.mem['n']=s.mem.get('n',0)+1\n    return 'tap Space'"
        self.player.apply(self.plan(code),0)
        self.player.step(0,self.frames,self.view,None)
        controller = self.player.functions['track']
        self.assertEqual(controller.mem,{})
        self.assertEqual(self.finish(),'tap Space')
        self.assertEqual(controller.mem,{'n':1})
        self.assertEqual(controller.n,1)

    def test_speculative_globals_do_not_change_live_function(self):
        code = "P={'n':0}\ndef control(s):\n    P['n']+=1\n    return 'tap Space' if P['n']==1 else 'hold ArrowLeft'"
        self.player.apply(self.plan(code),0)
        self.player.step(0,self.frames,self.view,None)
        self.assertEqual(self.finish(),'tap Space')

    def test_atomic_rejection_keeps_prior_plan_and_version(self):
        self.player.apply(self.plan('def control(s):\n    return "wait 100"'),0)
        version = self.player.version
        proposal = self.plan('def control(s):\n    return "tap Space"')
        proposal['plan']['options'].append({'name':'bad','description':'broken','code':'not python'})
        with self.assertRaises(ValueError):
            self.player.apply(proposal,1)
        self.assertEqual(self.player.version,version)
        self.assertIn('wait 100',self.player.functions['track'].src)

    def test_superseded_inference_cannot_execute_old_plan(self):
        self.player.apply(self.plan('def control(s):\n    return "tap Space"'),0)
        self.player.step(0,self.frames,self.view,None)
        self.player.decision.future.result(timeout=2)
        self.player.apply(self.plan('def control(s):\n    return "hold ArrowLeft"'),0.1)
        self.assertEqual(self.finish(),'wait 100')
        self.assertEqual(self.player.decision.events[-1]['status'],'superseded')

    def test_unchanged_function_memory_and_reviews_survive_update(self):
        proposal = self.plan('def control(s):\n    return "wait 100"')
        self.player.apply(proposal,0)
        self.player.functions['track'].mem['cooldown'] = 2
        proposal['plan']['instructions'] = 'New strategy'
        proposal['review'] = {'decision':'tune','evidence':'Target missed twice'}
        self.player.apply(proposal,1)
        self.assertEqual(self.player.functions['track'].mem,{'cooldown':2})
        self.assertEqual(self.player.reviews[-1]['evidence'],'Target missed twice')
        self.assertIn('def control',self.player.feedback()['function_sources']['track'])

    def test_unavailable_option_is_not_offered_and_wait_stays(self):
        self.choice = 'wait'
        self.player.apply(self.plan('def control(s):\n    return "DONE"'),0)
        self.player.step(0,self.frames,self.view,None)
        self.assertEqual(self.finish(),'wait 100')
        self.assertEqual(set(self.requests[0]['questions']['action']['criteria']),{'wait'})

    def test_reset_restores_raw_menu_and_clears_function_state(self):
        self.choice = 'wait'
        self.player.apply(self.plan('def control(s):\n    return "tap Space"'),0)
        self.player.apply({'plan':None},1)
        self.assertIsNone(self.player.plan)
        self.assertEqual(self.player.functions,{})
        self.player.step(1,self.frames,self.view,None)
        self.player.decision.future.result(timeout=2)
        self.assertEqual(set(self.requests[0]['questions']['action']['criteria']),
                         {'left','right','up','down','space','wait'})

    def test_plan_and_action_validation(self):
        for command in ('tap Space; tap Space','wait 100\ntap Space','garbage'):
            with self.subTest(command=command),self.assertRaises(ValueError):
                check_command(self.runtime,command)
        for proposal in ({'action':'tap Space'}, {'review':{'decision':'accuracy','evidence':'made up'}},
                         {'plan':{'instructions':'x','options':[]}}):
            with self.assertRaises(ValueError):
                validate_proposal(proposal)

    def test_prompt_only_ablation_rejects_functions(self):
        self.player.allow_functions = False
        with self.assertRaisesRegex(ValueError,'command options only'):
            self.player.apply(self.plan(),0)
        proposal = self.plan()
        proposal['plan']['options'] = [{'name':'left','description':'Move left','command':'hold ArrowLeft'}]
        self.player.apply(proposal,0)
        self.assertEqual(self.player.functions,{})

    def test_held_input_expires_while_inference_is_pending(self):
        release = threading.Event()
        self.addCleanup(release.set)
        def blocked(*args,**kwargs):
            release.wait(timeout=2)
            return {'answers':{'action':{'choice':'wait','confidence':0.5}}}
        self.player.decision.systemone = blocked
        self.assertIsNone(self.player.step(0,self.frames,self.view,None))
        self.assertEqual(self.player.step(2.1,self.frames,self.view,None),'wait 100')


if __name__ == '__main__':
    unittest.main(verbosity=2)
