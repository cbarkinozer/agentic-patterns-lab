import io
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from controller_runtime import load_runtime
from clef.competition_agent import make_agent_class


class CompetitionAdapterTest(unittest.TestCase):
    def test_rejected_supervisor_proposal_is_recorded_without_interrupting_player(self):
        runtime = load_runtime()
        runtime['Action'] = lambda tool,params=None: SimpleNamespace(tool=tool,params=params or {})
        def choice(*args,**kwargs):
            return {'answers':{'action':{'choice':'left','confidence':0.5}}}
        cls = make_agent_class(runtime,(None,None,choice),'http://localhost/v1','mock')
        agent = cls()
        self.addCleanup(agent.reset_game)
        stream=io.BytesIO()
        Image.new('RGB',(400,400)).save(stream,format='JPEG')
        obs=SimpleNamespace(elapsed_s=0,info={'width':400,'height':400,'description':'test'},
                            last_action={},image=stream.getvalue())
        with patch('clef.competition_agent.Coach.call',side_effect=ValueError('invalid or duplicate option name')):
            self.assertEqual(agent.step(obs,[]).tool,'skip')
            agent.player.decision.future.result(timeout=2)
            with self.assertRaisesRegex(ValueError,'invalid or duplicate option name'):
                agent.coach.future.result(timeout=2)
            obs.elapsed_s=0.2
            action=agent.step(obs,[])
            self.assertIn(action.tool,('hold_keys','sequence'))
            self.assertIn('ArrowLeft',str(action.params))
            self.assertEqual(agent.coach.events[-1]['status'],'error')
            self.assertEqual(agent.coach.events[-1]['error'],'invalid or duplicate option name')
            self.assertEqual(agent.player.version,0)

    def test_actual_runtime_compiles_clef_action_and_resets_between_games(self):
        runtime = load_runtime()
        runtime['Action'] = lambda tool,params=None: SimpleNamespace(tool=tool,params=params or {})
        def choice(*args,**kwargs):
            return {'answers':{'action':{'choice':'left','confidence':0.5}}}
        cls = make_agent_class(runtime,(None,None,choice),'http://localhost/v1','mock')
        agent = cls()
        self.addCleanup(agent.reset_game)
        stream=io.BytesIO()
        Image.new('RGB',(400,400)).save(stream,format='JPEG')
        obs=SimpleNamespace(elapsed_s=0,info={'width':400,'height':400,'description':'test'},
                            last_action={},image=stream.getvalue())
        with patch('clef.competition_agent.Coach.call',return_value=({},{})):
            self.assertEqual(agent.step(obs,[]).tool,'skip')
            agent.player.decision.future.result(timeout=2)
            agent.coach.future.result(timeout=2)
            obs.elapsed_s=0.2
            action=agent.step(obs,[])
            self.assertIn(action.tool,('hold_keys','sequence'))
            self.assertIn('ArrowLeft',str(action.params))
            previous=agent.player
            obs.elapsed_s=0
            agent.step(obs,[])
            self.assertIsNot(agent.player,previous)


if __name__=='__main__':
    unittest.main(verbosity=2)
