"""Offline integration checks using the downloaded agent's actual controller code.

The GPU server and competition transport are stubbed; perception, compilation,
trial execution, parsing and controller activation use the original implementation.
"""
import json
import sys
import types
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from build_notebook import build, OUTPUT, SOURCE
from controller_runtime import load_runtime
from skill_library import ARCHETYPES, SKILLS, install_skill_layer, render_skill, skill_context, validate_params


def original_namespace():
    ns = load_runtime(SOURCE)
    install_skill_layer(ns)
    return ns


class SkillsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ns = original_namespace()

    def agent(self):
        return self.ns['QwenAgent']()

    @staticmethod
    def frame(player=True, target=True, target_x=180):
        frame = np.zeros((256, 256, 3), dtype=np.int16)
        if player:
            frame[120:132, 120:132] = (240, 240, 240)
        if target:
            frame[120:128, target_x:target_x+8] = (200, 40, 40)
        return frame

    def test_all_templates_compile_and_parse(self):
        for name in SKILLS:
            with self.subTest(name=name):
                source = render_skill(name, {})
                fn, error = self.ns['ctl_compile'](source)
                self.assertEqual(error, '')
                self.assertEqual(self.ns['ctl_source'](source), source)
                self.assertLessEqual(len(source), self.ns['CTL_SRC_MAX'])
                p = SKILLS[name]['defaults']
                frame = self.frame()
                if 'target_rgb' in p:
                    frame[120:128, 180:188] = p['target_rgb']
                controller = self.ns['Controller'](fn, source, 0)
                command, error = controller.call(frame, None, 0)
                self.assertEqual(error, '')
                self.assertTrue(self.ns['parse_program'](command), command)

    def test_missing_objects_release_then_handback(self):
        for name in ('aim_retreat', 'dodge', 'paddle_follow'):
            fn, _ = self.ns['ctl_compile'](render_skill(name, {'missing_limit': 2}))
            controller = self.ns['Controller'](fn, '', 0)
            blank = self.frame(False, False)
            self.assertEqual(controller.call(blank, None, 0)[0], 'wait 100')
            self.assertEqual(controller.call(blank, blank, 0.2)[0], 'DONE')

    def test_aim_moves_away_from_close_enemy(self):
        fn, _ = self.ns['ctl_compile'](render_skill('aim_retreat', {}))
        command, error = self.ns['Controller'](fn, '', 0).call(self.frame(target_x=145), None, 0)
        self.assertEqual(error, '')
        self.assertTrue(command.startswith('hold a+Mouse'), command)

    def test_paddle_stops_inside_deadband(self):
        source = render_skill('paddle_follow', {'target_rgb': [200, 40, 40], 'deadband': 30})
        fn, _ = self.ns['ctl_compile'](source)
        frame = self.frame(target=False)
        frame[50:58, 123:131] = (200, 40, 40)
        command, error = self.ns['Controller'](fn, source, 0).call(frame, None, 0)
        self.assertEqual((command, error), ('wait 100', ''))

    def test_paddle_anchor_and_size_filter_separate_same_colour_objects(self):
        source = render_skill('paddle_follow', {
            'player_rgb': [255, 255, 255], 'target_rgb': [255, 255, 255],
            'player_x': 940, 'player_y': 500, 'axis': 'y',
            'negative': 'ArrowUp', 'positive': 'ArrowDown',
            'target_max_w': 50, 'target_max_h': 50,
        })
        fn, error = self.ns['ctl_compile'](source)
        self.assertEqual(error, '')
        frame = np.zeros((256, 256, 3), dtype=np.int16)
        frame[90:125, 237:243] = 255  # controlled right paddle
        frame[120:155, 12:18] = 255  # other paddle
        frame[170:175, 190:195] = 255  # ball below controlled paddle
        command, error = self.ns['Controller'](fn, source, 0).call(frame, None, 0)
        self.assertEqual((command, error), ('hold ArrowDown', ''))

    def test_activation_renewal_rejection_stop_and_reset(self):
        agent = self.agent()
        agent.last_elapsed = 1
        agent._ctl_advice('MODE: live\nSKILL: {"name":"aim_retreat","params":{}}\nCODE: skill')
        self.assertEqual(agent.active_skill['name'], 'aim_retreat')
        old = agent.ctl
        agent._ctl_advice('SKILL: {"name":"aim_retreat"}\nCODE: skill')
        self.assertIs(agent.ctl, old)
        agent._ctl_advice('SKILL: {"name":"missing"}\nCODE: skill')
        self.assertIn('skill rejected', agent.ctl_note)
        self.assertIs(agent.ctl, old)
        agent._ctl_advice('SKILL: {"name":"aim_retreat"}\nCODE: skill')
        self.assertEqual(agent.ctl_note, '')
        agent._ctl_advice('CODE: none')
        self.assertIsNone(agent.ctl)
        self.assertIsNone(agent.active_skill)
        agent._new_game()
        self.assertEqual(list(agent.skill_events), [])

    def test_turn_mode_and_bad_json_rejected(self):
        agent = self.agent()
        for reply in ('MODE: turns\nSKILL: {"name":"merge_cycle"}\nCODE: skill',
                      'SKILL: {oops}\nCODE: skill'):
            agent._ctl_advice(reply)
            self.assertIsNone(agent.ctl)
            self.assertIn('skill rejected', agent.ctl_note)

    def test_trial_runs_and_custom_code_still_works(self):
        agent = self.agent()
        agent.last_elapsed = 2
        agent.ctl_samples.append((1, self.frame()))
        agent._ctl_advice('SKILL: {"name":"aim_retreat"}\nCODE: skill')
        self.assertIsNotNone(agent.ctl)
        agent._ctl_advice('CODE:\ndef control(s):\n    return "tap Space"')
        self.assertEqual(agent.active_skill, {'name': 'custom', 'parent': 'aim_retreat'})
        self.assertEqual(agent.ctl.call(self.frame(), None, 2)[0], 'tap Space')

    def test_validation(self):
        bad = [{'tol': -1}, {'player_rgb': [1, 2]}, {'left': 'a; tap Enter'},
               {'missing_limit': 1.5}, {'lead_s': float('nan')}, {'typo': 1}, {'tol': True}]
        for params in bad:
            with self.subTest(params=params), self.assertRaises(ValueError):
                validate_params('aim_retreat', params)

    def test_archetypes_and_grid_calibration(self):
        self.assertEqual(len(ARCHETYPES), 32)
        for name, (starter, guidance) in ARCHETYPES.items():
            self.assertTrue(starter is None or starter in SKILLS, name)
            self.assertTrue(guidance)
        for name, params in [('grid_path', {'cols': 12}),
                             ('grid_path', {'rows': 2.5}),
                             ('lane_avoid', {'lane_left': 800})]:
            with self.assertRaises(ValueError):
                validate_params(name, params)

    def test_grid_routes_around_wall(self):
        source = render_skill('grid_path', {'cols': 4, 'rows': 4, 'cell_w': 250, 'cell_h': 250})
        fn, error = self.ns['ctl_compile'](source)
        self.assertEqual(error, '')
        frame = np.zeros((256,256,3), dtype=np.int16)
        frame[29:35,29:35] = (240,240,240)
        frame[29:35,221:227] = (200,40,40)
        frame[0:64,64:128] = (80,80,80)
        command, error = self.ns['Controller'](fn, source, 0).call(frame,None,0)
        self.assertEqual((command,error),('tap ArrowDown',''))

    def test_lane_avoids_center_hazard_and_flap_respects_cooldown(self):
        fn, _ = self.ns['ctl_compile'](render_skill('lane_avoid', {}))
        frame = np.zeros((256,256,3),dtype=np.int16)
        frame[210:218,124:132] = (240,240,240)
        frame[190:198,124:132] = (200,40,40)
        command,error = self.ns['Controller'](fn,'',0).call(frame,None,0)
        self.assertEqual(error,'')
        self.assertIn(command,('hold ArrowLeft','hold ArrowRight'))
        fn, _ = self.ns['ctl_compile'](render_skill('flap_band', {}))
        controller = self.ns['Controller'](fn,'',0)
        self.assertEqual(controller.call(frame,None,0)[0],'tap Space')
        self.assertEqual(controller.call(frame,frame,0.2)[0],'wait 100')
        self.assertEqual(controller.call(frame,frame,0.4)[0],'tap Space')

    def test_experience_and_edit_lineage_are_retained(self):
        agent = self.agent()
        agent._ctl_advice('SKILL: {"name":"paddle_follow"}\nCODE: skill')
        agent._ctl_advice('SKILL_REVIEW: {"decision":"edit","evidence":"Ball passed paddle twice"}\nCODE:\ndef control(s):\n    return "tap Space"')
        self.assertEqual(agent.active_skill, {'name':'custom','parent':'paddle_follow'})
        self.assertEqual(agent.skill_reviews[-1]['decision'], 'edit')
        for i in range(12):
            agent._ctl_advice('SKILL_REVIEW: {"decision":"keep","evidence":"No score visible"}\nCODE: keep')
        self.assertEqual(len(agent.skill_reviews),8)
        agent._ctl_advice('SKILL_REVIEW: {"decision":[],"evidence":"bad"}\nCODE: keep')
        self.assertEqual(len(agent.skill_reviews),8)
        agent._new_game()
        self.assertEqual(list(agent.skill_reviews),[])

    def test_retrieval(self):
        context = skill_context('paddle pong ball')
        self.assertIn('TEMPLATE paddle_follow', context)
        self.assertEqual(context.count('TEMPLATE '), 2)
        self.assertIn('TEMPLATE dodge', skill_context('paddle', active='dodge'))

    def test_handback_feedback(self):
        agent = self.agent()
        agent.last_elapsed = 1
        agent._ctl_advice('SKILL: {"name":"dodge","params":{"missing_limit":1}}\nCODE: skill')
        agent.ctl_vnow = self.frame(False, False)
        result = agent._ctl_step(Image.new('RGB', (256, 256)), 1, 0, '', 256, 256, 'screen')
        self.assertIsNone(result)
        self.assertFalse(agent.ctl.on)
        self.assertEqual(agent.skill_events[-1]['event'], 'handback')
        self.assertEqual(agent.skill_events[-1]['reason'], 'it returned DONE')

    def test_coach_prompt_integration_and_install_idempotence(self):
        agent = self.agent()
        agent.convo.turns = 0
        agent.prev_small = np.zeros((32, 32, 3), dtype=np.uint8)
        agent._brief = lambda info: 'paddle ball'
        agent._time = lambda info, el: 'time 1'
        agent._plan_images = lambda el: [(el, Image.new('RGB', (64, 64)))]
        agent._warnings = lambda *args: ''
        agent._ctl_brief = lambda el: 'CONTROLLER: none'
        agent._convo_trim = lambda *args: None
        self.ns['T'] = lambda key: 1000
        request = agent._plan_request({}, 1, '')
        self.assertEqual(len(request), 8)
        self.assertIn('SKILL_RUNTIME:', request[2])
        self.assertIn('TEMPLATE paddle_follow', request[2])
        self.assertIn('CODE: skill', request[0])
        prompt = self.ns['SYSTEM_PLAN']
        install_skill_layer(self.ns)
        self.assertEqual(self.ns['SYSTEM_PLAN'], prompt)

    def test_build_is_self_contained_and_preserves_source(self):
        before = SOURCE.read_bytes()
        build()
        self.assertEqual(before, SOURCE.read_bytes())
        n = json.loads(OUTPUT.read_text())
        self.assertNotIn('dockerImageVersionId', n['metadata']['kaggle'])
        self.assertTrue(n['metadata']['kaggle']['isGpuEnabled'])
        code = [''.join(c['source']) for c in n['cells'] if c['cell_type'] == 'code']
        skill_cell = next(s for s in code if 'install_skill_layer(globals())' in s)
        self.assertIn('SKILLS =', skill_cell)
        self.assertTrue(all(not c['outputs'] for c in n['cells'] if c['cell_type'] == 'code'))
        for i, source in enumerate(code):
            # %%writefile bodies are Python files; the magic itself is handled by IPython.
            if source.startswith('%%writefile'):
                source = source.split('\n', 1)[1]
            compile(source, f'notebook-cell-{i}', 'exec')


if __name__ == '__main__':
    unittest.main(verbosity=2)
