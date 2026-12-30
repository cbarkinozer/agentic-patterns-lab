"""A teacher names three things, a fast model finds them, plain code moves.

  you    what the player controls
  goal   what to reach or click
  avoid  what to keep away from, or to shoot

The fast model is never asked which way to go: in the spatial probe it found
objects far better than it chose directions. Nothing here reads a game's id,
title or genre; the names come from whoever plays the teacher.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
import io
from typing import Any

from PIL import Image

from decision_player import Record, questions, state_text
from explorer import Action, Explorer, Frame, Profile
from snap import snap

ROLES = ("you", "goal", "avoid")
NEAR = 0.2  # a threat this close (fraction of the screen) is fled first
DEAD = 0.05  # no movement along an axis this well lined up
SIDE = 512  # longest screenshot side: faster than 768 and located as well
SAME = 0.08  # a goal this close to "you" is the same object named twice
SNAP = 0.12  # how far a guess may move onto a distinct object (chosen on dev frames)

Point = tuple[float, float]
Ask = Callable[[str, dict[str, dict[str, Any]], Image.Image], dict[str, dict[str, Any]]]
Name = Callable[[str, Image.Image], str]  # the teacher: free text with "role: thing"
Find = Callable[[Image.Image, str], Point]


def parse_roles(reply: str) -> dict[str, str]:
    """'you: the ship' lines; a role the teacher leaves out or calls none is dropped."""
    roles: dict[str, str] = {}
    for line in reply.splitlines():
        key, _, thing = line.partition(":")
        key = key.strip().strip("-*# ").lower()
        thing = thing.strip().strip("*.\"' ")
        if key in ROLES and thing and thing.lower() != "none":
            roles[key] = thing
    return roles


def heading(you: Point, goal: Point | None, avoid: Point | None) -> Point | None:
    """The direction to move: away from a near threat, else towards the goal."""
    if avoid is not None and (avoid[0] - you[0]) ** 2 + (avoid[1] - you[1]) ** 2 < NEAR**2:
        return you[0] - avoid[0], you[1] - avoid[1]
    if goal is not None:
        return goal[0] - you[0], goal[1] - you[1]
    return None


def direction_keys(way: Point, brief: Profile, one_axis: bool) -> list[str]:
    """Keys for a heading; with one_axis, only the longer axis."""
    arrows = "ArrowUp" in brief.moves
    horizontal = ("ArrowLeft", "ArrowRight") if arrows else ("a", "d")
    vertical = ("ArrowUp", "ArrowDown") if arrows else ("w", "s")
    axes = [(way[0], horizontal), (way[1], vertical)]
    if one_axis:
        axes = [max(axes, key=lambda axis: abs(axis[0]))]
    return [pair[delta > 0] for delta, pair in axes if abs(delta) > DEAD]


@dataclass
class SteeringPlayer(Explorer):
    ask: Ask = field(kw_only=True)
    name: Name = field(kw_only=True)
    find: Find = field(kw_only=True)
    every: int = 100  # decisions between asking the teacher again
    roles: dict[str, str] = field(default_factory=dict[str, str])
    replies: list[str] = field(default_factory=list[str])
    log: list[dict[str, str]] = field(default_factory=list[dict[str, str]])
    record: Record | None = None
    _since: int = 0
    _stepped: str = ""  # the last turn-based key, to notice walls
    _blocked: set[str] = field(default_factory=set[str])

    def _play(
        self,
        image: bytes,
        info: dict[str, Any],
        brief: Profile,
        before: Frame,
        frame: Frame,
        changed: float,
    ) -> Action:
        size = (int(info["width"]), int(info["height"]))
        picture = Image.open(io.BytesIO(image)).convert("RGB")
        picture.thumbnail((SIDE, SIDE))
        state = state_text(info)
        screen = {"screen": questions(brief)["screen"]}
        kind = str(self.ask(state, screen, picture)["screen"]["choice"])
        if kind == "menu":
            self.log.append({"screen": kind})
            return self._probe_menu(brief, frame, size)
        if not self.replies or self._since >= self.every:
            self.replies.append(self.name(state, picture))
            self.roles = parse_roles(self.replies[-1]) or self.roles
            self._since = 0
        self._since += 1
        found = {
            role: snap(picture, self.find(picture, thing), SNAP)
            for role, thing in self.roles.items()
        }
        if _together(found.get("you"), found.get("goal")):
            del found["goal"]
        self._notice_walls(changed)
        action = self._move(brief, found, size)
        if action is None:  # nothing to go on: behave like the plain explorer
            action = super()._play(image, info, brief, before, frame, changed)
        self.log.append({"screen": kind} | {r: _cell(p) for r, p in found.items()})
        if self.record is not None:
            entry = {"step": self._count, "size": size, "state": state, "hint": str(self.roles)}
            self.record(entry | {"answers": found, "action": action}, picture)
        return action

    def _move(
        self, brief: Profile, found: dict[str, Point], size: tuple[int, int]
    ) -> Action | None:
        you, goal, avoid = (found.get(role) for role in ROLES)
        way = None if you is None else heading(you, goal, avoid)
        if brief.turn_based and brief.moves:
            # try the longer axis, then the other; every third step explores
            wanted = [] if way is None else direction_keys(way, brief, one_axis=False)
            keys = [] if way is None else direction_keys(way, brief, one_axis=True)
            open_keys = [k for k in [*keys, *wanted] if k not in self._blocked]
            if not open_keys or self._count % 3 == 0:
                return None
            self._stepped = open_keys[0]
            return "press_key", {"key": open_keys[0]}
        keys = [] if way is None else direction_keys(way, brief, one_axis=False)
        aim = (avoid or goal) if brief.aim else goal
        if brief.mouse and aim is not None:
            point = self._jittered(aim, size)
            if brief.aim:
                step = {"keys": keys, "buttons": ["left"], "duration_ms": 150, **point}
                return "sequence", {"steps": [step, {"keys": keys, "duration_ms": 0}]}
            if not keys:
                return "click", point
        if not keys:
            return None
        return "sequence", {"steps": [{"keys": keys, "duration_ms": 200}]}

    def _notice_walls(self, changed: float) -> None:
        """A step that left the screen as it was hit something; a move clears it."""
        if changed >= 0.15:
            self._blocked.clear()
        elif self._stepped:
            self._blocked.add(self._stepped)
        self._stepped = ""

    def _jittered(self, point: Point, size: tuple[int, int]) -> dict[str, int]:
        """A little scatter, so that a miss is not repeated exactly."""
        x, y = (value + self._rng.uniform(-0.01, 0.01) for value in point)
        return {
            "x": min(size[0] - 1, max(0, int(x * size[0]))),
            "y": min(size[1] - 1, max(0, int(y * size[1]))),
        }


def _together(you: Point | None, goal: Point | None) -> bool:
    if you is None or goal is None:
        return False
    return (you[0] - goal[0]) ** 2 + (you[1] - goal[1]) ** 2 < SAME**2


def _cell(point: Point) -> str:
    """A ninth of the screen, so the answer counts stay readable."""
    x, y = (min(2, max(0, int(value * 3))) for value in point)
    return f"{('top', 'middle', 'bottom')[y]} {('left', 'centre', 'right')[x]}"
