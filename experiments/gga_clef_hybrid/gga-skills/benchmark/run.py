"""Real-time, pixel-only development benchmark. Not a Kaggle score.

Game state is read only by the scorer and the fixed Pong opponent. The agent
and optional remote coach receive canvas screenshots, brief, input/runtime log.
API work runs in a worker thread and never blocks the controller loop.
"""
import argparse
import asyncio
import base64
import hashlib
import io
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image
from playwright.async_api import async_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from controller_runtime import load_runtime
from skill_library import SKILLS, render_skill, skill_context


GAMES = {
    'breakout': {
        'brief': 'Clear the bricks with the ball. ArrowLeft/ArrowRight move the cyan paddle. Space launches a stopped ball. Keep returning the ball.',
        'metric': 'fraction of original bricks cleared',
        'skill': {'name': 'paddle_follow', 'params': {'player_rgb': [0, 255, 255], 'target_rgb': [211, 211, 211], 'tol': 20, 'deadband': 15, 'min_n': 1, 'target_max_w': 40, 'target_max_h': 40}},
    },
    'pong': {
        'brief': 'Control the RIGHT white paddle with ArrowUp/ArrowDown. Return the small white ball. The left paddle is an automatic opponent.',
        'metric': 'right paddle returns / 20, capped at 1 (engineering target)',
        'skill': {'name': 'paddle_follow', 'params': {'player_rgb': [255, 255, 255], 'target_rgb': [255, 255, 255], 'axis': 'y', 'negative': 'ArrowUp', 'positive': 'ArrowDown', 'tol': 15, 'deadband': 15, 'player_x': 940, 'player_y': 500, 'target_max_w': 50, 'target_max_h': 50}},
    },
    'snake': {
        'brief': 'Arrow keys turn the green snake. Eat red apples to grow. Edges wrap. Hitting your own body resets the snake. Do not reverse into yourself.',
        'metric': 'best apples in one life / 10, capped at 1 (engineering target)',
        # Deliberate coverage gap: no existing skill can safely navigate a snake.
        'skill': None,
    },
}

VARIANTS = {'snake_reverse':'snake','snake_edges':'snake'}
GAMES['snake_reverse'] = dict(GAMES['snake'],brief=(
    'Custom Snake: green snake eats red apples, edges wrap, body collisions reset. '
    'ALL direction keys are reversed: ArrowLeft moves RIGHT, ArrowRight moves LEFT, '
    'ArrowUp moves DOWN, ArrowDown moves UP. No immediate reversal into the body.'))
GAMES['snake_edges'] = dict(GAMES['snake'],brief=(
    'Custom Snake: Arrow keys steer the green snake to red apples. '
    'Edges are lethal: crossing any screen boundary resets the snake. '
    'There is NO wraparound. Body collisions also reset; do not reverse.'))


def instrument(name, seed, fps=60):
    variant = name if name in VARIANTS else None
    name = VARIANTS.get(name,name)
    text = (HERE / 'games' / (name + '.html')).read_text()
    rng = '''<script>
let benchSeed = SEED >>> 0;
Math.random = () => { benchSeed = (Math.imul(1664525, benchSeed) + 1013904223) >>> 0; return benchSeed / 4294967296; };
// These samples advance physics once per animation frame. Cap their loop to
// 60 Hz so a high-refresh laptop does not silently run a harder benchmark.
const benchRAF = window.requestAnimationFrame.bind(window);
let benchNext = 0;
window.requestAnimationFrame = callback => benchRAF(function tick(t) {
  if (t < benchNext) return benchRAF(tick);
  benchNext = Math.max(benchNext, t - 1000/60) + 1000/60;
  callback(t);
});
</script>'''.replace('SEED', str(seed)).replace('1000/60','1000/'+str(fps))
    text = text.replace('<script>', rng + '\n<script>', 1)
    # Score hooks run at the actual event, not sampled frame differences.
    initialization = 'window.__bench = {frames:0,progress:0,failures:0,returns:0};\n'
    text = text.replace("// game loop\n", initialization + '// game loop\n', 1)
    if name == 'snake':
        # Snake uses the same comment, but tolerate upstream spelling changes.
        if initialization not in text:
            text = text.replace('function loop() {', initialization + 'function loop() {', 1)
    if initialization not in text:
        raise RuntimeError('instrumentation anchor missing')
    text = text.replace('function loop() {', 'function loop() {\nwindow.__bench.frames++;', 1)
    if name == 'breakout':
        text = text.replace('bricks.splice(i, 1);', 'bricks.splice(i, 1); window.__bench.progress++;')
        text = text.replace('if (ball.y > canvas.height) {', 'if (ball.y > canvas.height) { window.__bench.failures++;')
        # Seeded launch location; physics and action rules are unchanged.
        text = text.replace('x: 130,', 'x: 60 + Math.floor(Math.random() * 280),', 1)
        text = text.replace('requestAnimationFrame(loop);\n</script>',
                            'window.__bench.total = bricks.length;\nrequestAnimationFrame(loop);\n</script>')
    elif name == 'snake':
        text = text.replace('snake.maxCells++;', 'snake.maxCells++; window.__bench.progress = Math.max(window.__bench.progress, snake.maxCells-4);')
        text = text.replace('snake.x = 160;', 'window.__bench.failures++; snake.x = 160;')
        text = text.replace('requestAnimationFrame(loop);\n</script>',
                            'apple.x = getRandomInt(0, 25) * grid; apple.y = getRandomInt(0, 25) * grid;\nrequestAnimationFrame(loop);\n</script>')
    elif name == 'pong':
        text = text.replace('// move paddles by their velocity',
                            "// Fixed environment opponent; not available to the agent.\nleftPaddle.dy = Math.max(-paddleSpeed, Math.min(paddleSpeed, (ball.y-leftPaddle.y-leftPaddle.height/2)*0.2));\n// move paddles by their velocity")
        text = text.replace('ball.resetting = true;', 'if (ball.x > canvas.width) window.__bench.failures++; ball.resetting = true;')
        text = text.replace('else if (collides(ball, rightPaddle)) {', 'else if (collides(ball, rightPaddle)) { window.__bench.returns++; window.__bench.progress++;')
        text = text.replace('dy: -ballSpeed', 'dy: (Math.random() > 0.5 ? 1 : -1) * ballSpeed', 1)
    if variant == 'snake_reverse':
        for old,new in ((37,39),(39,37),(38,40),(40,38)):
            text = text.replace('e.which === '+str(old),'e.which === REVERSE_'+str(new))
        text = text.replace('REVERSE_','')
    if variant == 'snake_edges':
        start = text.index('  // wrap snake position horizontally')
        end = text.index('  // keep track of where snake has been',start)
        text = text[:start] + '''  // Custom rule: edges are lethal, not wrapping.
  if (snake.x < 0 || snake.x >= canvas.width || snake.y < 0 || snake.y >= canvas.height) {
    window.__bench.failures++;
    snake.x=160; snake.y=160; snake.cells=[]; snake.maxCells=4; snake.dx=grid; snake.dy=0;
    apple.x=getRandomInt(0,25)*grid; apple.y=getRandomInt(0,25)*grid;
  }
''' + text[end:]
    return text


def preflight(model):
    with urllib.request.urlopen('https://openrouter.ai/api/v1/models', timeout=20) as response:
        models = json.load(response)['data']
    item = next((m for m in models if m['id'] == model), None)
    if item is None:
        raise RuntimeError(f'{model} is not in the live OpenRouter catalog; no replacement selected')
    if not model.endswith(':free') or any(float(item.get('pricing', {}).get(k, '1')) != 0 for k in ('prompt', 'completion')):
        raise RuntimeError('this harness permits only the explicitly selected zero-price :free endpoint')
    if 'image' not in item.get('architecture', {}).get('input_modalities', []):
        raise RuntimeError('selected endpoint does not advertise image input')
    return item['id']


class Coach:
    """One outstanding request, capped calls, no implicit retries or paid fallback."""
    def __init__(self, args, brief, initial):
        self.args, self.brief, self.initial = args, brief, initial
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.started = 0
        self.calls = 0
        self.events = []
        self.next_due = 0

    def call(self, frames, runtime):
        if self.args.mode == 'mock':
            time.sleep(self.args.mock_delay)
            return {'skill': self.initial, 'action': 'tap Space'}, {'mock': True}
        system = (
            'Play a running browser game. It DOES NOT WAIT while you think. A local controller keeps playing. '
            'Return ONLY a JSON object with optional skill, action and code fields. '
            'skill: {"name":"catalog_name","params":{...}} configures a reusable controller; '
            'skill:null stops it; omit skill to keep it. action is one compact command: '
            'hold ArrowLeft, hold ArrowUp, tap Space, tap ArrowRight, click X Y, move X Y, or wait 100. '
            'Coordinates are 0-999 over the canvas. You may change controls, colours and parameters '
            'using evidence from the frames. Never activate a skill with incompatible mechanics. '
            'Alternatively code is a complete short Python controller with def control(s), using the '
            'retrieved template API; it replaces the skill. No imports, private attributes or while loops. '
            's.find(rgb,tol=30) returns coloured blobs with x,y,w,h,n,static; s.me() may be None; '
            's.mem is persistent; s.t is time; return a command, wait 100 to release, or DONE to hand back. '
            'Provide skill OR code, not both. No game source or hidden state is provided. '
            'Score instrumentation is private to the evaluator.\n'
            + skill_context(self.brief)
        )
        if self.args.mode == 'hybrid':
            from clef.hybrid import coach_instructions
            if getattr(self.args,'hybrid_variant','functions')=='budgeted':
                from clef.budgeted import coach_instructions
            system = coach_instructions(self.brief)
            if getattr(self.args,'hybrid_variant','functions') == 'prompt':
                system += '\nEXPERIMENT CONSTRAINT: command options ONLY. Do not supply skill or code; guide CLEF through instructions and immediate input choices.\n'
        content = [{'type': 'text', 'text': self.brief + '\nRuntime: ' + json.dumps(runtime)
                    + '\nImages are earlier frame, then latest frame; time advances during your reply.'}]
        content += [{'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + base64.b64encode(frame).decode()}}
                    for frame in frames]
        payload = {'model': self.args.model, 'messages': [{'role': 'system', 'content': system},
                   {'role': 'user', 'content': content}], 'max_tokens': 2600 if self.args.mode == 'hybrid' else 700,
                   'temperature': 0}
        headers = {'Content-Type': 'application/json'}
        if self.args.mode=='hybrid' and getattr(self.args,'hybrid_variant','functions')=='budgeted':
            if getattr(self.args,'coach_json_schema',False):
                from clef.budgeted import proposal_schema
                payload['response_format']={'type':'json_schema','json_schema':{
                    'name':'game_plan','schema':proposal_schema()}}
            else:
                payload['response_format']={'type':'json_object'}
        if self.args.backend == 'openrouter':
            payload['reasoning'] = {'enabled': False}
            headers['Authorization'] = 'Bearer ' + os.environ['OPENROUTER_API_KEY']
            endpoint = 'https://openrouter.ai/api/v1/chat/completions'
        else:
            payload['chat_template_kwargs'] = {'enable_thinking': False}
            endpoint = self.args.api_base.rstrip('/') + '/chat/completions'
        request = urllib.request.Request(endpoint, data=json.dumps(payload).encode(), headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=self.args.api_timeout) as response:
                data = json.load(response)
        except urllib.error.HTTPError as error:
            # Do not log provider bodies, credentials, or model reasoning.
            raise RuntimeError(f'model API HTTP {error.code}; no automatic retry') from None
        text = data['choices'][0]['message']['content'].strip()
        if text.startswith('```'):
            text = text.split('\n', 1)[1].rsplit('```', 1)[0].strip()
        proposal = json.loads(text)
        if self.args.mode == 'hybrid':
            from clef.hybrid import validate_proposal
            if getattr(self.args,'hybrid_variant','functions')=='budgeted':
                from clef.budgeted import validate_proposal
            return validate_proposal(proposal), data.get('usage', {})
        if not isinstance(proposal, dict) or set(proposal) - {'skill', 'action', 'code'} or 'skill' in proposal and 'code' in proposal:
            raise ValueError('reply must contain skill OR code, and optional action')
        return proposal, data.get('usage', {})

    def poll(self, now, frames, runtime):
        result = None
        if self.future is not None and self.future.done():
            event = {'latency_s': round(now-self.started, 3), 'request': self.calls}
            try:
                proposal, usage = self.future.result()
                event.update({'usage': usage, 'status': 'accepted' if now-self.started <= self.args.max_age else 'stale'})
                if event['status'] == 'accepted':
                    result = proposal
            except Exception as error:
                event.update({'status': 'error', 'error': str(error)[:180]})
            self.events.append(event)
            self.future = None
        if self.future is None and self.calls < self.args.max_calls and now >= self.next_due:
            self.calls += 1
            self.started = now
            self.next_due = now + self.args.coach_every
            request_runtime=dict(runtime)
            if self.args.mode=='hybrid' and getattr(self.args,'hybrid_variant','functions')=='budgeted':
                # Collected above, so a rejection is visible even when the next
                # request is submitted during this same poll. Never include raw replies.
                request_runtime['recent_coach_errors']=[{'request':e['request'],'error':e['error']}
                    for e in self.events if e.get('status')=='error'][-3:]
            self.future = self.pool.submit(self.call, list(frames), request_runtime)
        return result

    def close(self, wait=False):
        if self.future is not None:
            self.events.append({'status': 'pending_at_end', 'request': self.calls})
        self.pool.shutdown(wait=wait, cancel_futures=True)


class Inputs:
    def __init__(self, page, runtime, width, height, origin=(0,0)):
        self.page, self.runtime, self.width, self.height = page, runtime, width, height
        self.held = set()
        self.buttons = set()
        self.origin = origin

    async def apply(self, command):
        if command == '':
            return  # Original controller API: empty output preserves current input.
        if command is None or command == 'DONE':
            command = 'wait 100'
        ops = self.runtime['parse_program'](command)
        if len(ops) != 1:
            raise ValueError('benchmark accepts exactly one action at a time')
        op = ops[0]
        # Convert through the original parser, but permit only bounded input types.
        verb = command.split()[0].lower()
        if verb not in ('hold', 'tap', 'wait', 'click', 'move'):
            raise ValueError('unsupported benchmark action')
        keys = set(op.get('keys', [])) if verb == 'hold' else set()
        buttons = set(op.get('buttons',[])) if verb == 'hold' else set()
        for key in self.held - keys:
            await self.page.keyboard.up(key)
        # Reassert held state: useful for games whose keyup handlers clear velocity.
        for key in keys:
            await self.page.keyboard.down(key)
        self.held = keys
        for button in self.buttons-buttons:
            await self.page.mouse.up(button=button)
        if verb == 'hold' and op.get('xy'):
            x,y = op['xy']
            await self.page.mouse.move(self.origin[0]+x*self.width/999,self.origin[1]+y*self.height/999)
        for button in buttons-self.buttons:
            await self.page.mouse.down(button=button)
        self.buttons = buttons
        if verb == 'tap':
            key = command.split()[1]
            await self.page.keyboard.press(key)
        elif verb in ('click', 'move'):
            fields = command.split()
            x, y = self.origin[0]+float(fields[1])*self.width/999, self.origin[1]+float(fields[2])*self.height/999
            if verb == 'click':
                await self.page.mouse.click(x, y)
            else:
                await self.page.mouse.move(x, y)


async def run_episode(browser, args, runtime, game, seed, output, clef_loaded=None):
    config = GAMES[game]
    context = await browser.new_context(viewport={'width': 800, 'height': 650}, service_workers='block')
    await context.route('**/*', lambda route: route.abort())
    page = await context.new_page()
    await page.set_content(instrument(game, seed, getattr(args,'game_fps',60)))
    canvas = page.locator('canvas')
    size = await canvas.bounding_box()
    # Position canvas at origin so pointer coordinates match its screenshot.
    await page.add_style_tag(content='body {display:block!important} canvas {display:block!important}')
    size = await canvas.bounding_box()
    inputs = Inputs(page, runtime, size['width'], size['height'],(size['x'],size['y']))
    tracker = runtime['CtlTracker']()
    controller = None
    active = None
    events = []

    def activate(spec, elapsed):
        nonlocal controller, active
        if spec is None:
            controller, active = None, None
            return
        if not isinstance(spec, dict) or set(spec) - {'name', 'params'}:
            raise ValueError('invalid skill specification')
        source = render_skill(spec['name'], spec.get('params', {}))
        fn, error = runtime['ctl_compile'](source)
        if error:
            raise ValueError(error)
        controller = runtime['Controller'](fn, source, elapsed)
        active = spec

    if args.mode not in ('idle', 'clef', 'hybrid'):
        activate(config['skill'], 0)
    coach_class=Coach
    if args.mode=='hybrid' and args.hybrid_variant=='budgeted':
        from clef.budgeted import BudgetCoach
        coach_class=BudgetCoach
    coach = coach_class(args, config['brief'], None if args.mode == 'hybrid' else config['skill']) if args.mode in ('coach', 'mock', 'hybrid') else None
    decision = None
    hybrid = None
    if args.mode == 'clef':
        sys.path.insert(0, str(HERE.parent / 'clef'))
        from decision_backend import ClefDecision
        decision = ClefDecision(clef_loaded, config['brief'], args.image_side, args.decision_max_age)
    if args.mode == 'hybrid':
        sys.path.insert(0, str(HERE.parent / 'clef'))
        from clef.hybrid import HybridPlayer
        if args.hybrid_variant=='budgeted':
            from clef.budgeted import BudgetedPlayer as HybridPlayer
        hybrid = HybridPlayer(clef_loaded,runtime,config['brief'],args.image_side,args.decision_max_age,
                              allow_functions=args.hybrid_variant != 'prompt')
        decision = hybrid.decision
    if game == 'breakout' and args.mode != 'idle' and getattr(args,'launch_helper','shared')=='shared':
        await inputs.apply('tap Space')
    initial_frames = await page.evaluate('window.__bench.frames')
    start = time.monotonic()
    previous, frames, samples = None, [], []
    ticks, latencies, gaps, actions = 0, [], [], []
    prev_tick = start
    last_screenshot = None
    pending_ticks = 0
    try:
        while time.monotonic()-start < args.seconds:
            tick = time.monotonic()
            elapsed = tick-start
            gaps.append(tick-prev_tick)
            prev_tick = tick
            png = await canvas.screenshot(timeout=5000)
            last_screenshot = png
            image = Image.open(io.BytesIO(png)).convert('RGB')
            view = runtime['ctl_view'](image)
            tracker.update(view, elapsed)
            samples = (samples + [(elapsed, view)])[-3:]
            frames = (frames + [png])[-2:]
            command = '' if decision else 'wait 100'
            pending_this_tick = False
            if controller:
                command, error = controller.call(view, previous, elapsed, tracker)
                if error or command == 'DONE':
                    events.append({'t': round(elapsed, 2), 'event': 'handback', 'reason': error or 'missing observations'})
                    controller = None
                    command = 'wait 100'
            if coach:
                if args.hybrid_variant=='budgeted':
                    hybrid.set_budget(args.seconds-elapsed,args.seconds)
                # No scoring state is included in this runtime context.
                feedback = {'last_actions': actions[-5:]}
                feedback.update(hybrid.feedback() if hybrid else {'active_skill': active,
                    'controller': controller.status(elapsed) + '\n' + controller.src if controller else 'none'})
                proposal = coach.poll(elapsed, frames, feedback)
                if coach.future is not None and not coach.future.done():
                    pending_this_tick = True
                if proposal is not None:
                    try:
                        if hybrid:
                            hybrid.apply(proposal,elapsed,samples,tracker)
                        if 'skill' in proposal:
                            activate(proposal['skill'], elapsed)
                            events.append({'t': round(elapsed, 2), 'event': 'activate', 'skill': active})
                        if 'code' in proposal:
                            code = proposal['code']
                            if not isinstance(code, str):
                                raise ValueError('code must be a Python string')
                            fn, error = runtime['ctl_compile'](code)
                            if not error:
                                error = runtime['ctl_trial'](fn, code, samples, tracker)
                            if error:
                                raise ValueError(error)
                            controller = runtime['Controller'](fn, code, elapsed)
                            active = {'name': 'custom'}
                            events.append({'t': round(elapsed, 2), 'event': 'custom_controller'})
                        if 'action' in proposal:
                            command = proposal['action']
                            if not isinstance(command, str) or len(command) > 100:
                                raise ValueError('invalid action')
                    except (ValueError, KeyError, TypeError) as error:
                        events.append({'t': round(elapsed, 2), 'event': 'reject', 'reason': str(error)[:120]})
                        if hybrid:
                            hybrid.events.append({'t':elapsed,'event':'plan_rejected','reason':str(error)[:160]})
                            if args.hybrid_variant=='budgeted':
                                hybrid.replan_reasons.add('plan_activation_rejected')
            if decision:
                chosen = (hybrid.step(elapsed,frames,view,previous,tracker) if hybrid
                          else decision.poll(elapsed, frames))
                if chosen is not None:
                    command = chosen
                if decision.future is not None and not decision.future.done():
                    pending_this_tick = True
            pending_ticks += int(pending_this_tick)
            # Visible-only restart probe; it does not inspect hidden ball state.
            # Space only launches a stopped ball in this sample and is harmless while playing.
            if game == 'breakout' and args.mode != 'idle' and ticks % 10 == 0 and getattr(args,'launch_helper','shared')=='shared':
                await page.keyboard.press('Space')
            try:
                await inputs.apply(command)
            except (ValueError, IndexError) as error:
                events.append({'t': round(elapsed, 2), 'event': 'bad_action', 'reason': str(error)[:100]})
                await inputs.apply('wait 100')
            actions.append(command)
            if len(actions) > 30:
                actions.pop(0)
            previous = view
            ticks += 1
            latencies.append(time.monotonic()-tick)
            await asyncio.sleep(max(0, 1/args.hz-(time.monotonic()-tick)))
        actual_seconds = time.monotonic()-start
        # Scorer-only channel: never sent to the policy or coach.
        state = await page.evaluate('window.__bench')
        if game == 'breakout':
            proxy = state['progress']/state['total']
        else:
            proxy = min(1, state['progress']/(20 if game == 'pong' else 10))
        result = {'game': game, 'seed': seed, 'mode': args.mode, 'duration_s': round(actual_seconds, 3),
                  'raw': state, 'metric': config['metric'], 'proxy_index': round(proxy, 5),
                  'ticks': ticks, 'controller_hz': round(ticks/actual_seconds, 2),
                  'game_fps': round((state['frames']-initial_frames)/actual_seconds, 2),
                  'max_tick_gap_s': round(max(gaps), 3),
                  'median_tick_work_s': round(statistics.median(latencies), 4),
                  'ticks_while_coach_pending': pending_ticks, 'events': events,
                  'coach': coach.events if coach else [], 'api_calls': coach.calls if coach else 0,
                  'model': args.model if args.mode == 'coach' else None,
                  'backend': args.backend if args.mode == 'coach' else None}
        if decision:
            measured = [e['latency_s'] for e in decision.events if 'latency_s' in e]
            result['model'] = 'Cloudflare/clef-flash'
            result['backend'] = 'joint_schema_head'
            result['decision'] = {'calls': decision.calls, 'events': decision.events,
                                  'median_latency_s': statistics.median(measured) if measured else None,
                                  'p95_latency_s': float(np.percentile(measured, 95)) if measured else None}
        if hybrid:
            result['coach_model'] = args.model
            result['coach_backend'] = args.backend
            result['hybrid'] = hybrid.feedback()
            result['hybrid_variant'] = args.hybrid_variant
        result['launch_helper']=getattr(args,'launch_helper','shared')
        if last_screenshot:
            (output / f'{game}-seed{seed}-{args.mode}.png').write_bytes(last_screenshot)
        return result
    finally:
        if coach:
            coach.close(wait=args.mode=='hybrid')
        if decision:
            decision.close()
        await context.close()


async def main(args, runtime=None):
    if args.mode in ('coach','hybrid') and args.backend == 'openrouter':
        if not os.getenv('OPENROUTER_API_KEY'):
            raise RuntimeError('set OPENROUTER_API_KEY locally; do not put keys in source files')
        preflight(args.model)
    runtime = runtime or load_runtime(args.source_notebook)
    clef_loaded = None
    if args.mode in ('clef','hybrid'):
        if not args.clef_path:
            raise RuntimeError('--clef-path must identify the downloaded release')
        sys.path.insert(0, str(HERE.parent / 'clef'))
        from decision_backend import load_clef
        clef_loaded = load_clef(args.clef_path)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    results = []
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True, args=['--mute-audio', '--disable-background-timer-throttling', '--disable-renderer-backgrounding'])
        try:
            for game in args.games:
                for seed in args.seeds:
                    result = await run_episode(browser, args, runtime, game, seed, output, clef_loaded)
                    results.append(result)
                    print(json.dumps(result), flush=True)
                    report = {'kind': 'development proxy; not Kaggle or human-normalized',
                              'created_at': datetime.now(timezone.utc).isoformat(),
                              'mean_proxy_index': statistics.mean(r['proxy_index'] for r in results),
                              'results': results}
                    (output / 'results.json').write_text(json.dumps(report, indent=2)+'\n')
        finally:
            await browser.close()


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode', choices=['idle', 'skills', 'mock', 'coach', 'clef', 'hybrid'], default='skills')
    p.add_argument('--clef-path', default=None)
    p.add_argument('--hybrid-variant',choices=['prompt','functions','budgeted'],default='functions')
    p.add_argument('--coach-json-schema',action='store_true',help='Budgeted arm only: use schema transport on a verified compatible endpoint; no retry fallback')
    p.add_argument('--launch-helper',choices=['shared','off'],default='shared')
    p.add_argument('--image-side', type=int, default=384)
    p.add_argument('--decision-max-age', type=float, default=2)
    p.add_argument('--games', nargs='+', choices=list(GAMES), default=['breakout','pong','snake'])
    p.add_argument('--seeds', nargs='+', type=int, default=[0, 1])
    p.add_argument('--seconds', type=float, default=60)
    p.add_argument('--hz', type=float, default=5)
    p.add_argument('--game-fps',type=int,choices=[20,60],default=60)
    p.add_argument('--model', default='qwen/qwen3.8-27b:free')
    p.add_argument('--backend', choices=['openrouter', 'local'], default='openrouter')
    p.add_argument('--api-base', default='http://127.0.0.1:8001/v1')
    p.add_argument('--coach-every', type=float, default=20)
    p.add_argument('--max-calls', type=int, default=3)
    p.add_argument('--api-timeout', type=float, default=25)
    p.add_argument('--max-age', type=float, default=15)
    p.add_argument('--mock-delay', type=float, default=4)
    p.add_argument('--source-notebook', default=None)
    p.add_argument('--output', default=str(HERE/'results'/'latest'))
    return p


if __name__ == '__main__':
    args = parser().parse_args()
    if args.seconds <= 0 or not 0 < args.hz <= 20 or args.coach_every < 3:
        raise SystemExit('seconds > 0, 0 < hz <= 20 and coach-every >= 3 required')
    asyncio.run(main(args))
