"""Pull a ready skill as soon as the game is read, then watch it and rewrite it.

The model names the kind of game, so a template starts at once, with no code to
write. There is no fixed schedule: each review the model says whether to change
the skill and how long to watch before the next one. A skill that is plainly
failing (crashes, no move, only waits, "me" stuck) is rewritten at once. Writing
happens on another thread: the current skill plays on meanwhile.
"""

from collections import Counter, deque
from collections.abc import Callable
from dataclasses import dataclass, field
import re
from typing import Any

from PIL import Image

from explorer import Action, Frame, Profile
from optimizer import OptimizingPlayer, Version, small, waits
import pick_program
from templates import Program
from write_programs import describe

SEEN = 150  # decisions remembered for a review, about 30 seconds
FIRST = 50  # decisions before the first review; later the model chooses
RECENT = 15  # decisions that show a plain failure, about 3 seconds
SETTLE = 20  # decisions a new skill gets before it can be called a failure
PUSH = 2  # decisions per direction: left, then right, cancel out
REPROBE = 40  # decisions before looking again, if nothing followed
LOOK = 10  # decisions before the game is read: the menu should be gone by then
PROTECT = 300  # decisions a ready skill plays before it may be rewritten, about a minute
POINTERS = ("clicker",)  # skills that need no character of one's own
# what anyone who has played games knows about each kind
SENSE = {
    "follow_line": "Stay on the line; leave it only to dodge, toward a pickup if one is safe.",
    "shooter": "Never ram: touching an enemy or a rock costs a life. Keep your distance, "
    "back away from anything that comes close, and keep firing at the nearest enemy.",
    "collect": "Give hazards a wide berth; never cross one to reach a goal.",
    "lanes": "Be where nothing is about to arrive; safety first, pickups second.",
    "grid": "Every step costs: take short routes and do not push into walls.",
    "clicker": "Click targets before they leave; never click the harmful ones.",
}
ALWAYS = (
    "If the goal is to stay on a line or track, use line_up(colour of the line); it may "
    "change colour when you leave it, so line_up on both colours."
)
Reader = Callable[[str, list[Image.Image]], dict[str, str]]


@dataclass
class Seen:
    action: Action | None  # the skill's own answer
    me: tuple[float, float] | None


def _kind(action: Action | None) -> str:
    """An input in a word, for counting what a skill did."""
    if action is None:
        return "had no move"
    if waits(action):
        return "waited"
    tool, params = action
    if tool == "press_key":
        return f"pressed {params['key']}"
    steps = params.get("steps", [])
    keys = sorted({key for step in steps for key in step.get("keys", [])})
    return f"held {'+'.join(keys)}" if keys else "clicked"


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
    reader: Reader | None = None  # reads what the game is about, before the first skill
    notes: dict[str, str] = field(default_factory=dict[str, str])
    complaints: list[str] = field(default_factory=list[str])
    _window: deque[Seen] = field(default_factory=lambda: deque[Seen](maxlen=SEEN))
    _moves: bool = False
    patience: int = FIRST  # decisions to watch before the next review
    kept: int = 0  # reviews that left the skill alone
    _urgent: str = ""  # the failure that forced the review in hand
    _frames: deque[Image.Image] = field(default_factory=lambda: deque[Image.Image](maxlen=FIRST))
    _intro: Image.Image | None = None  # the first screen: title, goal, instructions
    _pushes: list[str] = field(default_factory=list[str])  # directions still to push
    _probed: int = -REPROBE  # decision at which the last probe began
    _ready: bool = False  # the reply in hand is a template, not model-written code
    _template_at: int | None = None  # decision at which the ready skill was chosen
    _failed: int = 0  # probes in a row that moved nothing
    rewrite: bool = True  # False: the ready skill plays unchanged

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
        self._moves = bool(brief.moves)
        action = super()._play(image, info, brief, before, frame, changed)
        push = self._find_me(brief)
        if push is not None:
            self.used = used
            return push
        me = self.screen.me if self.screen else None
        if self._decisions > self.grace:
            self._window.append(Seen(action if self.used > used else None, me.at if me else None))
        return action

    def _fits(self) -> bool:
        """If nothing I press ever moves, I am not a character here: explore instead."""
        if self.reader is None or not self._moves or self.notes.get("skill") in POINTERS:
            return True
        return self._tracker is not None and self._tracker.ever

    def step(self, image: bytes, info: dict[str, Any]) -> Action:
        if self._intro is None:
            self._intro = small(image)
        return super().step(image, info)

    def _find_me(self, brief: Profile) -> Action | None:
        """Push each way in turn until something follows: that is what we control."""
        tracker, screen = self._tracker, self.screen
        if tracker is None or screen is None or not brief.moves or self._decisions <= LOOK:
            return None
        if tracker.sure:
            self._failed = 0
            self._pushes.clear()
            return None
        if not self._pushes:
            if self._decisions - self._probed < REPROBE * 2 ** min(self._failed, 4):
                return None
            self._failed += 1
            self._probed = self._decisions
            ways = ("left", "right", "up", "down")
            self._pushes = [way for way in ways for _ in range(PUSH)]
        way = self._pushes.pop(0)
        if not brief.turn_based:
            action = screen.hold(way)
        else:  # one step, then a look
            action = screen.step(way) if len(self._pushes) % 2 else ("skip", {})
        tracker.sent(action)
        return action

    def _due(self) -> bool:
        if not self.versions:
            return self.reader is None or self._decisions > LOOK
        if not self._fits() or (self._template_at is not None and not self.rewrite):
            return False  # nothing to learn from a skill that is not playing
        recent = list(self._window)[-RECENT:]
        why = ""
        if len(self.errors) >= 3 or (self._since >= SETTLE and len(recent) == RECENT):
            why = failure(recent, len(self.errors), self._moves)
        if why.startswith("it only waits") and self.notes.get("skill") == "follow_line":
            why = ""  # sitting on the line is the job
        fair = self._template_at is not None and len(self.versions) == 1
        if fair and self._decisions - self.versions[0].at < PROTECT:
            # a ready skill is not judged by a bad first moment, only by being unable to play
            if not why.startswith(("it raises", "it has no move")):
                return False
        if why and why != self._urgent:  # the same failure again waits its turn
            self._urgent = why
            self.complaints.append(why)
            return True
        if self._since < self.patience:
            return False
        self._urgent = ""
        return True

    def _ask(
        self,
        text: str,
        pictures: list[Image.Image],
        trial: tuple[Version, Any, Image.Image, int] | None,
    ) -> None:
        if self.reader is not None and not self.notes and self.screen is not None:
            seen = f"{self.brief}\nObjects now:\n{describe(self.screen.things)}"
            try:
                seen += "\nThe first screenshot is the opening screen, the last one is play."
                self.notes = self.reader(seen, [self._intro or pictures[-1], pictures[-1]])
            except (OSError, ValueError, KeyError) as error:
                self.errors.append(f"reading failed: {error}")
            me = self.notes.get("me", "unknown")
            if self._tracker is not None and me not in ("unknown", "none"):
                self._tracker.hint = me
            skill = self.notes.get("skill", "")
            if skill == "follow_line" and not self.versions:
                pickups, hurts = (self.notes.get(name, "none") for name in ("collect", "avoid"))
                code = f"act = follow_line(collect={pickups!r}, avoid={hurts!r})"
                self._ready, self._reply = True, f"```python\n{code}\n```"
                self._template_at = self._decisions
                return
            if skill in pick_program.TEMPLATES and not self.versions:
                colours = {"target": self.notes.get("collect", "none")}
                colours |= {name: self.notes.get(name, "none") for name in ("avoid", "wall")}
                code = pick_program.as_code({"template": skill, **colours})
                self._ready, self._reply = True, f"```python\n{code}\n```"
                self._template_at = self._decisions
                return
        if self.notes:
            read = "; ".join(f"{name}: {value}" for name, value in self.notes.items())
            text = f"{text}\nWhat you read about this game: {read}."
        super()._ask(text, pictures, trial)

    def _try(self, program: Program) -> None:
        if not self._ready:  # a template is trusted: it may have nothing to do yet
            super()._try(program)
        self._ready = False

    def _report(self) -> str:
        report = super()._report().replace(
            "The two screenshots are about two seconds apart; the second is now.",
            "The first screenshot is from a while ago, the second is now: compare the score.",
        )
        if not self.versions or not self._window or self.screen is None:
            return report
        seen = list(self._window)
        kinds = Counter(_kind(s.action) for s in seen)
        did = ", ".join(f"{kind} {100 * n // len(seen)}%" for kind, n in kinds.most_common(5))
        counts = Counter(t.colour for t in self.screen.things if t is not self.screen.me)
        others = ", ".join(f"{colour} x{n}" for colour, n in counts.most_common(8))
        own = self.screen.me.colour if self.screen.me else "unknown"
        sense = SENSE.get(self.notes.get("skill", ""), "")
        wrong = f"\nIt is failing now: {self._urgent}. Change it." if self._urgent else ""
        return (
            f"{report}\nWatched for {len(seen)} decisions, the skill did: {did}.{wrong}\n"
            f"Colours of the other objects: {others}. Your colour is {own}: never target it.\n"
            f"{sense}\n{ALWAYS}\nChange what would score more; do not repeat code that did badly."
        )

    def _adopt(self) -> None:
        if self._thread is None or self._thread.is_alive():
            return
        verdict = re.match(r"WATCH (\d+)( KEEP)?", self._reply or "")
        self.patience = 5 * int(verdict[1]) if verdict else FIRST
        if verdict and verdict[2] and self.versions and not self._urgent:
            self._thread, self._reply = None, None
            self.kept += 1
            self._since = self._mine = self._menus = 0
            return
        count = len(self.versions)
        super()._adopt()
        if len(self.versions) > count:
            self._window.clear()
