"""Embedded after QwenAgent in the GGA notebook; no extra Kaggle inputs required.

This is a deterministic skill selector/controller library, not a trained policy.
Templates use the original controller compiler, execution budget and pixel API.
"""
import json
import math
import re
from collections import deque


SKILLS = {
    'aim_retreat': {
        'description': 'Top-down shooter: aim at nearest target, retreat when close, approach when far. Assumes screen-axis movement.',
        'tags': 'shooter arena asteroid enemy fire combat top-down',
        'defaults': {'player_rgb': [240, 240, 240], 'target_rgb': [200, 40, 40],
                     'tol': 40, 'min_n': 2, 'safe_distance': 180, 'lead_s': 0.2,
                     'left': 'a', 'right': 'd', 'up': 'w', 'down': 's',
                     'fire': 'Mouse', 'missing_limit': 5},
        'source': '''def control(s):
    p = s.me() or s.nearest(s.find(P['player_rgb'], tol=P['tol'], min_n=P['min_n']), 500, 500)
    targets = [b for b in s.find(P['target_rgb'], tol=P['tol'], min_n=P['min_n']) if not b.static]
    f = s.nearest(targets, p.x, p.y) if p else None
    if not p or not f:
        s.mem['missing'] = s.mem.get('missing', 0) + 1
        return 'DONE' if s.mem['missing'] >= P['missing_limit'] else 'wait 100'
    s.mem['missing'] = 0
    dx, dy = f.x - p.x, f.y - p.y
    distance = s.dist(p, f)
    keys = []
    if distance < P['safe_distance'] or distance > P['safe_distance'] * 1.5:
        direction = -1 if distance < P['safe_distance'] else 1
        if abs(dx) > abs(dy):
            keys = [P['right'] if direction * dx > 0 else P['left']]
        else:
            keys = [P['down'] if direction * dy > 0 else P['up']]
    if p.x < 60 and P['left'] in keys or p.x > 940 and P['right'] in keys:
        keys = [P['down'] if p.y < 500 else P['up']]
    if p.y < 60 and P['up'] in keys or p.y > 940 and P['down'] in keys:
        keys = [P['right'] if p.x < 500 else P['left']]
    x, y = s.lead(f, P['lead_s'])
    keys.append(P['fire'])
    suffix = f' {x} {y}' if P['fire'] == 'Mouse' else ''
    return 'hold ' + '+'.join(keys) + suffix
''',
    },
    'dodge': {
        'description': 'Top-down survival: choose a safe cardinal move or stay from observed threat positions. Assumes screen-axis movement; no pathfinding.',
        'tags': 'dodge bullet survival avoid hazard arena',
        'defaults': {'player_rgb': [240, 240, 240], 'target_rgb': [255, 80, 0],
                     'tol': 40, 'min_n': 2, 'step': 70, 'margin': 60,
                     'left': 'a', 'right': 'd', 'up': 'w', 'down': 's', 'missing_limit': 5},
        'source': '''def control(s):
    p = s.me() or s.nearest(s.find(P['player_rgb'], tol=P['tol'], min_n=P['min_n']), 500, 500)
    threats = [b for b in s.find(P['target_rgb'], tol=P['tol'], min_n=P['min_n']) if not b.static]
    if not p or not threats:
        s.mem['missing'] = s.mem.get('missing', 0) + 1
        return 'DONE' if s.mem['missing'] >= P['missing_limit'] else 'wait 100'
    s.mem['missing'] = 0
    d, m = P['step'], P['margin']
    choices = [('', p.x, p.y), (P['left'], p.x-d, p.y), (P['right'], p.x+d, p.y),
               (P['up'], p.x, p.y-d), (P['down'], p.x, p.y+d)]
    valid = [(key,x,y) for key,x,y in choices if m <= x <= 999-m and m <= y <= 999-m]
    if not valid:
        return 'DONE'
    def value(item):
        key,x,y = item
        return min((x-b.x)**2 + (y-b.y)**2 for b in threats)
    key,x,y = max(valid, key=value)
    return 'hold ' + key if key else 'wait 100'
''',
    },
    'paddle_follow': {
        'description': 'Paddle/catcher: follow target on one axis with a deadband. Confirm left/right or up/down controls first.',
        'tags': 'paddle pong breakout catcher ball catch',
        'defaults': {'player_rgb': [240, 240, 240], 'target_rgb': [255, 255, 0],
                     'tol': 35, 'min_n': 2, 'axis': 'x', 'deadband': 20,
                     'player_x': 500, 'player_y': 850, 'target_max_w': 1000, 'target_max_h': 1000,
                     'negative': 'ArrowLeft', 'positive': 'ArrowRight', 'lead_s': 0.2,
                     'missing_limit': 5},
        'source': '''def control(s):
    p = s.me() or s.nearest(s.find(P['player_rgb'], tol=P['tol'], min_n=P['min_n']), P['player_x'], P['player_y'])
    targets = [b for b in s.find(P['target_rgb'], tol=P['tol'], min_n=P['min_n']) if not b.static and b.w <= P['target_max_w'] and b.h <= P['target_max_h']]
    target = s.nearest(targets, p.x, p.y) if p else None
    if not p or not target:
        s.mem['missing'] = s.mem.get('missing', 0) + 1
        return 'DONE' if s.mem['missing'] >= P['missing_limit'] else 'wait 100'
    s.mem['missing'] = 0
    x,y = s.lead(target, P['lead_s'])
    delta = x-p.x if P['axis'] == 'x' else y-p.y
    if abs(delta) <= P['deadband']:
        return 'wait 100'
    return 'hold ' + (P['negative'] if delta < 0 else P['positive'])
''',
    },
    'merge_cycle': {
        'description': '2048-like unlimited-move merge games ONLY: alternate corner directions and periodically escape. Not a general puzzle solver.',
        'tags': '2048 merge sliding tile unlimited corner',
        'defaults': {'primary': 'ArrowDown', 'secondary': 'ArrowLeft',
                     'escape': 'ArrowRight', 'escape_every': 12},
        'source': '''def control(s):
    n = s.mem.get('moves', 0) + 1
    s.mem['moves'] = n
    key = P['escape'] if n % P['escape_every'] == 0 else (P['primary'] if n % 2 else P['secondary'])
    return 'tap ' + key
''',
    },
}


SKILLS.update({
    'collect_goal': {
        'description': 'Open-space collection/exploration: approach a visible coloured goal. No wall or trap model; hand back when position stalls.',
        'tags': 'adventure collect exploration mining goal resource dungeon',
        'defaults': {'player_rgb': [240,240,240], 'target_rgb': [200,40,40],
                     'tol': 35, 'min_n': 2, 'deadband': 20, 'missing_limit': 5,
                     'left': 'ArrowLeft', 'right': 'ArrowRight', 'up': 'ArrowUp', 'down': 'ArrowDown'},
        'source': '''def control(s):
    p = s.me() or s.nearest(s.find(P['player_rgb'], tol=P['tol'], min_n=P['min_n']), 500, 500)
    g = s.nearest(s.find(P['target_rgb'], tol=P['tol'], min_n=P['min_n']), p.x, p.y) if p else None
    if not p or not g:
        s.mem['missing'] = s.mem.get('missing', 0) + 1
        return 'DONE' if s.mem['missing'] >= P['missing_limit'] else 'wait 100'
    s.mem['missing'] = 0
    old = s.mem.get('position', (p.x, p.y))
    s.mem['stuck'] = s.mem.get('stuck', 0) + 1 if abs(p.x-old[0])+abs(p.y-old[1]) < 3 else 0
    s.mem['position'] = (p.x, p.y)
    if s.mem['stuck'] > 12:
        return 'DONE'
    dx,dy = g.x-p.x,g.y-p.y
    if max(abs(dx),abs(dy)) <= P['deadband']:
        return 'wait 100'
    key = (P['right'] if dx > 0 else P['left']) if abs(dx) > abs(dy) else (P['down'] if dy > 0 else P['up'])
    return 'hold ' + key
''',
    },
    'lane_avoid': {
        'description': 'Three-lane runner/racer: choose lane with largest clearance from visible hazards near the player. Requires calibrated lane positions.',
        'tags': 'racing lane runner obstacle traffic survival',
        'defaults': {'player_rgb': [240,240,240], 'target_rgb': [200,40,40],
                     'tol': 35, 'min_n': 2, 'lane_left': 250, 'lane_center': 500,
                     'lane_right': 750, 'danger_y': 220, 'deadband': 30,
                     'negative': 'ArrowLeft', 'positive': 'ArrowRight', 'missing_limit': 5},
        'source': '''def control(s):
    p = s.me() or s.nearest(s.find(P['player_rgb'], tol=P['tol'], min_n=P['min_n']), 500, 850)
    if not p:
        s.mem['missing'] = s.mem.get('missing', 0) + 1
        return 'DONE' if s.mem['missing'] >= P['missing_limit'] else 'wait 100'
    s.mem['missing'] = 0
    hazards = [b for b in s.find(P['target_rgb'], tol=P['tol'], min_n=P['min_n']) if abs(b.y-p.y) < P['danger_y']]
    lanes = [P['lane_left'],P['lane_center'],P['lane_right']]
    def value(x):
        return min([abs(x-b.x)-b.w/2 for b in hazards] or [1000])-abs(x-p.x)*0.1
    x = max(lanes, key=value)
    if abs(x-p.x) <= P['deadband']:
        return 'wait 100'
    return 'hold ' + (P['negative'] if x < p.x else P['positive'])
''',
    },
    'flap_band': {
        'description': 'Flappy/altitude control: tap to stay inside a configured vertical band. Does not detect pipe gaps; edit target height from observations.',
        'tags': 'flappy bird physics altitude balancing arcade',
        'defaults': {'player_rgb': [240,240,240], 'tol': 35, 'min_n': 2,
                     'target_y': 450, 'deadband': 30, 'cooldown_s': 0.3,
                     'jump': 'Space', 'missing_limit': 5},
        'source': '''def control(s):
    p = s.me() or s.nearest(s.find(P['player_rgb'], tol=P['tol'], min_n=P['min_n']), 300, 500)
    if not p:
        s.mem['missing'] = s.mem.get('missing', 0) + 1
        return 'DONE' if s.mem['missing'] >= P['missing_limit'] else 'wait 100'
    s.mem['missing'] = 0
    if p.y > P['target_y']+P['deadband'] and s.t-s.mem.get('flap', -10) >= P['cooldown_s']:
        s.mem['flap'] = s.t
        return 'tap ' + P['jump']
    return 'wait 100'
''',
    },
    'platform_jump': {
        'description': 'Simple rightward runner: move and jump at visible same-height obstacles. No gap detection or landing search; unsuitable for precision/vertical platforming without edits.',
        'tags': 'platformer jumping scrolling obstacle runner',
        'defaults': {'player_rgb': [240,240,240], 'target_rgb': [200,40,40],
                     'tol': 35, 'min_n': 2, 'lookahead': 140, 'cooldown_s': 0.8,
                     'positive': 'ArrowRight', 'jump': 'Space', 'missing_limit': 5},
        'source': '''def control(s):
    p = s.me() or s.nearest(s.find(P['player_rgb'], tol=P['tol'], min_n=P['min_n']), 300, 700)
    if not p:
        s.mem['missing'] = s.mem.get('missing', 0) + 1
        return 'DONE' if s.mem['missing'] >= P['missing_limit'] else 'wait 100'
    s.mem['missing'] = 0
    hazards = s.find(P['target_rgb'], tol=P['tol'], min_n=P['min_n'])
    danger = any(0 < b.x-p.x < P['lookahead'] and abs(b.y-p.y) < (b.h+p.h)/2+30 for b in hazards)
    if danger and s.t-s.mem.get('jump', -10) >= P['cooldown_s']:
        s.mem['jump'] = s.t
        return 'hold ' + P['positive'] + '+' + P['jump']
    return 'hold ' + P['positive']
''',
    },
    'grid_path': {
        'description': 'Small visible grid maze: bounded BFS to coloured goal around rectangular wall blobs. Needs calibrated grid and distinguishable head/player; no Sokoban, hidden cells or moving-body prediction.',
        'tags': 'maze grid snake pathfinding dungeon puzzle exploration',
        'defaults': {'player_rgb': [240,240,240], 'target_rgb': [200,40,40],
                     'wall_rgb': [80,80,80], 'tol': 20, 'min_n': 2,
                     'cols': 10, 'rows': 10, 'origin_x': 0, 'origin_y': 0,
                     'cell_w': 100, 'cell_h': 100, 'missing_limit': 5,
                     'left': 'ArrowLeft', 'right': 'ArrowRight', 'up': 'ArrowUp', 'down': 'ArrowDown'},
        'source': '''def control(s):
    p = s.me() or s.nearest(s.find(P['player_rgb'], tol=P['tol'], min_n=P['min_n']), 500, 500)
    g = s.nearest(s.find(P['target_rgb'], tol=P['tol'], min_n=P['min_n']), p.x, p.y) if p else None
    if not p or not g:
        s.mem['missing'] = s.mem.get('missing', 0) + 1
        return 'DONE' if s.mem['missing'] >= P['missing_limit'] else 'wait 100'
    s.mem['missing'] = 0
    def cell(b):
        return (int((b.x-P['origin_x'])/P['cell_w']),int((b.y-P['origin_y'])/P['cell_h']))
    start,goal = cell(p),cell(g)
    walls = s.find(P['wall_rgb'], tol=P['tol'], min_n=P['min_n'])
    blocked = set()
    for y in range(P['rows']):
        for x in range(P['cols']):
            cx,cy = P['origin_x']+(x+0.5)*P['cell_w'],P['origin_y']+(y+0.5)*P['cell_h']
            if any(abs(cx-b.x)<=b.w/2 and abs(cy-b.y)<=b.h/2 for b in walls):
                blocked.add((x,y))
    queue,seen = [(start,'')],{start}
    moves = [(-1,0,P['left']),(1,0,P['right']),(0,-1,P['up']),(0,1,P['down'])]
    for i in range(P['cols']*P['rows']):
        if i >= len(queue):
            return 'DONE'
        node,first = queue[i]
        if node == goal:
            return 'tap '+first if first else 'wait 100'
        for dx,dy,key in moves:
            nxt = (node[0]+dx,node[1]+dy)
            if 0<=nxt[0]<P['cols'] and 0<=nxt[1]<P['rows'] and nxt not in seen and nxt not in blocked:
                seen.add(nxt)
                queue.append((nxt,first or key))
    return 'DONE'
''',
    },
    'click_target': {
        'description': 'Visible target clicking/incremental resource collection. Clicks nearest configured colour with cooldown; no purchase, economy or projectile model.',
        'tags': 'clicker incremental economy mining target shooting simulation resource',
        'defaults': {'target_rgb': [200,40,40], 'tol': 25, 'min_n': 2,
                     'cooldown_s': 0.5, 'missing_limit': 5},
        'source': '''def control(s):
    g = s.nearest(s.find(P['target_rgb'], tol=P['tol'], min_n=P['min_n']), 500, 500)
    if not g:
        s.mem['missing'] = s.mem.get('missing', 0) + 1
        return 'DONE' if s.mem['missing'] >= P['missing_limit'] else 'wait 100'
    s.mem['missing'] = 0
    if s.t-s.mem.get('click', -10) < P['cooldown_s']:
        return 'wait 100'
    s.mem['click'] = s.t
    return 'click ' + str(int(g.x)) + ' ' + str(int(g.y))
''',
    },
})

# Familiar names describe mechanics only. All executable templates above are
# original; recipes that need search/state extraction explicitly say so.
ARCHETYPES = {
    'precision_platformer': ('platform_jump', 'Estimate jump arc and landing intervals; edit before use for gaps.'),
    'scrolling_platformer': ('platform_jump', 'Account for camera motion; detect leading obstacles and gaps.'),
    'obstacle_runner': ('platform_jump', 'Calibrate approach distance, jump duration and cooldown.'),
    'vertical_climber': ('flap_band', 'Requires reachable-platform graph and landing search; altitude control alone is insufficient.'),
    'space_shooter': ('aim_retreat', 'Verify thrust/rotation versus screen-axis movement before selection.'),
    'twin_stick_shooter': ('aim_retreat', 'Separate aim, movement, firing and safe engagement range.'),
    'bullet_hell': ('dodge', 'Edit to predict projectile motion and collision corridors.'),
    'target_shooting': ('click_target', 'Calibrate aim, target timing and fire key.'),
    'sokoban': (None, 'Extract walls, boxes and goals; search pushes with deadlock checks in turns mode.'),
    'tetris': (None, 'Extract board and piece; enumerate placements and score holes, height and clears.'),
    'tile_matching': (None, 'Extract tile identities; enumerate legal swaps and evaluate matches before acting.'),
    'maze': ('grid_path', 'Calibrate visible grid, wall segmentation and step input.'),
    'top_down_racing': (None, 'Estimate track tangent, curvature, velocity and braking; requires custom steering controller.'),
    'lane_racing': ('lane_avoid', 'Calibrate lane centers and whether keys switch lanes or move continuously.'),
    'obstacle_racing': ('lane_avoid', 'Predict time to collision; add throttle/brake when required.'),
    'snake': ('grid_path', 'Requires distinguishable head and occupied body cells, no-reversal constraint and tail dynamics; edit before use.'),
    'enemy_avoidance': ('dodge', 'Track threat velocity and avoid trapping at walls.'),
    'wave_survival': ('aim_retreat', 'Combine threat avoidance, aiming, collection and cooldown management.'),
    'tower_defence': (None, 'Infer path, costs and tower coverage; plan affordable placements and upgrades.'),
    'resource_strategy': (None, 'Extract resources, costs and production; plan actions under a budget.'),
    'unit_deployment': (None, 'Estimate unit roles, costs, lanes and counter matchups; plan timed deployments.'),
    'breakout': ('paddle_follow', 'Calibrate paddle axis; add reflected ball intercept prediction when useful.'),
    'pong': ('paddle_follow', 'Calibrate controlled paddle and ball; predict wall bounces and intercept.'),
    'flappy_bird': ('flap_band', 'Detect next gap and edit target altitude; fixed band alone cannot navigate varying gaps.'),
    'projectile_launching': (None, 'Estimate gravity and launch response with bounded probes, then solve trajectory.'),
    'balancing': ('flap_band', 'Only altitude tapping is implemented; other balance controls need angle/velocity feedback.'),
    'physics_puzzle': (None, 'Infer objects and constraints; plan causal interventions with limited actions.'),
    'mining': ('collect_goal', 'Approach resources; add mining key, inventory and return-to-base decisions.'),
    'incremental_economy': ('click_target', 'Collect resources; purchases need explicit affordability and return-on-investment reasoning.'),
    'factory_management': (None, 'Model recipe dependencies, throughput and bottlenecks; plan placement and routing.'),
    'dungeon_crawler': ('grid_path', 'Navigate visible walls; add combat, doors, inventory and exploration memory.'),
    'exploration_collection': ('collect_goal', 'Track visited regions; switch to map planning around obstacles.'),
}


def validate_params(name, supplied, named_keys=()):
    if name not in SKILLS:
        raise ValueError('unknown skill: ' + str(name))
    if not isinstance(supplied, dict):
        raise ValueError('params must be a JSON object')
    defaults = SKILLS[name]['defaults']
    unknown = set(supplied) - set(defaults)
    if unknown:
        raise ValueError('unknown parameters: ' + ', '.join(sorted(unknown)))
    p = dict(defaults, **supplied)
    ranges = {'tol': (0, 120), 'min_n': (1, 1000), 'safe_distance': (30, 600),
              'lead_s': (0, 0.45), 'missing_limit': (1, 20), 'step': (10, 200),
              'margin': (0, 200), 'deadband': (0, 200), 'escape_every': (3, 100),
              'player_x': (0, 999), 'player_y': (0, 999),
              'target_max_w': (1, 1000), 'target_max_h': (1, 1000),
              'lane_left': (0,999), 'lane_center': (0,999), 'lane_right': (0,999),
              'danger_y': (20,500), 'target_y': (0,999), 'cooldown_s': (0.2,10),
              'lookahead': (10,400), 'cols': (2,12), 'rows': (2,12),
              'origin_x': (0,999), 'origin_y': (0,999), 'cell_w': (10,500), 'cell_h': (10,500)}
    integer_fields = {'tol', 'min_n', 'missing_limit', 'escape_every', 'cols', 'rows'}
    key_fields = {'left', 'right', 'up', 'down', 'fire', 'negative', 'positive',
                  'primary', 'secondary', 'escape', 'jump'}
    allowed_keys = set(named_keys) | {'ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown',
                                    'Space', 'Enter', 'Shift', 'Tab', 'Escape'}
    for key, value in p.items():
        if key.endswith('_rgb'):
            if not isinstance(value, list) or len(value) != 3 or any(type(v) is not int or not 0 <= v <= 255 for v in value):
                raise ValueError(key + ' must be three RGB integers in [0,255]')
        elif key in ranges:
            lo, hi = ranges[key]
            if type(value) not in (int, float) or not math.isfinite(value) or not lo <= value <= hi:
                raise ValueError(f'{key} must be in [{lo},{hi}]')
            if key in integer_fields and type(value) is not int:
                raise ValueError(key + ' must be an integer')
        elif key in key_fields:
            if not isinstance(value, str) or not (value in allowed_keys or len(value) == 1 and value.isascii() and value.isalnum() or key == 'fire' and value == 'Mouse'):
                raise ValueError('invalid key for ' + key)
        elif key == 'axis' and value not in ('x', 'y'):
            raise ValueError('axis must be x or y')
    if name == 'lane_avoid' and not p['lane_left'] < p['lane_center'] < p['lane_right']:
        raise ValueError('lane centers must increase from left to right')
    if name == 'grid_path' and (p['origin_x']+p['cols']*p['cell_w'] > 1000 or p['origin_y']+p['rows']*p['cell_h'] > 1000):
        raise ValueError('grid must fit inside the game view')
    return p


def render_skill(name, params, named_keys=()):
    p = validate_params(name, params, named_keys)
    # Python literal, never interpolated executable user text.
    return ('P = ' + repr(p) + '\n' + SKILLS[name]['source']).rstrip()


def skill_context(text, active=None, limit=2):
    """Cheap lexical retrieval; the full catalog remains available to the coach."""
    words = set(re.findall(r'[a-z0-9]+', text.lower()))
    ranked = sorted(SKILLS, key=lambda n: (-len(words & set(SKILLS[n]['tags'].split())), n))
    if active in SKILLS:
        ranked.remove(active)
        ranked.insert(0, active)
    parts = ['SKILL CATALOG (selection is yours; do not infer controls from genre alone):']
    parts += [name + ': ' + item['description'] for name, item in SKILLS.items()]
    recipes = sorted(ARCHETYPES, key=lambda n: (-len(words & set(n.replace('_',' ').split())), n))
    parts.append('APPROACH INDEX (recipes, not solved games): ' + ', '.join(ARCHETYPES))
    for name in recipes[:2]:
        seed, guidance = ARCHETYPES[name]
        parts.append('APPROACH ' + name + '; starter=' + str(seed) + '; ' + guidance)
    for name in ranked[:limit]:
        item = SKILLS[name]
        parts += [f'TEMPLATE {name}; defaults={json.dumps(item["defaults"])}', item['source']]
    return '\n'.join(parts)


SKILL_INSTRUCTIONS = '''
Reusable controller skills are available. Prefer a configured skill over writing a controller from scratch when its assumptions match the screenshots and brief. First establish controls and observed object colours; defaults are examples, not observations. Skill coordinates are 0-999 in the cropped game view.
To activate/configure, put this single JSON line BEFORE CODE:
SKILL: {"name":"paddle_follow","params":{"player_rgb":[240,240,240],"target_rgb":[255,255,0]}}
CODE: skill
All catalog names are selectable even when their source is not retrieved. For unchanged skill code use CODE: keep. To stop use CODE: none. For deliberate limited-move puzzles use MODE: turns and CODE: none. Never select merge_cycle unless the brief/screenshots establish an unlimited-move sliding merge game.
To edit a retrieved template, return complete Python (including P and def control(s)) under CODE: as usual; it uses the existing compiler and execution budget. A custom controller must preserve appropriate uncertainty/handback checks.
SKILL_RUNTIME reports execution and missing-observation handbacks; these are not reward or success estimates. Compare screenshots and score progression yourself. Revise parameters, change skill, or use custom code if progress stalls. Existing actor remains the fallback.
Review experience on each coach response using one optional single JSON line:
SKILL_REVIEW: {"decision":"keep","evidence":"observed score rose from 2 to 3; no death in the last two frames"}
Allowed decisions: keep, tune, edit, switch, stop. Evidence must describe actual observations, uncertainty and failures; never invent accuracy or score. Reviews are bounded per-game memory, not training or verified rewards. Use tune with a new SKILL configuration; edit with full CODE; switch with another skill. A review alone does not change inputs. For an edited template, its source and parent skill are retained in runtime feedback so you can revise it again. Recipes with no starter require custom planning; they are not executable solvers. Detect unmet assumptions and hand back rather than repeatedly executing an unsuitable skill.
'''


def install_skill_layer(ns):
    """Attach after the original QwenAgent definition, before the routing agent."""
    cls = ns['QwenAgent']
    if getattr(cls, '_skill_layer_installed', False):
        return
    original_new = cls._new_game
    original_plan = cls._plan_request
    original_advice = cls._ctl_advice
    original_step = cls._ctl_step

    def new_game(self):
        original_new(self)
        self.active_skill = None
        self.skill_events = deque(maxlen=24)
        self.skill_reviews = deque(maxlen=8)

    def plan_request(self, info, el, refused):
        request = list(original_plan(self, info, el, refused))
        active = self.active_skill or {}
        context = skill_context(self._brief(info) + '\n' + self.notes, active.get('parent') or active.get('name'))
        c = self.ctl
        runtime = {'active': active, 'controller_on': bool(c and c.on),
                   'calls': c.n if c else 0, 'recent_events': list(self.skill_events)[-6:],
                   'experience': list(self.skill_reviews)}
        if c and active.get('name') == 'custom':
            runtime['editable_source'] = c.src
        request[2] += '\n' + context + '\nSKILL_RUNTIME: ' + json.dumps(runtime)
        return tuple(request)

    def advice(self, out):
        review = re.search(r'(?im)^\s*SKILL_REVIEW\s*:\s*(\{[^\n]*\})\s*$', out)
        if review:
            try:
                item = json.loads(review.group(1))
                if (isinstance(item, dict) and set(item) == {'decision','evidence'}
                    and item['decision'] in ('keep','tune','edit','switch','stop')
                    and isinstance(item['evidence'], str) and 0 < len(item['evidence']) <= 600):
                    self.skill_reviews.append(dict(item, t=self.last_elapsed,
                                                  skill=dict(self.active_skill or {})))
            except (ValueError, TypeError):
                pass
        match = re.search(r'(?im)^\s*CODE\s*:\s*([^\n]*)', out)
        if not match:
            return original_advice(self, out)
        command = match.group(1).strip().lower()
        if command != 'skill':
            result = original_advice(self, out)
            if command.startswith(('none', 'no', 'stop', 'n/a', '-')):
                self.active_skill = None
            elif 'def control' in out[match.end():] or 'def control' in match.group(1):
                if self.ctl and self.ctl.on and not self.ctl_note:
                    parent = (self.active_skill or {}).get('parent', (self.active_skill or {}).get('name'))
                    self.active_skill = {'name': 'custom', 'parent': parent} if parent else {'name': 'custom'}
            return result
        try:
            selection = re.search(r'(?im)^\s*SKILL\s*:\s*(\{[^\n]*\})\s*$', out)
            if not selection:
                raise ValueError('CODE: skill requires a single-line SKILL JSON object')
            spec = json.loads(selection.group(1))
            if not isinstance(spec, dict) or set(spec) - {'name', 'params'} or not isinstance(spec.get('name'), str):
                raise ValueError('SKILL must contain name and optional params only')
            # Turn ownership wins: a skill must never run between deliberate turns.
            if re.search(r'(?im)^\s*MODE\s*:\s*turns\b', out):
                raise ValueError('skills require MODE: live; use CODE: none for deliberate turns')
            name = spec['name']
            params = validate_params(name, spec.get('params', {}), ns.get('NAMED_KEYS', ()))
            source = render_skill(name, params, ns.get('NAMED_KEYS', ()))
            # Delegate activation, dry run, renewal and failure handling to the original implementation.
            result = original_advice(self, 'CODE:\n' + source)
            if not self.ctl or self.ctl.src != source or not self.ctl.on:
                self.skill_events.append({'t': self.last_elapsed, 'event': 'reject', 'name': name,
                                          'reason': self.ctl_note[:160]})
                return result
            self.ctl_note = ''
            self.active_skill = {'name': name, 'params': params}
            self.skill_events.append({'t': self.last_elapsed, 'event': 'activate', 'name': name})
            return result
        except (ValueError, TypeError, KeyError) as error:
            self.ctl_note = 'skill rejected: ' + str(error)[:180]
            self.skill_events.append({'t': self.last_elapsed, 'event': 'reject', 'reason': self.ctl_note})

    def ctl_step(self, *args, **kwargs):
        controller = self.ctl
        was_on = bool(controller and controller.on)
        result = original_step(self, *args, **kwargs)
        if was_on and not controller.on and self.active_skill:
            self.skill_events.append({'t': self.last_elapsed, 'event': 'handback',
                                      'name': self.active_skill['name'], 'reason': controller.stopped})
        return result

    cls._new_game = new_game
    cls._plan_request = plan_request
    cls._ctl_advice = advice
    cls._ctl_step = ctl_step
    cls._skill_layer_installed = True
    ns['SYSTEM_PLAN'] += SKILL_INSTRUCTIONS
