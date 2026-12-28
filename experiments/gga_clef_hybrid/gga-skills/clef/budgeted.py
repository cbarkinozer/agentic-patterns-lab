"""V3: explicit tool contracts, pixel guards, short leases and measured budgets.

No evaluator state is available here. Descriptions go to the supervisor; CLEF
gets only concise choices, current guard evidence and bounded feature hints.
"""
import ast
import copy
import inspect
import json
import math
import statistics
import time

import numpy as np
from collections import Counter, deque

from skill_library import SKILLS, validate_params
from clef.hybrid import HybridPlayer, check_command, validate_proposal as validate_legacy


def skill_contracts():
    # Extract the existing validator's literal bounds; do not maintain a second
    # conflicting range table or relax the old bounded BFS to fit a new game.
    tree=ast.parse(inspect.getsource(validate_params))
    assignments={node.targets[0].id:ast.literal_eval(node.value) for node in tree.body[0].body
                 if isinstance(node,ast.Assign) and len(node.targets)==1
                 and isinstance(node.targets[0],ast.Name)
                 and node.targets[0].id in ('ranges','integer_fields')}
    ranges=assignments['ranges']
    return {name:{'purpose':item['description'],'parameters':{
        key:dict(default=value,**({'min':ranges[key][0],'max':ranges[key][1],
                    'integer':key in assignments['integer_fields']} if key in ranges else
                    {'rgb_integers':[0,255]} if key.endswith('_rgb') else
                    {'enum':['x','y']} if key=='axis' else {'type':'key'}))
        for key,value in item['defaults'].items()}}
        for name,item in SKILLS.items()}


def example_proposal():
    """Complete structural example; colours/rules must still be calibrated."""
    return {'plan':{'instructions':'Use observed controls; withdraw when the target is missing.',
        'options':[{'name':'follow','description':'Track the identified target using fresh pixels',
        'code':"def control(s):\n    targets=s.find([220,60,60],tol=15,min_n=1)\n    if len(targets)!=1: return 'DONE'\n    return 'move '+str(int(targets[0].x))+' 900'",
        'guards':[{'kind':'visible','rgb':[220,60,60],'tol':15,'min_n':1}],
        'contract':{'purpose':'Move pointer below the identified target',
        'when':'Exactly one calibrated target is visible','avoid':'Missing target or incompatible pointer controls',
        'success':'Pointer follows the visible target position','failure':'Target missing or pointer fails to follow',
        'effect':'control','lease_s':0.4,'max_eval_ms':20}}]}}


def proposal_schema():
    """Opt-in schema transport; semantic/compiler checks remain authoritative."""
    text={'type':'string','minLength':8,'maxLength':240}
    contract={'type':'object','additionalProperties':False,'required':[
        'purpose','when','avoid','success','failure','effect','lease_s','max_eval_ms'],
        'properties':{**{k:dict(text) for k in ('purpose','when','avoid','success','failure')},
        'effect':{'enum':['move','control','launch','interact','jump','attack']},
        'lease_s':{'type':'number','minimum':0,'maximum':0.8},
        'max_eval_ms':{'type':'number','minimum':1,'maximum':30}}}
    guard={'type':'object','additionalProperties':False,'required':['kind','rgb'],
        'properties':{'kind':{'enum':['visible','moving','stationary']},
        'rgb':{'type':'array','minItems':3,'maxItems':3,'items':{'type':'integer','minimum':0,'maximum':255}},
        **{k:{'type':'integer' if k=='min_n' else 'number','minimum':lo,'maximum':hi}
           for k,lo,hi in [('tol',0,120),('min_n',1,1000),('max_w',1,1000),('max_h',1,1000),('motion',0,100),('stable_s',0.2,1)]}}}
    option={'type':'object','additionalProperties':False,'required':['name','description','contract','guards'],
        'properties':{'name':{'type':'string','pattern':'^[a-z][a-z0-9_]{0,31}$'},
        'description':{'type':'string','minLength':1,'maxLength':400},'contract':contract,
        'guards':{'type':'array','maxItems':2,'items':guard},
        'code':{'type':'string','maxLength':3000},'command':{'type':'string','maxLength':100},
        'skill':{'type':'object','required':['name'],'additionalProperties':False,
                 'properties':{'name':{'enum':list(SKILLS)},'params':{'type':'object'}}}},
        'oneOf':[{'required':[key]} for key in ('code','command','skill')]}
    return {'type':'object','additionalProperties':False,'properties':{
        'plan':{'anyOf':[{'type':'null'},{'type':'object','additionalProperties':False,
            'required':['instructions','options'],'properties':{
            'instructions':{'type':'string','minLength':1,'maxLength':2000},
            'options':{'type':'array','minItems':1,'maxItems':4,'items':option}}}]},
        'review':{'type':'object','additionalProperties':False,'required':['decision','evidence'],
            'properties':{'decision':{'enum':['keep','tune','edit','switch','stop']},
            'evidence':{'type':'string','minLength':1,'maxLength':600}}}}}


def capability_precheck(spec):
    try:
        validate_params(spec.get('name'),spec.get('params',{}))
    except (ValueError,KeyError,TypeError) as error:
        raise ValueError('skill capability precheck: '+str(error)+
            '; choose a compatible catalog skill or bounded custom code; do not enlarge unsupported bounds') from None


def coach_instructions(brief):
    return '''You supervise CLEF, the live game's real-time player. The game NEVER pauses.
Return ONLY JSON: optional plan and review. Omit plan to keep it; plan:null restores raw controls.
For real gameplay with plan_version=0 create an initial bounded plan now.
SETUP CHECK requests are exceptions: return {} without creating a plan.
Do not invent skill names. Use ONLY the exact executable catalog names below.
Recipe/game names such as snake are NOT tools. Parameter limits are mandatory.
In particular grid_path is bounded to 12x12; a 25x25 game needs another strategy
or short custom code, not a larger invalid parameter. Calibrate colours and controls.

Plan format: {"instructions":"rules and priorities","options":[OPTION,...]}.
Use 1-4 distinct options. Each OPTION needs name, description, contract, guards,
and exactly ONE of skill, code, command. name is a unique lowercase identifier
(1-32 chars), never wait. description is a short distinctive phrase for CLEF.
contract needs ALL these fields:
{"purpose":"unique concrete effect","when":"observable applicability",
"avoid":"conditions making it inappropriate","success":"observable expected effect",
"failure":"observable mismatch or uncertainty","effect":"move",
"lease_s":0.4,"max_eval_ms":20}
effect is move/control/launch/interact/jump/attack. lease_s is 0..0.8 seconds;
launch and interact MUST use 0. A lease authorizes a function briefly: it is
recomputed on every new image, and interrupted if a guard fails. CLEF remains
the behavior selector. max_eval_ms is 1..30, checked against measured evaluation.
Descriptions and purposes must distinguish alternatives; do not create synonyms.

guards is a list of 0..2 observable checks combined with AND. Check shape:
{"kind":"visible","rgb":[211,211,211],"tol":20,"min_n":1,
"max_w":50,"max_h":50,"motion":4,"stable_s":0.4}
Only kind and rgb are required. kind is visible/moving/stationary. Coordinates
and sizes are 0-999 over the canvas; motion is displacement in these coordinates
between observations. Motion checks require exactly one matching object in both
images; stationary must persist stable_s (0.2..1). Ambiguous/missing objects fail.
effect=launch REQUIRES a stationary guard: hide launch while the ball moves.
Use dimensions to exclude same-colour paddles/walls. Empty guards mean the function
must implement its own applicability and return DONE when it cannot act.

skill={"name":"EXACT_CATALOG_NAME","params":{...}}. code is complete Python with
def control(s), <=3000 chars. No imports, private attributes or while loops.
s.find(rgb,tol=30,min_n=2) gives blobs x,y,w,h; s.me() may be None;
s.nearest, s.lead, s.dist; s.mem persistent; s.t time. All mutable state in s.mem.
Return one input command, wait 100 to release, or DONE to withdraw the option.
Optionally set s.mem['features'] to a SMALL JSON dict of observed resource/risk/
target estimates; these are unverified hints, not hidden state or reward.
command is one input e.g. hold ArrowLeft, tap Space, click X Y. Prefer functions
for tracking/calculation. Do not repeat launch instead of playing. Preserve
custom controls/rules rather than assuming the familiar game's behavior.

Full contracts and source are for YOU; CLEF gets compact runtime candidates.
Runtime budget reports episode time left, measured CLEF latency, tool costs,
lease state and coach allowance. Do not propose expensive probing when time is
short. Requests are event-driven and capped; return {} if the plan is working.
Use recent frame history, query evidence, input repetition and errors to update
code/parameters/instructions. Motion alone is NOT progress. Unknown success
must stay unknown. Review={"decision":"keep|tune|edit|switch|stop","evidence":"observations"}.
Do not claim correctness because code compiled or because CLEF is confident.

EXECUTABLE CATALOG WITH REAL PARAMETER BOUNDS:
''' + json.dumps(skill_contracts(),separators=(',',':')) + '\nCOMPLETE VALID SHAPE EXAMPLE (illustrative colours only):\n' + json.dumps(example_proposal()) + '\nUse runtime pixel_palette and object query geometry to calibrate detectors. A zero match is failed detection, not evidence the game lacks the object. Repair reported validation/activation errors before repeating a proposal.'


def finite(value,low,high):
    return type(value) in (int,float) and math.isfinite(value) and low<=value<=high


def validate_proposal(proposal):
    candidate=copy.deepcopy(proposal)
    if not isinstance(candidate,dict):
        raise ValueError('expected JSON object')
    plan=candidate.get('plan')
    if plan is not None:
        if not isinstance(plan,dict) or not isinstance(plan.get('options'),list) or not 1<=len(plan['options'])<=4:
            raise ValueError('budgeted plan requires 1-4 options')
        purposes=set()
        descriptions=set()
        for option in plan['options']:
            if not isinstance(option,dict):
                raise ValueError('option must be object')
            contract=option.pop('contract',None)
            guards=option.pop('guards',None)
            fields={'purpose','when','avoid','success','failure','effect','lease_s','max_eval_ms'}
            if not isinstance(contract,dict) or set(contract)!=fields:
                raise ValueError('contract needs '+','.join(sorted(fields)))
            for key in ('purpose','when','avoid','success','failure'):
                if not isinstance(contract[key],str) or not 8<=len(contract[key])<=240:
                    raise ValueError('contract '+key+' must be specific (8-240 characters)')
            purpose=' '.join(contract['purpose'].lower().split())
            description=' '.join(str(option.get('description','')).lower().split())
            if purpose in purposes or description in descriptions:
                raise ValueError('options require distinct purposes and descriptions')
            purposes.add(purpose); descriptions.add(description)
            if contract['effect'] not in ('move','control','launch','interact','jump','attack'):
                raise ValueError('unknown effect')
            if not finite(contract['lease_s'],0,0.8) or not finite(contract['max_eval_ms'],1,30):
                raise ValueError('lease_s 0..0.8 and max_eval_ms 1..30 required')
            if contract['effect'] in ('launch','interact') and contract['lease_s']!=0:
                raise ValueError('one-shot actions cannot have leases')
            if not isinstance(guards,list) or len(guards)>2:
                raise ValueError('guards must be a list of at most two checks')
            for guard in guards:
                if (not isinstance(guard,dict) or set(guard)-{'kind','rgb','tol','min_n','max_w','max_h','motion','stable_s'}
                    or guard.get('kind') not in ('visible','moving','stationary')):
                    raise ValueError('invalid guard fields/kind')
                rgb=guard.get('rgb')
                if not isinstance(rgb,list) or len(rgb)!=3 or any(type(x) is not int or not 0<=x<=255 for x in rgb):
                    raise ValueError('guard RGB must have three integers in 0..255')
                for key,default,low,high in [('tol',20,0,120),('min_n',1,1,1000),('max_w',1000,1,1000),
                                           ('max_h',1000,1,1000),('motion',4,0,100),('stable_s',0.4,0.2,1)]:
                    if not finite(guard.get(key,default),low,high):
                        raise ValueError('invalid guard '+key)
                if type(guard.get('min_n',1)) is not int:
                    raise ValueError('guard min_n must be an integer')
            if contract['effect']=='launch' and not any(g['kind']=='stationary' for g in guards):
                raise ValueError('launch requires a stationary-object guard')
            if 'skill' in option:
                spec=option['skill']
                if isinstance(spec,dict):
                    capability_precheck(spec)
    validate_legacy(candidate)
    return proposal


class BudgetedPlayer(HybridPlayer):
    def __init__(self,*args,preview_budget_ms=40,**kwargs):
        super().__init__(*args,**kwargs)
        self.contracts={}; self.guards={}; self.stable={}
        self.preview_budget_ms=preview_budget_ms
        self.remaining_s=None; self.episode_s=None
        self.lease_name=None; self.lease_until=0
        self.counts=Counter(); self.costs={}; self.replan_reasons=set()
        self.history=deque(maxlen=12)
        self.previous_view=None; self.last_scene_change=-100
        self.preview_cursor=0
        self.neutral_until_choice=False
        self.last_option=None
        self.unavailable_since=None; self.wait_reason=None
        self.pixel_palette=[]
        self.perception_missing_since=None

    def _wait(self,reason):
        self.wait_reason=reason
        self.counts['wait_'+reason]+=1
        return 'wait 100'

    def set_budget(self,remaining_s,episode_s):
        self.remaining_s=max(0,float(remaining_s)); self.episode_s=episode_s

    def apply(self,proposal,now,samples=(),tracker=None):
        validate_proposal(proposal)
        stripped=copy.deepcopy(proposal)
        plan=stripped.get('plan')
        contracts={}; guards={}
        if plan:
            for option in plan['options']:
                contracts[option['name']]=option.pop('contract')
                guards[option['name']]=option.pop('guards')
        super().apply(stripped,now,samples,tracker)
        if 'plan' in proposal:
            self.contracts,self.guards=contracts,guards
            self.stable={}; self.lease_name=None; self.lease_until=0
            self.replan_reasons.clear()
            self.unavailable_since=None; self.perception_missing_since=None
            self.neutral_until_choice=True; self.last_option=None

    def _guard(self,name,checks,current,old,now):
        evidence=[]
        for index,guard in enumerate(checks):
            def objects(state):
                if state is None:return []
                return [b for b in state.find(guard['rgb'],tol=guard.get('tol',20),min_n=guard.get('min_n',1))
                        if b.w<=guard.get('max_w',1000) and b.h<=guard.get('max_h',1000)]
            blobs=objects(current); previous=objects(old)
            kind=guard['kind']; ready=bool(blobs)
            movement=None
            if kind!='visible':
                ready=len(blobs)==len(previous)==1
                if ready:
                    movement=abs(blobs[0].x-previous[0].x)+abs(blobs[0].y-previous[0].y)
                    ready=movement<=guard.get('motion',4) if kind=='stationary' else movement>guard.get('motion',4)
            key=(name,index)
            if kind=='stationary':
                matched=ready
                if ready:self.stable.setdefault(key,now)
                else:self.stable.pop(key,None)
                ready=ready and now-self.stable.get(key,now)>=guard.get('stable_s',0.4)
            else:matched=ready
            evidence.append({'kind':kind,'count':len(blobs),'displacement':movement,'ready':ready,'rgb':guard['rgb'],
                             'objects':[{'x':b.x,'y':b.y,'w':b.w,'h':b.h} for b in blobs[:4]]})
            if not ready:
                if not matched:
                    for old_key in list(self.stable):
                        if old_key[0]==name:self.stable.pop(old_key)
                return False,evidence
        return True,evidence

    def _evaluate(self,name,view,previous,now,tracker,preview):
        started=time.perf_counter()
        controller=self.functions[name]
        if preview:
            fn,error=self.runtime['ctl_compile'](controller.src)
            if error:return None,error,[],{}
            candidate=self.runtime['Controller'](fn,controller.src,controller.t0)
            candidate.mem=copy.deepcopy(controller.mem)
            candidate.n,candidate.last=controller.n,controller.last
        else:candidate=controller
        command,error=candidate.call(view,previous,now,tracker)
        elapsed=(time.perf_counter()-started)*1000
        self.costs[name]=round(elapsed,3)
        if not preview:self.counts['function_executions']+=1
        queries=[{'query':str(q)[:100],'count':len(blobs),
                  'objects':[{'x':b.x,'y':b.y,'w':b.w,'h':b.h} for b in blobs[:4]]} for q,blobs in list(candidate.last_seen.items())[:4]]
        features=candidate.mem.get('features',{})
        try:
            encoded=json.dumps(features,allow_nan=False)
            if not isinstance(features,dict) or len(encoded)>800:raise ValueError('features must be a small JSON object')
        except (TypeError,ValueError,RecursionError):
            return None,'invalid/oversized function features',queries,{}
        if elapsed>self.contracts.get(name,{}).get('max_eval_ms',30):
            self.counts['tool_budget_overruns']+=1
            return None,'measured tool evaluation exceeded contract budget',queries,features
        if error or command=='DONE':return None,error or 'function requested handback',queries,features
        try:return check_command(self.runtime,command),'',queries,features
        except ValueError as error:return None,str(error),queries,features

    def _execute(self,option,view,previous,now,tracker):
        name=option['name']
        if name in self.functions:
            command,error,_,_=self._evaluate(name,view,previous,now,tracker,False)
            if command is None:
                self.replan_reasons.add('function_failed')
                self.events.append({'t':now,'event':'function_handback','name':name,'reason':error})
            return command
        self.counts['command_executions']+=1
        return option['command']

    def step(self,now,frames,view,previous,tracker=None):
        self.wait_reason=None
        current=self.runtime['CtlState'](view,previous,{},now,0,'',tracker)
        old=self.runtime['CtlState'](previous,None,{},now,0,'') if previous is not None else None
        options=self._options(); by_name={o['name']:o for o in options}
        if self.previous_view is not None:
            # Scene evidence only: never call pixel motion a reward/progress signal.
            change=float(abs(view.astype('float32')-self.previous_view.astype('float32')).mean())
            if change>30:self.last_scene_change=now; self.replan_reasons.add('scene_change')
        self.previous_view=view
        # Bounded exact-colour sample: screenshot evidence only, including rare colours.
        pixels=view[::2,::2,:3].reshape(-1,3)
        colours,numbers=np.unique(pixels,axis=0,return_counts=True)
        order=np.argsort(numbers)[::-1][:16]
        self.pixel_palette=[{'rgb':[int(v) for v in colours[i]],'sample_pixels':int(numbers[i])} for i in order]
        if self.lease_name and now-self.last_scene_change<=0.4:
            self.counts['lease_aborts']+=1
            self.lease_name=None; self.lease_until=0
            self.neutral_until_choice=True
            return self._wait('scene_abort')
        leased_command=None
        if self.lease_name and now<self.lease_until and self.lease_name in by_name and now-self.last_scene_change>0.4:
            ready,_=self._guard(self.lease_name,self.guards.get(self.lease_name,[]),current,old,now)
            command=self._execute(by_name[self.lease_name],view,previous,now,tracker) if ready else None
            if command is not None:
                self.counts['lease_ticks']+=1
                lead=max(0.2,(self.budget(now)['clef_median_ms'] or 200)/1000+0.2)
                if self.lease_until-now>lead:
                    return command
                leased_command=command
            else:
                self.counts['lease_aborts']+=1
                self.lease_name=None; self.lease_until=0
                self.neutral_until_choice=True
                self.replan_reasons.add('guard_or_function_handback')
                return self._wait('lease_guard_or_function')
        if self.lease_name is not None and leased_command is None:
            self.counts['lease_expirations']+=1
            self.neutral_until_choice=True
        if leased_command is None:self.lease_name=None
        started=time.perf_counter()
        actions={'wait':('wait','Release inputs when evidence is missing or no action applies.')}
        observations={}; compact={}
        # Round-robin prevents expensive early candidates starving later options.
        rotate=self.preview_cursor%max(1,len(options))
        ordered=options[rotate:]+options[:rotate]
        self.preview_cursor+=1
        for option in ordered:
            name=option['name']
            if (time.perf_counter()-started)*1000>self.preview_budget_ms:
                self.counts['preview_budget_skips']+=1
                observations[name]={'available':False,'error':'per-tick preview budget exhausted'}
                continue
            ready,evidence=self._guard(name,self.guards.get(name,[]),current,old,now)
            command,error,queries,features=None,'guard not satisfied',[],{}
            if ready:
                if name in self.functions:
                    command,error,queries,features=self._evaluate(name,view,previous,now,tracker,True)
                else:command,error=option['command'],''
            observations[name]={'available':command is not None,'proposed_input':command,'error':error,
                                'guards':evidence,'queries':queries,'features':features,
                                'diagnosis':('guard_missing_or_ambiguous' if not ready else
                                    'detector_zero_matches' if queries and not any(q['count'] for q in queries) else
                                    'function_unavailable' if command is None else 'available')}
            if command is not None:
                actions[name]=(name,option['description'])
                compact[name]={'input':command,'guarded':bool(evidence),'hints':json.dumps(features)[:240]}
            elif not ready:self.counts['guard_rejections']+=1
        self.observations=observations
        missing=any(o.get('diagnosis')=='detector_zero_matches' for o in observations.values())
        if missing:
            self.counts['detector_zero_match_ticks']+=1
            if self.perception_missing_since is None:self.perception_missing_since=now
            if now-self.perception_missing_since>=0.6:self.replan_reasons.add('persistent_detector_zero_matches')
        else:self.perception_missing_since=None
        if self.last_option and self.last_option not in actions:
            self.neutral_until_choice=True
        if len(actions)==1:
            if self.unavailable_since is None:self.unavailable_since=now
            self.counts['no_available_tool_ticks']+=1
            if now-self.unavailable_since>=0.6:self.replan_reasons.add('persistent_no_available_tools')
        else:self.unavailable_since=None
        context={'candidates':compact,'budget':self.budget(now)}
        self.decision.set_policy(actions,self.plan['instructions'] if self.plan else '',context,self.version)
        if leased_command is not None:
            # Prefetch only. Completed choices stay pending until expiry, when the
            # current candidate menu and fresh execution validate them again.
            before=self.decision.calls
            self.decision.request(now,frames)
            self.counts['lease_prefetches']+=self.decision.calls-before
            return leased_command
        chosen=self.decision.poll(now,frames,request=False)
        if self.reset_pending:
            self.reset_pending=False
            self.decision.request(now,frames)
            return self._wait('plan_reset')
        if chosen is None:
            self.decision.request(now,frames)
            return self._wait('decision_pending') if self.neutral_until_choice or now-self.last_selected_at>self.decision.max_age else None
        self.last_selected_at=now
        if chosen in ('wait','wait 100'):
            self.counts['wait_choices']+=1
            self.last_option=None
            self.decision.request(now,frames)
            return self._wait('no_available_tools' if len(actions)==1 else 'model_selected')
        if chosen not in actions:
            self.counts['unavailable_choices']+=1
            self.decision.request(now,frames)
            return self._wait('unavailable_choice')
        command=self._execute(by_name[chosen],view,previous,now,tracker)
        self.neutral_until_choice=command is None
        self.last_option=chosen if command is not None else None
        if command is not None:
            lease=self.contracts.get(chosen,{}).get('lease_s',0)
            if chosen in self.functions and lease>0 and now-self.last_scene_change>0.4:
                self.lease_name=chosen; self.lease_until=now+lease
                self.counts['leases_granted']+=1
            self.history.append(command)
            if len(self.history)>=8 and len(set(self.history))==1:self.replan_reasons.add('repeated_input')
        if self.lease_name is None:self.decision.request(now,frames)
        return command or self._wait('execution_failed')

    def budget(self,now):
        latencies=[e['latency_s'] for e in self.decision.events[-12:] if 'latency_s' in e]
        return {'remaining_s':round(self.remaining_s,2) if self.remaining_s is not None else None,
                'tick_ms':200,'preview_budget_ms':self.preview_budget_ms,'tool_cost_ms':dict(self.costs),
                'clef_median_ms':round(statistics.median(latencies)*1000,2) if latencies else None,
                'lease_remaining_s':round(max(0,self.lease_until-now),3)}

    def feedback(self):
        info=super().feedback()
        info.update(pixel_palette=self.pixel_palette,wait_reason=self.wait_reason,
                    unavailable_since=self.unavailable_since,contracts=self.contracts,guards=self.guards,counters=dict(self.counts),
                    budget=self.budget((self.episode_s-self.remaining_s) if self.episode_s is not None else self.last_selected_at),
                    replan_reasons=sorted(self.replan_reasons))
        return info


# Import after definitions so benchmark.run can discover this class lazily.
from benchmark.run import Coach


class BudgetCoach(Coach):
    def poll(self,now,frames,runtime):
        budget=runtime.get('budget',{})
        remaining=budget.get('remaining_s')
        measured=[e['latency_s'] for e in self.events if e.get('status')=='accepted']
        estimate=statistics.median(measured) if measured else 6
        runtime=dict(runtime,coach_budget={'remaining_calls':max(0,self.args.max_calls-self.calls),
                                         'estimated_latency_s':round(estimate,3)})
        # A running request is still collected; suppress only new work with low
        # expected usefulness or too little episode time to apply its response.
        old_limit=self.args.max_calls
        reason=bool(runtime.get('replan_reasons')) or not runtime.get('plan_version')
        heartbeat=now-self.started>=20
        if (remaining is not None and remaining<=max(3,estimate*1.25)) or not (reason or heartbeat):
            self.args.max_calls=self.calls
        past=getattr(self,'last_request_frame',None)
        runtime['coach_frame_gap_s']=round(max(0,now-self.started),3) if past is not None else 0
        snapshots=([past,frames[-1]] if past is not None and frames else frames)
        calls=self.calls
        try:
            result=super().poll(now,snapshots,runtime)
            if self.calls>calls and frames:self.last_request_frame=frames[-1]
            return result
        finally:self.args.max_calls=old_limit
