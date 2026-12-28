"""GGA protocol adapter for the hybrid player. Inject the original runtime."""
import io
import json
import time
from collections import deque
from types import SimpleNamespace

from PIL import Image
from benchmark.run import Coach
from clef.hybrid import HybridPlayer


def make_agent_class(runtime, loaded, api_base, model):
    class CompetitionHybridAgent:
        def __init__(self):
            self.player = self.coach = None
            self.last_elapsed = float('inf')
            self.description = None
            self.last_action, self.thought_s = 'none', 0
            self.pointer = None
            self.ctl = None  # Compatibility with the original start-step wrapper.
            self.turn_hold = False
            self.notes = ''

        def reset_game(self):
            if self.player:
                self.player.close()
            if self.coach:
                self.coach.close()
            self.player = self.coach = None
            self.last_elapsed = float('inf')
            self.description = None

        def _start(self, info):
            self.reset_game()
            brief = '\n'.join(str(info.get(k,'')) for k in ('title','genre','description','controls'))
            self.player = HybridPlayer(loaded,runtime,brief,image_side=384,max_age=2)
            args = SimpleNamespace(mode='hybrid',hybrid_variant='functions',backend='local',
                                   model=model,api_base=api_base,api_timeout=35,
                                   max_age=20,max_calls=60,coach_every=10)
            self.coach = Coach(args,brief,None)
            self.tracker = runtime['CtlTracker']()
            self.previous = None
            self.frames, self.samples = deque(maxlen=2),deque(maxlen=3)
            self.actions = deque(maxlen=8)
            self.pointer = None
            self.description = str(info.get('description',''))

        def step(self, obs, tools):
            began = time.monotonic()
            Action = runtime['Action']
            try:
                now = float(obs.elapsed_s)
                info = obs.info or {}
                receipt = getattr(obs,'last_action',None) or {}
                restarted = any(x.get('code') in ('reload','relaunch') for x in (receipt.get('dropped') or []))
                if self.player is None or now < self.last_elapsed-1e-6 or restarted or self.description != str(info.get('description','')):
                    self._start(info)
                self.last_elapsed = now
                image = Image.open(io.BytesIO(obs.image)).convert('RGB')
                view = runtime['ctl_view'](image)
                self.tracker.update(view,now,self.actions[-1] if self.actions else None)
                self.frames.append(obs.image)
                self.samples.append((now,view))
                feedback = self.player.feedback()
                feedback.update(last_actions=list(self.actions),action_receipt=receipt,
                                remaining_s=info.get('remaining_s'))
                proposal = self.coach.poll(now,list(self.frames),feedback)
                if proposal is not None:
                    try:
                        self.player.apply(proposal,now,self.samples,self.tracker)
                    except (ValueError,KeyError,TypeError) as error:
                        self.player.events.append({'t':now,'event':'plan_rejected','reason':str(error)[:160]})
                command = self.player.step(now,list(self.frames),view,self.previous,self.tracker)
                self.previous = view
                if command is None:
                    return Action('skip')
                ops = runtime['parse_program'](command)
                compiler = runtime['Compiler'](int(info.get('width') or image.width),
                                              int(info.get('height') or image.height),
                                              runtime['ToolTable'](tools),self.pointer)
                action = compiler.compile(ops,True)
                self.pointer = (compiler.px,compiler.py)
                self.actions.append(command)
                self.last_action = '[clef-hybrid] '+command
                if len(self.actions) == 1 or int(now*5)%50 == 0:
                    print('HYBRID_RUNTIME',json.dumps({'t':now,'version':self.player.version,
                          'action':command,'coach_calls':self.coach.calls,
                          'events':list(self.player.events)[-2:]}),flush=True)
                return action
            except Exception as error:
                print('HYBRID_ERROR',str(error)[:200],flush=True)
                return Action('wait',{'duration_ms':100})
            finally:
                self.thought_s = time.monotonic()-began

    return CompetitionHybridAgent
