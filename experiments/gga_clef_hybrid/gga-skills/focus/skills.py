"""Game-agnostic building blocks for short player programs.

A program is `act(screen, memory) -> action or None`. `Screen` splits a frame
into objects with a colour, a size and a velocity, and finds "me" as whatever
moves with the keys held. Positions are fractions of the screen (0..1, y down).
Nothing here reads a game's id, title or genre.
"""

from collections import Counter, deque
from collections.abc import Callable, Iterable
import colorsys
import itertools
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image

WIDE = 320  # analysis width
BACKGROUND_SHARE = 0.12  # a colour covering this much of the screen is backdrop
CONTRAST = 48  # summed RGB difference from every backdrop colour
CROWD = 5  # this many look-alikes: text or scenery
FLOOD = 400  # more pieces than this: a tiled texture, look again more sharply
PART = 0.15  # widest a part of a moving body can be
LOOKS = 8  # looks of "me" remembered
PROOFS = 5  # frames with a proven "me" before the game counts as having one
MOVE = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}

Action = tuple[str, dict[str, Any]]
Point = tuple[float, float]


@dataclass
class Thing:
    x: float
    y: float
    w: float
    h: float
    colour: str
    area: float  # share of the screen
    vx: float = 0.0  # screen fractions per second
    vy: float = 0.0
    track: int = 0  # the same thing from frame to frame

    @property
    def at(self) -> Point:
        return self.x, self.y

    def __getitem__(self, index: int) -> float:
        """A thing works wherever a position is wanted; written programs mix the two."""
        return self.at[index]


def colour_name(rgb: Iterable[float]) -> str:
    red, green, blue = (v / 255 for v in rgb)
    hue, light, saturation = colorsys.rgb_to_hls(red, green, blue)
    hue *= 360
    if light > 0.85:
        return "white"
    if light < 0.12:
        return "black"
    if saturation < 0.2:
        return "grey"
    if 15 <= hue < 45 and light < 0.4:
        return "brown"
    limits = ((15, "red"), (45, "orange"), (70, "yellow"), (165, "green"), (200, "cyan"))
    limits += ((255, "blue"), (295, "purple"), (345, "pink"))
    return next((name for limit, name in limits if hue < limit), "red")


def objects(picture: Image.Image) -> list[Thing]:
    """Connected areas that stand out from the backdrop colours, largest first."""
    size = (WIDE, max(1, picture.height * WIDE // picture.width))
    small = picture.convert("RGB").resize(size)
    found = _areas(np.asarray(small, dtype=np.int16))
    # averaging shreds tiled textures and fades thin sprites into them
    return _areas(_sharpened(picture)) if len(found) > FLOOD else found


def _sharpened(picture: Image.Image) -> np.ndarray:
    """Shrink by keeping each block's pixel furthest from the commonest colour."""
    full = np.asarray(picture.convert("RGB"), dtype=np.int16)
    block = max(1, round(picture.width / WIDE))
    height, width = full.shape[0] // block, full.shape[1] // block
    blocks = full[: height * block, : width * block].reshape(height, block, width, block, 3)
    blocks = blocks.transpose(0, 2, 1, 3, 4).reshape(height * width, block * block, 3)
    centres = blocks[:, (block * block) // 2]
    colours, counts = np.unique(centres // 24, axis=0, return_counts=True)
    backdrop = centres[(centres // 24 == colours[np.argmax(counts)]).all(axis=1)].mean(axis=0)
    furthest = np.abs(blocks - backdrop).sum(axis=2).argmax(axis=1)
    return blocks[np.arange(len(blocks)), furthest].reshape(height, width, 3)


def _areas(pixels: np.ndarray) -> list[Thing]:
    height, width = pixels.shape[:2]
    keys = (pixels // 24).reshape(-1, 3)
    colours, inverse, counts = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
    common = np.flatnonzero(counts > BACKGROUND_SHARE * width * height)
    if not len(common):
        common = np.array([int(np.argmax(counts))])
    flat = pixels.reshape(-1, 3)
    front = np.ones(len(flat), dtype=bool)
    for index in common:
        mean = flat[inverse.reshape(-1) == index].mean(axis=0)
        front &= np.abs(flat - mean).sum(axis=1) > CONTRAST
    # pixels join only when alike, so touching objects of two colours stay apart
    shade = (pixels // 64).reshape(-1, 3) @ np.array([16, 4, 1])
    todo = set(np.flatnonzero(front).tolist())
    found: list[Thing] = []
    while todo:
        first = todo.pop()
        stack, members = [first], [first]
        while stack:
            here = stack.pop()
            column = here % width
            near = [here - width, here + width]
            near += [here - 1] if column else []
            near += [here + 1] if column < width - 1 else []
            for other in near:
                if other in todo and shade[other] == shade[first]:
                    todo.remove(other)
                    stack.append(other)
                    members.append(other)
        if len(members) < 6 or len(members) > 0.2 * width * height:
            continue
        index = np.array(members)
        ys, xs = index // width, index % width
        length = max(np.ptp(xs), np.ptp(ys))
        # a line or a track; a one-pixel blend along its side is thinner than that
        long = length >= height // 3 and len(members) > 1.5 * length
        if (np.ptp(xs) < 2 or np.ptp(ys) < 2) and not long:
            continue  # the blended rim of a shape, not a thing
        found.append(
            Thing(
                x=float(xs.mean() + 0.5) / width,
                y=float(ys.mean() + 0.5) / height,
                w=float(xs.max() - xs.min() + 1) / width,
                h=float(ys.max() - ys.min() + 1) / height,
                colour=colour_name(flat[index].mean(axis=0)),
                area=len(members) / (width * height),
            )
        )
    return sorted(found, key=lambda thing: -thing.area)


_TRACKS = itertools.count(1)


def _apart(ways: set[tuple[float, float]]) -> bool:
    """Whether two pushes a right angle or more apart are among them.

    One drift can match neighbouring pushes (left and up-left), never these.
    """
    return any(a[0] * b[0] + a[1] * b[1] <= 0 for a, b in itertools.combinations(ways, 2))


def _sliver(t: Thing) -> bool:
    """A long thin thing is a track or a wall, even when its visible end moves."""
    return max(t.w, t.h) > 5 * min(t.w, t.h) and max(t.w, t.h) > PART


def _alike(a: Thing, b: Thing) -> bool:
    return a.colour == b.colour and 0.6 < a.w / b.w < 1.7 and 0.6 < a.h / b.h < 1.7


def follow(before: list[Thing], after: list[Thing], seconds: float) -> None:
    """Give each thing the velocity from its nearest alike predecessor."""
    free = list(before)
    for thing in after:
        alike = [
            old
            for old in free
            if old.colour == thing.colour and 0.5 < (old.area / thing.area) < 2
        ]
        if not alike:
            thing.track = next(_TRACKS)
            continue
        old = min(alike, key=lambda o: distance(o.at, thing.at))
        if distance(old.at, thing.at) < 0.15:
            free.remove(old)
            thing.track = old.track
            thing.vx = (thing.x - old.x) / seconds
            thing.vy = (thing.y - old.y) / seconds
        else:
            thing.track = next(_TRACKS)


def _touch(a: Thing, b: Thing, gap: float = 0.008) -> bool:
    return abs(a.x - b.x) <= (a.w + b.w) / 2 + gap and abs(a.y - b.y) <= (a.h + b.h) / 2 + gap


def _together(a: Thing, b: Thing) -> bool:
    """Both moving, the same way at the same speed."""
    speed = (a.vx**2 + a.vy**2) ** 0.5
    return speed > 0.03 and ((a.vx - b.vx) ** 2 + (a.vy - b.vy) ** 2) ** 0.5 < 0.3 * speed


def bodies(parts: list[Thing], joined: set[frozenset[int]]) -> list[Thing]:
    """Parts that touch and have moved as one are one thing, moving or not."""
    small_ = sorted((t for t in parts if t.w < PART and t.h < PART), key=lambda t: t.x)
    group = {id(t): [t] for t in small_}
    for index, a in enumerate(small_):
        for b in small_[index + 1 :]:
            if b.x - a.x > PART:
                break
            if not _touch(a, b):
                continue
            pair = frozenset((a.track, b.track))
            if _together(a, b):
                joined.add(pair)
            if pair in joined and group[id(a)] is not group[id(b)]:
                merged = group[id(a)] + group[id(b)]
                for member in merged:
                    group[id(member)] = merged
    whole = {id(members): members for members in group.values() if len(members) > 1}
    inside = {id(t) for members in whole.values() for t in members}
    found = [t for t in parts if id(t) not in inside]
    found += [_one(members) for members in whole.values()]
    return sorted(found, key=lambda thing: -thing.area)


def _one(members: list[Thing]) -> Thing:
    first = min(members, key=lambda t: t.track)  # the oldest: a steady name and colour
    left, right = min(t.x - t.w / 2 for t in members), max(t.x + t.w / 2 for t in members)
    top, bottom = min(t.y - t.h / 2 for t in members), max(t.y + t.h / 2 for t in members)
    area = sum(t.area for t in members)
    return Thing(
        x=(left + right) / 2,
        y=(top + bottom) / 2,
        w=right - left,
        h=bottom - top,
        colour=first.colour,
        area=area,
        vx=sum(t.vx * t.area for t in members) / area,
        vy=sum(t.vy * t.area for t in members) / area,
        track=first.track,
    )


def distance(a: Point, b: Point) -> float:
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


@dataclass
class Screen:
    """What a program sees and how it acts, for one decision."""

    things: list[Thing]
    keys: tuple[str, ...]  # the movement keys this game lists
    size: tuple[int, int]
    me: Thing | None = None
    acted: Action | None = None  # the last action asked for during this decision

    def run(self, program: "Callable[[Screen, dict[str, Any]], Action | None]", memory: dict[str, Any]) -> Action | None:
        """The program's action: returned, or else asked for and not returned."""
        self.acted = None
        returned = program(self, memory)
        return returned if returned is not None else self.acted

    def _do(self, tool: str, params: dict[str, Any]) -> Action:
        self.acted = (tool, params)
        return self.acted

    def find(self, colour: str | None = None, smallest: float = 0, largest: float = 1) -> list[Thing]:
        return [
            t
            for t in self.things
            if t is not self.me
            and (colour is None or t.colour == colour)
            and smallest <= t.area <= largest
        ]

    def nearest(self, things: list[Thing], to: Point | None = None) -> Thing | None:
        origin = to or (self.me.at if self.me else (0.5, 0.5))
        return min(things, key=lambda t: distance(t.at, origin), default=None)

    def key(self, way: str) -> str:
        if "ArrowUp" in self.keys:
            return f"Arrow{way.title()}"
        return {"up": "w", "down": "s", "left": "a", "right": "d"}[way]

    def hold(self, *ways: str, ms: int = 200) -> Action:
        keys = [self.key(way) for way in ways]
        return self._do("sequence", {"steps": [{"keys": keys, "duration_ms": ms}]})

    def step(self, way: str) -> Action:
        return self._do("press_key", {"key": self.key(way)})

    def press(self, key: str) -> Action:
        return self._do("press_key", {"key": key})

    def click(self, at: Point) -> Action:
        width, height = self.size
        x = min(width - 1, max(0, int(at[0] * width)))
        y = min(height - 1, max(0, int(at[1] * height)))
        return self._do("click", {"x": x, "y": y})

    def move(self, dx: float, dy: float, dead: float = 0.02) -> Action:
        """Hold the keys that head by (dx, dy); hold nothing when there."""
        ways = [("right" if dx > 0 else "left")] if abs(dx) > dead else []
        ways += [("down" if dy > 0 else "up")] if abs(dy) > dead else []
        return self.hold(*ways)


@dataclass
class Tracker:
    """Turns frames into Screens and learns which thing is "me"."""

    keys: tuple[str, ...]
    size: tuple[int, int]
    turns: bool = False
    me: Thing | None = None
    hint: str | None = None  # the colour of "me", when someone has read the game
    sure: bool = False  # something followed the keys two different ways
    ever: bool = False  # it has happened often enough: I am a character in this game
    _proofs: int = 0
    _followed: dict[int, set[tuple[float, float]]] = field(
        default_factory=dict[int, set[tuple[float, float]]]
    )
    _agreed: Counter[int] = field(default_factory=Counter[int])
    _looks: list[Thing] = field(default_factory=list[Thing])  # the parts proven to be me
    _at: Point = (0.5, 0.5)  # where I was last known to be
    _things: list[Thing] = field(default_factory=list[Thing])  # the parts, before joining
    _joined: set[frozenset[int]] = field(default_factory=set[frozenset[int]])
    _held: tuple[float, float] = (0.0, 0.0)
    _votes: deque[Thing] = field(default_factory=lambda: deque[Thing](maxlen=8))

    def see(self, picture: Image.Image, seconds: float = 0.2) -> Screen:
        parts = objects(picture)
        follow(self._things, parts, seconds)
        self._things = parts
        things = bodies(parts, self._joined)
        self._find_me(things)
        return Screen(things, self.keys, self.size, self.me)

    def sent(self, action: Action) -> None:
        """Remember which way the last action pushed."""
        names = {"arrowleft": "left", "arrowright": "right", "arrowup": "up", "arrowdown": "down"}
        names |= {"a": "left", "d": "right", "w": "up", "s": "down"}
        tool, params = action
        pressed = [params["key"]] if tool == "press_key" else []
        for step in params.get("steps", []):
            pressed += step.get("keys", [])
        ways = [MOVE[names[k.lower()]] for k in pressed if k.lower() in names]
        self._held = (float(sum(w[0] for w in ways)), float(sum(w[1] for w in ways)))

    def _find_me(self, things: list[Thing]) -> None:
        """"me" is what follows the keys; drifting things follow one way at most."""
        push_x, push_y = self._held
        if push_x or push_y:
            for t in things:
                along = t.vx * push_x + t.vy * push_y
                if along > 0.02 and abs(t.vx * push_y - t.vy * push_x) < 0.5 * along:
                    self._followed.setdefault(t.track, set()).add((push_x, push_y))
                    self._agreed[t.track] += 1
                elif along < -0.02:
                    self._agreed[t.track] -= 1
        proven = [
            t
            for t in things
            if not _sliver(t)
            and _apart(self._followed.get(t.track, set()))
            and self._agreed[t.track] >= 3
            # letters and tiles swap places and seem to move: a crowd is never me
            and sum(_alike(t, other) for other in things) < CROWD
        ]
        self.sure = bool(proven)
        if proven:
            self._proofs += 1
            self.ever = self._proofs >= PROOFS  # once can be chance
            self.me = max(proven, key=lambda t: self._agreed[t.track])
            # keep every look I have had: colours and shapes change with health or direction
            fresh = [t for t in proven if not any(_alike(t, old) for old in self._looks)]
            self._looks, self._at = [*self._looks, *fresh][-LOOKS:], self.me.at
            return
        if self._looks:  # dying or a menu breaks the track: know it again by its looks
            same = [
                t
                for t in things
                if any(_alike(t, old) for old in self._looks)
                and sum(_alike(t, other) for other in things) < CROWD
            ]
            near = min(same, key=lambda t: distance(t.at, self._at), default=None)
            # several things look like me: only the one where I just was can be me
            if near is not None and (len(same) == 1 or distance(near.at, self._at) < 0.15):
                self.me, self._at = near, near.at
            else:
                self.me = None
            return
        named = [t for t in things if t.colour == self.hint]
        if named:  # drifting pickups can seem to obey the keys: trust the reading
            last = self.me if self.me and self.me.colour == self.hint else None
            self.me = (
                min(named, key=lambda t: distance(t.at, last.at))
                if last
                else max(named, key=lambda t: (t.y > 0.08, t.area))  # not the top bar
            )
            return
        if push_x or push_y:
            moved = [
                t
                for t in things
                if (t.vx * push_x + t.vy * push_y) > 0.02
                and abs(t.vx * push_y - t.vy * push_x) < 0.5 * (t.vx * push_x + t.vy * push_y)
            ]
            if moved:
                self._votes.append(min(moved, key=lambda t: t.area if self.me is None else
                                       distance(t.at, self.me.at)))
        if self._votes:
            last = self._votes[-1]
            alike = [v for v in self._votes if v.colour == last.colour]
            if len(alike) >= 2:
                same = [t for t in things if t.colour == last.colour and 0.5 < t.area / last.area < 2]
                anchor = self.me.at if self.me and self.me.colour == last.colour else last.at
                self.me = min(same, key=lambda t: distance(t.at, anchor), default=self.me)
