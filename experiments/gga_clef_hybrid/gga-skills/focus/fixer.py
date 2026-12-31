"""The model repairs the player's code when the code can see that it is failing.

The score moves too slowly to judge a change, so the triggers are things visible
within seconds: the skill crashes, has no move, only waits, never finds "me", or
pushes keys while "me" stays put. The writer is told which one, and what is on
the screen. It writes on another thread: the old skill plays on meanwhile.
"""

from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Any

from explorer import Action, Frame, Profile
from optimizer import OptimizingPlayer, Version, waits

WINDOW = 25  # decisions looked at, about five seconds


@dataclass
class Seen:
    action: Action | None  # the skill's own answer
    me: tuple[float, float] | None


def failure(seen: list[Seen], errors: int, moves: bool) -> str:
    """What is visibly wrong over these decisions, or nothing."""
    if errors >= 3:
        return "it raises errors"
    total = len(seen)
    silent = sum(s.action is None for s in seen)
    if silent > 0.8 * total:
        return "it has no move: what it looks for is never on the screen"
    if silent + sum(s.action is not None and waits(s.action) for s in seen) > 0.8 * total:
        return "it only waits: it sees its target but finds no way to act"
    if not moves:
        return ""
    places = [s.me for s in seen if s.me is not None]
    if len(places) < 0.2 * total:
        return "it has not found which object you control: move in each direction first"
    spread = max(max(axis) - min(axis) for axis in zip(*places, strict=True))
    if spread < 0.01:
        return "you have not moved: blocked by a wall, or heading for yourself"
    return ""


@dataclass
class FixingPlayer(OptimizingPlayer):
    code: str = ""  # of the program it starts with
    grace: int = 0  # decisions before that program arrives
    complaints: list[str] = field(default_factory=list[str])
    _window: deque[Seen] = field(default_factory=lambda: deque[Seen](maxlen=WINDOW))
    _moves: bool = False

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.code:
            self.versions.append(Version(self.code, 0))

    def _play(
        self,
        image: bytes,
        info: dict[str, Any],
        brief: Profile,
        before: Frame,
        frame: Frame,
        changed: float,
    ) -> Action:
        used = self.used
        action = super()._play(image, info, brief, before, frame, changed)
        self._moves = bool(brief.moves)
        me = self.screen.me if self.screen else None
        if self._decisions > self.grace:
            self._window.append(Seen(action if self.used > used else None, me.at if me else None))
        return action

    def _due(self) -> bool:
        if not self.versions:
            return True
        if len(self._window) < WINDOW:
            return False
        why = failure(list(self._window), len(self.errors), self._moves)
        if why:
            self.complaints.append(why)
            self._window.clear()
        return bool(why)

    def _report(self) -> str:
        report = super()._report()
        if not self.complaints or self.screen is None:
            return report
        counts = Counter(t.colour for t in self.screen.things if t is not self.screen.me)
        others = ", ".join(f"{colour} x{n}" for colour, n in counts.most_common(8))
        own = self.screen.me.colour if self.screen.me else "unknown"
        return (
            f"{report}\nThe skill is failing: {self.complaints[-1]}.\n"
            f"Colours of the other objects: {others}. Your colour is {own}: never target it.\n"
            "Change what the skill does; the same code will fail the same way."
        )

    def _adopt(self) -> None:
        count = len(self.versions)
        super()._adopt()
        if len(self.versions) > count:
            self._window.clear()
