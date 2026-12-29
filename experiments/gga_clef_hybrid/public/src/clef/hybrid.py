"""Coach-owned function menu, CLEF-owned immediate choice. No hidden game state."""
import copy
import json
import re
from collections import deque

from skill_library import render_skill, skill_context
from clef.decision_backend import ACTIONS, ClefDecision


def coach_instructions(brief):
    return '''You supervise a live game. CLEF-Flash is the real-time player, not you.
The game does not pause. Return ONLY JSON with optional plan and review fields.
Omit plan to keep the current one. plan:null releases inputs and restores the raw
keyboard menu. A plan atomically replaces the entire menu:
{"plan":{"instructions":"Game rules, controls, priorities and when to abandon a function",
"options":[{"name":"track_ball","description":"Follow the ball when visible",
"skill":{"name":"paddle_follow","params":{}}},
{"name":"launch","description":"Only when ball is stopped","command":"tap Space"}]},
"review":{"decision":"tune","evidence":"Describe observed progress/failure, or uncertainty"}}
Use 1-8 options. Each option has a short unique name, a description and EXACTLY
one of skill, code, command. wait is reserved and always available to CLEF.
skill instantiates a library function. code is complete Python with def control(s),
at most 3000 characters, no imports/private attributes/while loops. command is one
bounded immediate action, e.g. hold ArrowLeft, tap Space, click X Y, wait 100.
Code receives s.find(rgb,tol=30,min_n=2) blobs with x,y,w,h,static; s.me() may be
None; s.nearest, s.lead, s.dist; s.t; s.mem for persistent state. Return a command,
wait 100 to release, or DONE to become unavailable. Coordinates are 0-999.
Functions are evaluated speculatively for observations and executed on the LATEST
frame only if CLEF selects them. Keep them deterministic, short, with all mutable
state in s.mem; no mutation of P or module objects. Do not use preview count as
elapsed time. Missing objects must release input or return DONE, never guess.
CLEF sees screenshots, your instructions, option descriptions, and current
function output/availability. A function's successful execution is not proof of
gameplay correctness. Use visible progress, failures and runtime errors to revise
instructions, options, parameters or code. Do not invent accuracy or rewards.
Review decision is keep/tune/edit/switch/stop, evidence at most 600 characters.
Choose initial functions and calibrate colours/controls from the brief/images.
Custom games may violate familiar rules; state those differences explicitly.
Current plan source and recent reviews are supplied for iterative edits.
No scoring instrumentation or hidden game state is provided.
''' + skill_context(brief)


def validate_proposal(proposal):
    if not isinstance(proposal, dict) or set(proposal) - {'plan', 'review'}:
        raise ValueError('hybrid reply accepts plan and review only')
    review = proposal.get('review')
    if review is not None and (not isinstance(review, dict) or set(review) != {'decision','evidence'}
        or review['decision'] not in ('keep','tune','edit','switch','stop')
        or not isinstance(review['evidence'], str) or not 0 < len(review['evidence']) <= 600):
        raise ValueError('invalid review')
    if 'plan' not in proposal or proposal['plan'] is None:
        return proposal
    plan = proposal['plan']
    if (not isinstance(plan, dict) or set(plan) != {'instructions','options'}
        or not isinstance(plan['instructions'],str) or not 0 < len(plan['instructions']) <= 2000
        or not isinstance(plan['options'],list) or not 1 <= len(plan['options']) <= 8):
        raise ValueError('plan needs instructions and 1-8 options')
    names = set()
    for option in plan['options']:
        if not isinstance(option,dict) or set(option)-{'name','description','skill','code','command'}:
            raise ValueError('invalid option fields')
        name = option.get('name')
        if not isinstance(name,str) or not re.fullmatch('[a-z][a-z0-9_]{0,31}',name) or name == 'wait' or name in names:
            raise ValueError('invalid or duplicate option name')
        names.add(name)
        if not isinstance(option.get('description'),str) or not 0 < len(option['description']) <= 400:
            raise ValueError('option requires description')
        if sum(key in option for key in ('skill','code','command')) != 1:
            raise ValueError('option needs exactly one function or command')
        if 'skill' in option and (not isinstance(option['skill'],dict)
            or set(option['skill'])-{'name','params'} or not isinstance(option['skill'].get('name'),str)):
            raise ValueError('invalid skill')
        if 'code' in option and (not isinstance(option['code'],str) or len(option['code']) > 3000):
            raise ValueError('invalid code')
        if 'command' in option and not isinstance(option['command'],str):
            raise ValueError('invalid command')
    return proposal


def check_command(runtime, command):
    if not isinstance(command,str) or not 0 < len(command) <= 100 or any(x in command for x in '\n;|'):
        raise ValueError('one bounded action required')
    ops = runtime['parse_program'](command)
    if len(ops) != 1 or command.split()[0].lower() not in ('hold','tap','wait','click','move'):
        raise ValueError('unsupported action for the browser harness')
    return command


class HybridPlayer:
    def __init__(self, loaded, runtime, brief, image_side=384, max_age=2, allow_functions=True):
        self.runtime, self.brief = runtime, brief
        self.decision = ClefDecision(loaded,brief,image_side,max_age)
        self.version = 0
        self.plan = None
        self.functions = {}
        self.events = deque(maxlen=120)
        self.reviews = deque(maxlen=8)
        self.observations = {}
        self.reset_pending = False
        self.last_selected_at = 0
        self.allow_functions = allow_functions

    def apply(self, proposal, now, samples=(), tracker=None):
        """Compile and trial every function before replacing any of the plan."""
        validate_proposal(proposal)
        if 'plan' in proposal:
            plan = proposal['plan']
            prepared = {}
            for option in plan['options'] if plan else []:
                if 'command' in option:
                    check_command(self.runtime,option['command'])
                    continue
                if not self.allow_functions:
                    raise ValueError('prompt-only ablation accepts command options only')
                spec = option.get('skill')
                source = render_skill(spec['name'],spec.get('params',{})) if spec else option['code']
                fn,error = self.runtime['ctl_compile'](source)
                if not error and samples:
                    error = self.runtime['ctl_trial'](fn,source,list(samples),tracker)
                if error:
                    raise ValueError(option['name']+': '+error)
                prepared[option['name']] = self.runtime['Controller'](fn,source,now)
            # Unchanged functions keep committed memory/cooldowns across revisions.
            for name,controller in list(prepared.items()):
                old = self.functions.get(name)
                if old and old.src == controller.src:
                    prepared[name] = old
            self.plan = copy.deepcopy(plan)
            self.functions = prepared
            self.version += 1
            self.reset_pending = True
            self.decision.last_action = 'wait 100'
            self.observations = {}
            self.events.append({'t':now,'event':'plan_applied','version':self.version})
        if proposal.get('review'):
            self.reviews.append(dict(proposal['review'],t=now,version=self.version))

    def _options(self):
        if self.plan is None:
            return [{'name':name,'description':description,'command':command}
                    for name,(command,description) in ACTIONS.items() if name != 'wait']
        return self.plan['options']

    def _call(self, controller, view, previous, now, tracker, preview):
        if preview:
            # Candidate evaluation must not consume cooldowns or mutate live memory.
            # Fresh globals also prevent speculative writes to a template's P
            # dictionary from modifying the function that will actually execute.
            fn,error = self.runtime['ctl_compile'](controller.src)
            if error:
                return None,error,[]
            candidate = self.runtime['Controller'](fn,controller.src,controller.t0)
            candidate.mem = copy.deepcopy(controller.mem)
            candidate.n, candidate.last = controller.n,controller.last
        else:
            candidate = controller
        command,error = candidate.call(view,previous,now,tracker)
        queries = [{'query':str(query)[:100],'count':len(blobs),
                    'objects':[{'x':int(b.x),'y':int(b.y),'w':int(b.w),'h':int(b.h)} for b in blobs[:2]]}
                   for query,blobs in list(candidate.last_seen.items())[:4]]
        if error or command == 'DONE':
            return None,error or 'function requested handback',queries
        try:
            return check_command(self.runtime,command),'',queries
        except ValueError as error:
            return None,str(error),queries

    def step(self, now, frames, view, previous, tracker=None):
        actions = {'wait':('wait','Release inputs when no option is appropriate.')}
        observations = {}
        for option in self._options():
            name = option['name']
            if name in self.functions:
                command,error,queries = self._call(self.functions[name],view,previous,now,tracker,True)
            else:
                command,error,queries = option['command'],'',[]
            observations[name] = {'available':command is not None,'proposed_input':command,
                                  'error':error.strip(),'queries':queries}
            if command is not None:
                actions[name] = (name,option['description'])
        self.observations = observations
        self.decision.set_policy(actions,self.plan['instructions'] if self.plan else '',
                                 observations,self.version)
        chosen = self.decision.poll(now,frames)
        if self.reset_pending:
            self.reset_pending = False
            return 'wait 100'
        if chosen is None:
            return 'wait 100' if now-self.last_selected_at > self.decision.max_age else None
        self.last_selected_at = now
        if chosen in ('wait','wait 100'):
            return 'wait 100'
        if chosen not in actions:
            self.events.append({'t':now,'event':'unavailable_choice','name':chosen})
            return 'wait 100'
        if chosen in self.functions:
            # Re-evaluate against current pixels: never execute a stale preview.
            command,error,_ = self._call(self.functions[chosen],view,previous,now,tracker,False)
            if command is None:
                self.events.append({'t':now,'event':'function_handback','name':chosen,'reason':error})
            return command or 'wait 100'
        return next(option['command'] for option in self._options() if option['name']==chosen)

    def feedback(self):
        return {'plan_version':self.version,'plan':self.plan,'function_observations':self.observations,
                'function_sources':{name:controller.src for name,controller in self.functions.items()},
                'recent_choices':self.decision.events[-6:],'recent_events':list(self.events)[-8:],
                'experience':list(self.reviews)}

    def close(self):
        self.decision.close()
