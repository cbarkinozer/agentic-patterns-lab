"""Small abilities that stack: `combine(chase("yellow"), dodge("red"), shoot("red"))`.

A part looks at the screen and wishes for something: a push in a direction, keys,
a point for the mouse, the mouse button. `combine` adds the wishes into one
input, so moving, aiming and firing happen together. No part knows any game.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
import inspect
from typing import Any

from skills import Action, Point, Screen, Thing, distance
from templates import Program


@dataclass
class Wish:
    push: Point = (0.0, 0.0)  # which way to move; longer means more urgent
    keys: tuple[str, ...] = ()
    aim: Point | None = None
    fire: bool = False  # hold the left button at `aim`
    click: bool = False  # press and release it there
    extra: dict[str, Any] = field(default_factory=dict[str, Any])


Part = Callable[[Screen, dict[str, Any]], Wish | None]
WAYS = ("right", "down", "left", "up")


def _towards(a: Point, b: Point, weight: float) -> Point:
    span = max(distance(a, b), 1e-3)
    return weight * (b[0] - a[0]) / span, weight * (b[1] - a[1]) / span


def _soon(thing: Thing, ahead: float) -> Point:
    return thing.x + thing.vx * ahead, thing.y + thing.vy * ahead


def chase(colour: str, weight: float = 1.0) -> Part:
    """Move to the nearest thing of a colour."""

    def part(screen: Screen, memory: dict[str, Any]) -> Wish | None:
        target = screen.nearest(screen.find(colour))
        if screen.me is None or target is None:
            return None
        return Wish(push=_towards(screen.me.at, target.at, weight))

    return part


def flee(colour: str, danger: float = 0.16, weight: float = 2.5) -> Part:
    """Back away from things of a colour that are close."""

    def part(screen: Screen, memory: dict[str, Any]) -> Wish | None:
        me = screen.me
        if me is None:
            return None
        x = y = 0.0
        for thing in screen.find(colour):
            near = danger + thing.w / 2 - distance(me.at, thing.at)
            if near > 0:
                px, py = _towards(thing.at, me.at, weight * near / danger)
                x, y = x + px, y + py
        return Wish(push=(x, y)) if x or y else None

    return part


def dodge(colour: str, horizon: float = 1.0, room: float = 0.06, weight: float = 3.0) -> Part:
    """Step aside from moving things that are going to hit, whatever their direction."""

    def part(screen: Screen, memory: dict[str, Any]) -> Wish | None:
        me = screen.me
        if me is None:
            return None
        x = y = 0.0
        for thing in screen.find(colour):
            speed = thing.vx**2 + thing.vy**2
            if speed < 0.001:
                continue
            when = ((me.x - thing.x) * thing.vx + (me.y - thing.y) * thing.vy) / speed
            if not 0 < when < horizon:
                continue
            closest = _soon(thing, when)
            gap = distance(me.at, closest)
            if gap >= room + (thing.w + me.w) / 2:
                continue
            if gap < 1e-3:  # dead on: step across its path
                closest = (me.x + 0.01 * thing.vy, me.y - 0.01 * thing.vx)
            px, py = _towards(closest, me.at, weight * (1 - when / horizon / 2))
            x, y = x + px, y + py
        return Wish(push=(x, y)) if x or y else None

    return part


def keep_away(colour: str, gap: float = 0.3, weight: float = 1.0) -> Part:
    """Hold a distance to the nearest one: close in when far, back off when near."""

    def part(screen: Screen, memory: dict[str, Any]) -> Wish | None:
        foe = screen.nearest(screen.find(colour))
        if screen.me is None or foe is None:
            return None
        off = distance(screen.me.at, foe.at) - gap
        if abs(off) < 0.05:
            return None
        return Wish(push=_towards(screen.me.at, foe.at, weight if off > 0 else -weight))

    return part


def line_up(colour: str, axis: str = "x", weight: float = 1.0) -> Part:
    """Match one coordinate with the nearest thing: catch, block or take aim."""

    def part(screen: Screen, memory: dict[str, Any]) -> Wish | None:
        target = screen.nearest(screen.find(colour))
        if screen.me is None or target is None:
            return None
        where = _soon(target, 0.3)
        off = where[0] - screen.me.x if axis == "x" else where[1] - screen.me.y
        if abs(off) < 0.02:
            return None
        way = weight if off > 0 else -weight
        return Wish(push=(way, 0.0) if axis == "x" else (0.0, way))

    return part


def go(way: str, weight: float = 0.5) -> Part:
    """Keep heading one way."""
    push = {"right": (1.0, 0.0), "left": (-1.0, 0.0), "down": (0.0, 1.0), "up": (0.0, -1.0)}[way]

    def part(screen: Screen, memory: dict[str, Any]) -> Wish | None:
        return Wish(push=(push[0] * weight, push[1] * weight))

    return part


def wander(every: int = 8, weight: float = 0.4) -> Part:
    """Turn now and then; useful alone only to look around."""

    def part(screen: Screen, memory: dict[str, Any]) -> Wish | None:
        memory["wander"] = memory.get("wander", 0) + 1
        way = WAYS[(memory["wander"] // every) % 4]
        return go(way, weight)(screen, memory)

    return part


def shoot(colour: str, lead: float = 0.1, hold: bool = True) -> Part:
    """Aim where the nearest one is about to be, and fire."""

    def part(screen: Screen, memory: dict[str, Any]) -> Wish | None:
        foe = screen.nearest(screen.find(colour))
        if foe is None:
            return None
        return Wish(aim=_soon(foe, lead), fire=hold, click=not hold)

    return part


def point_at(colour: str, lead: float = 0.1) -> Part:
    """Move the mouse with something, for games steered by the pointer."""

    def part(screen: Screen, memory: dict[str, Any]) -> Wish | None:
        target = screen.nearest(screen.find(colour))
        return None if target is None else Wish(aim=_soon(target, lead))

    return part


def click_on(colour: str, smallest: float = 0.0005, largest: float = 0.08) -> Part:
    """Click things of a colour, one after another."""

    def part(screen: Screen, memory: dict[str, Any]) -> Wish | None:
        fits = screen.find(colour, smallest, largest)
        if not fits:
            return None
        memory["turn"] = memory.get("turn", 0) + 1
        return Wish(aim=_soon(fits[memory["turn"] % len(fits)], 0.1), click=True)

    return part


def use(colour: str, reach: float = 0.08, key: str = "Space") -> Part:
    """Press a key when next to something: swing, dig, pick up, talk."""

    def part(screen: Screen, memory: dict[str, Any]) -> Wish | None:
        near = screen.nearest(screen.find(colour))
        if screen.me is None or near is None:
            return None
        if distance(screen.me.at, near.at) > reach + near.w / 2:
            return None
        return Wish(keys=(key,))

    return part


def tap(key: str = "Space", every: int = 3) -> Part:
    """Press a key again and again."""

    def part(screen: Screen, memory: dict[str, Any]) -> Wish | None:
        memory["tap"] = memory.get("tap", 0) + 1
        return Wish(keys=(key,)) if memory["tap"] % every == 0 else None

    return part


def jump(hazard: str | None = None, way: str = "right", key: str = "Space") -> Part:
    """Jump when a hazard is just ahead or progress has stopped."""

    def part(screen: Screen, memory: dict[str, Any]) -> Wish | None:
        me = screen.me
        if me is None:
            return None
        ahead = 1 if way == "right" else -1
        near = [t for t in screen.find(hazard) if hazard and 0 < (t.x - me.x) * ahead < 0.15]
        stuck = abs(me.vx) < 0.01 and memory.get("ran", False)
        memory["ran"] = True
        return Wish(keys=(key,)) if near or stuck else None

    return part


def combine(*parts: Part) -> Program:
    """One input from every part's wish: pushes add up; the first aim wins."""

    def act(screen: Screen, memory: dict[str, Any]) -> Action | None:
        wishes: list[Wish] = []
        for index, part in enumerate(parts):
            wish = part(screen, memory.setdefault(f"part{index}", {}))
            if isinstance(wish, tuple):  # a whole skill such as grid: its input stands
                return wish
            if wish:
                wishes.append(wish)
        x = sum(w.push[0] for w in wishes)
        y = sum(w.push[1] for w in wishes)
        ways: list[str] = []
        if screen.me is None and screen.keys:  # unknown to ourselves: look around
            memory["probe"] = memory.get("probe", 0) + 1
            ways = [WAYS[(memory["probe"] // 3) % 4]]
        else:
            strongest = max(abs(x), abs(y))
            if strongest > 0.2:
                if abs(x) > 0.4 * strongest:
                    ways.append("right" if x > 0 else "left")
                if abs(y) > 0.4 * strongest:
                    ways.append("down" if y > 0 else "up")
        keys = [screen.key(w) for w in ways] + [k for w in wishes for k in w.keys]
        aimed = next((w for w in wishes if w.aim is not None), None)
        if aimed is None:
            if not keys and not wishes:
                return None
            return screen._do("sequence", {"steps": [{"keys": keys, "duration_ms": 200}]})
        assert aimed.aim is not None
        _, point = screen.click(aimed.aim)
        step: dict[str, Any] = {"keys": keys, "duration_ms": 150, **point}
        if aimed.fire or aimed.click:
            step["buttons"] = ["left"]
        steps = [step]
        if aimed.click:
            steps.append({"keys": keys, "duration_ms": 50, **point})
        return screen._do("sequence", {"steps": steps})

    return act


def _forgiving(build: Callable[..., Part]) -> Callable[..., Part]:
    """Drop arguments a part does not take: written code often passes `weight`."""
    takes = inspect.signature(build).parameters

    def made(*args: Any, **kwargs: Any) -> Part:
        return build(*args, **{k: v for k, v in kwargs.items() if k in takes})

    return made


_BUILDERS = {
    "chase": chase,
    "flee": flee,
    "dodge": dodge,
    "keep_away": keep_away,
    "line_up": line_up,
    "go": go,
    "wander": wander,
    "shoot": shoot,
    "point_at": point_at,
    "click_on": click_on,
    "use": use,
    "tap": tap,
    "jump": jump,
}
PARTS: dict[str, Any] = {name: _forgiving(build) for name, build in _BUILDERS.items()}
PARTS["combine"] = combine
