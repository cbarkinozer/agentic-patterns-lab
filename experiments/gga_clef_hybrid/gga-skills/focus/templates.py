"""Genre programs built from the skills; each takes only what differs between games.

Each returns `act(screen, memory) -> action or None`; None hands the decision
back to the explorer (which also gets past menus).
"""

from collections.abc import Callable
from typing import Any

from skills import Action, Screen, Thing, distance

Program = Callable[[Screen, dict[str, Any]], Action | None]


def _find_myself(screen: Screen, memory: dict[str, Any]) -> Action | None:
    """Try each direction for a few decisions until the tracker knows "me"."""
    memory["probe"] = memory.get("probe", 0) + 1
    return screen.hold(("right", "down", "left", "up")[(memory["probe"] // 3) % 4])


def collect(goal: str, avoid: str | None = None, danger: float = 0.16) -> Program:
    """Top-down: go to the nearest goal thing, back away from threats."""

    def act(screen: Screen, memory: dict[str, Any]) -> Action | None:
        me = screen.me
        if me is None:
            return _find_myself(screen, memory)
        threats = [t for t in screen.find(avoid) if avoid and distance(t.at, me.at) < danger + t.w / 2]
        target = screen.nearest(screen.find(goal))
        dx = dy = 0.0
        if target:
            span = max(distance(target.at, me.at), 1e-3)
            dx, dy = (target.x - me.x) / span, (target.y - me.y) / span
        for threat in threats:
            gap = max(distance(threat.at, me.at), 1e-3)
            push = 2.5 * (danger + threat.w / 2 - gap) / danger
            dx += push * (me.x - threat.x) / gap
            dy += push * (me.y - threat.y) / gap
        if not (target or threats):
            return None
        return screen.move(dx, dy, dead=0.3 if threats else 0.15)

    return act


def clicker(target: str | None = None, smallest: float = 0.0005, largest: float = 0.08) -> Program:
    """Click a matching thing where it will be a moment from now."""

    def act(screen: Screen, memory: dict[str, Any]) -> Action | None:
        fits = screen.find(target, smallest, largest)
        if not fits:
            return None
        memory["turn"] = memory.get("turn", 0) + 1
        chosen = fits[memory["turn"] % len(fits)]
        return screen.click((chosen.x + 0.1 * chosen.vx, chosen.y + 0.1 * chosen.vy))

    return act


def lanes(catch: str | None, avoid: str | None) -> Program:
    """Things fall or approach; only left and right matter."""

    def act(screen: Screen, memory: dict[str, Any]) -> Action | None:
        me = screen.me
        if me is None:
            memory["probe"] = memory.get("probe", 0) + 1
            return screen.hold(("right", "left")[(memory["probe"] // 3) % 2])

        def soon(thing: Thing) -> float:
            return (me.y - thing.y) / thing.vy if thing.vy > 0.02 else 9.0

        above = [t for t in screen.find(avoid) if avoid and t.y < me.y and soon(t) < 1.2]
        blocked = [(t.x + t.vx * soon(t), (t.w + me.w) / 2 + 0.03) for t in above]

        def safe(x: float) -> bool:
            return all(abs(x - at) > room for at, room in blocked)

        wanted = [t for t in screen.find(catch) if catch and t.y < me.y and safe(t.x)]
        goal = max(wanted, key=lambda t: t.y).x if wanted else me.x
        if not safe(goal):
            spots = [i / 20 for i in range(1, 20) if safe(i / 20)]
            goal = min(spots, key=lambda x: abs(x - me.x), default=me.x)
        return screen.move(goal - me.x, 0)

    return act


def grid(goal: str, wall: str | None = None, avoid: str | None = None) -> Program:
    """Turn-based tiles: learn the step length, then route around blocked cells."""

    def act(screen: Screen, memory: dict[str, Any]) -> Action | None:
        me = screen.me
        memory["tick"] = memory.get("tick", 0) + 1
        if memory["tick"] % 2 == 0:  # let the step land before looking
            return "skip", {}
        if me is None:
            return screen.step(("right", "down", "left", "up")[(memory["tick"] // 2) % 4])
        last = memory.get("last")
        if last is not None:
            jump = distance(last[1], me.at)
            if jump > 0.02:
                memory["cell"] = jump
            else:
                memory.setdefault("walls", set()).add((_round(last[1]), last[0]))
        cell = memory.get("cell", max(me.w, me.h) * 1.4)
        target = screen.nearest(screen.find(goal))
        if target is None:
            return None
        solid = [t for colour in (wall, avoid) if colour for t in screen.find(colour)]
        way = _route(me.at, target.at, cell, screen, solid, memory.get("walls", set()))
        if way is None:
            return None
        memory["last"] = (way, me.at)
        return screen.step(way)

    return act


def _round(at: tuple[float, float]) -> tuple[float, float]:
    return round(at[0], 2), round(at[1], 2)


def _route(
    start: tuple[float, float],
    end: tuple[float, float],
    cell: float,
    screen: Screen,
    solid: list[Thing],
    walls: set[tuple[tuple[float, float], str]],
) -> str | None:
    """First step of a breadth-first path on a grid anchored at the player."""
    aspect = screen.size[0] / screen.size[1]
    step_x, step_y = cell, cell * aspect
    ways = {"right": (1, 0), "down": (0, 1), "left": (-1, 0), "up": (0, -1)}

    def place(node: tuple[int, int]) -> tuple[float, float]:
        return start[0] + node[0] * step_x, start[1] + node[1] * step_y

    def open_(node: tuple[int, int]) -> bool:
        x, y = place(node)
        inside = 0 <= x <= 1 and 0 <= y <= 1
        return inside and not any(
            abs(x - t.x) < t.w / 2 and abs(y - t.y) < t.h / 2 for t in solid
        )

    queue: list[tuple[tuple[int, int], str | None]] = [((0, 0), None)]
    seen = {(0, 0)}
    best: tuple[float, str | None] = (distance(start, end), None)
    for node, first in queue:
        if distance(place(node), end) < best[0]:
            best = (distance(place(node), end), first)
        for way, (dx, dy) in ways.items():
            after = (node[0] + dx, node[1] + dy)
            if after not in seen and (_round(place(node)), way) not in walls and open_(after):
                seen.add(after)
                queue.append((after, first or way))
    return best[1]


def shooter(enemy: str, keep: float = 0.25) -> Program:
    """Aim at the nearest enemy and fire, backing off when it is close."""

    def act(screen: Screen, memory: dict[str, Any]) -> Action | None:
        me = screen.me
        foe = screen.nearest(screen.find(enemy))
        if foe is None:
            return None
        ways: list[str] = []
        if me is None and screen.keys:
            memory["probe"] = memory.get("probe", 0) + 1
            ways = [("right", "down", "left", "up")[(memory["probe"] // 3) % 4]]
        elif me:  # anything sizeable and close can be flown into, not only enemies
            solid = [t for t in screen.find(smallest=0.25 * me.area) if distance(me.at, t.at) < keep]
            near = screen.nearest(solid)
            if near is not None:
                ways = ["left" if near.x > me.x else "right", "up" if near.y > me.y else "down"]
        _, point = screen.click((foe.x + 0.1 * foe.vx, foe.y + 0.1 * foe.vy))
        keys = [screen.key(way) for way in ways]
        step = {"keys": keys, "buttons": ["left"], "duration_ms": 150, **point}
        return "sequence", {"steps": [step, {"keys": keys, "duration_ms": 0}]}

    return act


def platformer(jump: str = "Space", way: str = "right", hazard: str | None = None) -> Program:
    """Run one way; jump before hazards and when no longer getting anywhere."""

    def act(screen: Screen, memory: dict[str, Any]) -> Action | None:
        me = screen.me
        if me is None:
            return screen.hold(way)
        ahead = 1 if way == "right" else -1
        near = [t for t in screen.find(hazard) if hazard and 0 < (t.x - me.x) * ahead < 0.15]
        stuck = abs(me.vx) < 0.01 and memory.get("ran", False)
        memory["ran"] = True
        keys = [screen.key(way)]
        if near or stuck:
            keys.append(jump)
        return "sequence", {"steps": [{"keys": keys, "duration_ms": 200}]}

    return act


def _nudge(screen: Screen, memory: dict[str, Any], gap: float) -> Action:
    """Press toward a place, allowing for a move that shows up one look late.

    Near the target, a second press before the first has shown would overshoot.
    """
    me = screen.me
    assert me is not None
    last = memory.pop("pressed", None)
    before = memory.get("at", me.x)
    memory["at"] = me.x
    moved = abs(me.x - before)
    if 0.01 < moved < 0.2:  # how far one press carries, learned by looking
        memory["stride"] = 0.7 * memory.get("stride", moved) + 0.3 * moved
    stride = memory.get("stride", 0.05)
    if abs(gap) < max(0.012, stride / 2) or (last and abs(gap) < 1.5 * stride):
        return screen.hold(ms=100)
    memory["pressed"] = True
    return screen.hold("right" if gap > 0 else "left", ms=100)


def follow_line(collect: str | None = None, avoid: str | None = None) -> Program:
    """Stay on the long upright line; leave it only to dodge, preferably toward a pickup."""

    def act(screen: Screen, memory: dict[str, Any]) -> Action | None:
        me = screen.me
        # found by shape, because a track may change colour when it is left
        line = max((t for t in screen.things if t.h > 0.3 and t.w < 0.05), key=lambda t: t.h, default=None)
        if line is not None:
            memory["line"] = line.x
        if me is None or "line" not in memory:
            return None
        apart = [t for t in screen.things if distance(t.at, me.at) > 0.06]  # not my own parts
        coming = [t for t in apart if t.colour == avoid and me.y - 0.3 < t.y < me.y + 0.05]
        pickups = [t for t in apart if t.colour == collect and t.y < me.y + 0.05 and t.h < 0.3]

        def safe(x: float) -> bool:
            return all(abs(x - t.x) > (t.w + me.w) / 2 + 0.01 for t in coming)

        target = memory["line"]
        if not safe(target):
            sides = [t.x + side * ((t.w + me.w) / 2 + 0.03) for t in coming for side in (-1, 1)]
            spots = [x for x in (*(t.x for t in pickups), *sides) if safe(x)]
            healing = {t.x for t in pickups}
            target = min(spots, key=lambda x: (x not in healing, abs(x - me.x)), default=target)
        return _nudge(screen, memory, target - me.x)

    return act


TEMPLATES = {
    "follow_line": follow_line,
    "collect": collect,
    "clicker": clicker,
    "lanes": lanes,
    "grid": grid,
    "shooter": shooter,
    "platformer": platformer,
}
