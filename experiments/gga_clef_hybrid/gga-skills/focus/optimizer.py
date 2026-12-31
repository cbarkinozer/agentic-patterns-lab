"""A model writes the skill that plays, and keeps improving it while the game runs.

The skill (a program over `skills.Screen`) is the player; the model only writes
it. Writing happens on another thread, so the game and the current skill go on.
The model has no score: it gets two screenshots a moment apart, what the player
sees, the current code and a report of what that code did.
"""

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
import io
import threading
from typing import Any

from PIL import Image

from code_player import CodePlayer
import sandbox
from skills import Screen
from templates import Program
from write_programs import describe

# (request text, screenshots oldest first) -> reply holding a python block
Writer = Callable[[str, list[Image.Image]], str]
APART = 10  # decisions between the two screenshots, about two seconds
REPLAY = 20  # recent screens a new skill is tried on before it goes live
TOOLS = ("skip", "press_key", "click", "sequence")


@dataclass
class Version:
    code: str
    at: int  # decision at which it started playing
    problem: str = ""  # why it could not be loaded


@dataclass
class OptimizingPlayer(CodePlayer):
    writer: Writer = field(kw_only=True)
    opener: Writer | None = None  # a quicker first skill: usually a template pick
    brief: str = ""
    every: int = 100  # decisions a skill plays before it is revised
    versions: list[Version] = field(default_factory=list[Version])
    _frames: deque[Image.Image] = field(default_factory=lambda: deque[Image.Image](maxlen=APART))
    _thread: threading.Thread | None = None
    _reply: str | None = None
    _since: int = 0
    _decisions: int = 0
    _mine: int = 0  # decisions the current skill made
    _menus: int = 0
    _was_used: int = 0
    _screens: deque[Screen] = field(default_factory=lambda: deque[Screen](maxlen=REPLAY))

    def step(self, image: bytes, info: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        self.brief = f"Game: {info.get('description', '')}\nControls: {info.get('controls', '')}"
        self._decisions += 1
        self._adopt()
        action = super().step(image, info)
        self._mine += self.used - self._was_used
        self._was_used = self.used
        self._since += 1
        return action

    def _probe_menu(self, *args: Any) -> tuple[str, dict[str, Any]]:
        self._menus += 1
        return super()._probe_menu(*args)

    def _play(self, image: bytes, *args: Any) -> tuple[str, dict[str, Any]]:
        action = super()._play(image, *args)
        if self.screen is not None:
            self._screens.append(self.screen)
        self._write(image)
        return action

    def _write(self, image: bytes) -> None:
        """Start a revision when the current skill is old, broken or missing."""
        picture = small(image)
        self._frames.append(picture)
        due = not self.versions or self._since >= self.every or len(self.errors) >= 3
        if self._thread is not None or not due or self.screen is None:
            return
        text = f"{self.brief}\n{self._report()}"
        pictures = [self._frames[0], picture]
        self._thread = threading.Thread(target=self._ask, args=(text, pictures), daemon=True)
        self._thread.start()

    def _ask(self, text: str, pictures: list[Image.Image]) -> None:
        try:
            first = self.opener if not self.versions else None
            self._reply = (first or self.writer)(text, pictures)
        except (OSError, ValueError, KeyError) as error:
            self._reply = f"writer failed: {error}"

    def _report(self) -> str:
        assert self.screen is not None
        me = self.screen.me
        lines = [
            "The two screenshots are about two seconds apart; the second is now.",
            f"You are: {me.colour} at ({me.x:.2f},{me.y:.2f})" if me else "You are: not found yet",
            f"Objects now:\n{describe(self.screen.things)}",
        ]
        if not self.versions:
            return "\n".join([*lines, "No skill yet. Write the first one."])
        last = self.versions[-1]
        lines.append(f"Current skill:\n```python\n{last.code}\n```")
        if last.problem:
            lines.append(f"It could not be loaded: {last.problem}")
        lines.append(
            f"Over {self._since} decisions it acted {self._mine} times; the generic "
            f"menu-passer ran {self._menus} times (often means the game ended or stood still)."
        )
        if self.errors:
            lines.append(f"Errors: {'; '.join(sorted(set(self.errors))[:3])}")
        lines.append("Improve the skill. Answer with the whole new code.")
        return "\n".join(lines)

    def _adopt(self) -> None:
        """Swap in a finished revision; a broken one leaves the old skill playing."""
        if self._thread is None or self._thread.is_alive():
            return
        self._thread = None
        reply, self._reply = self._reply or "", None
        version = Version(sandbox.code_block(reply), self._decisions)
        try:
            program = sandbox.load(reply)
            rehearse(program, list(self._screens))
            self.program, self.memory = program, {}
        except Exception as error:  # anything a written program can raise
            version.problem = f"{type(error).__name__}: {error}"
        self.versions.append(version)
        self.errors = []
        self._since = self._mine = self._menus = 0


def rehearse(program: Program, screens: list[Screen]) -> None:
    """The free test: the skill must run on recent screens and do something."""
    memory: dict[str, Any] = {}
    actions = [screen.run(program, memory) for screen in screens]
    wrong = [a for a in actions if a is not None and (len(a) != 2 or a[0] not in TOOLS)]
    if wrong:
        raise ValueError(f"act returned {wrong[0]!r}, not an action from a screen method")
    if screens and all(a is None for a in actions):
        raise ValueError(f"act returned None on all of the last {len(screens)} screens")


def small(image: bytes) -> Image.Image:
    picture = Image.open(io.BytesIO(image)).convert("RGB")
    picture.thumbnail((768, 768))
    return picture
