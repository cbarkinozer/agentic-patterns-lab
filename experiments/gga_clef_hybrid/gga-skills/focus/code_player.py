"""Runs a short player program on top of the explorer, in real time.

The program may be swapped while the game runs (a model writing a better one).
While there is none, when it returns None or when it raises, the explorer acts.
"""

from dataclasses import dataclass, field
import io
import time
from typing import Any

from PIL import Image

from explorer import Action, Explorer, Frame, Profile
from skills import Screen, Tracker
from templates import Program


@dataclass
class CodePlayer(Explorer):
    program: Program | None = None
    memory: dict[str, Any] = field(default_factory=dict[str, Any])
    errors: list[str] = field(default_factory=list[str])
    screen: Screen | None = None  # the latest, for whoever writes the program
    used: int = 0  # decisions the program made
    _tracker: Tracker | None = None
    _seen: float = 0.0

    def _play(
        self,
        image: bytes,
        info: dict[str, Any],
        brief: Profile,
        before: Frame,
        frame: Frame,
        changed: float,
    ) -> Action:
        if self._tracker is None:
            size = (int(info["width"]), int(info["height"]))
            self._tracker = Tracker(brief.moves, size, brief.turn_based)
        now = time.monotonic()
        seconds = min(1.0, max(0.05, now - self._seen))
        self._seen = now
        self.screen = self._tracker.see(Image.open(io.BytesIO(image)), seconds)
        action = None
        if self.program is not None:
            try:
                action = self.screen.run(self.program, self.memory)
            except Exception as error:  # a written program may be wrong: play on
                self.errors.append(f"{type(error).__name__}: {error}")
        if action is None:
            action = super()._play(image, info, brief, before, frame, changed)
        else:
            self.used += 1
        self._tracker.sent(action)
        return action
