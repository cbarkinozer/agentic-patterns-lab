"""The generic explorer with a vision decision model making the in-play choices.

Menu probing, stall handling and input skills are the explorer's. The model only
says whether the screen is a menu and picks directions, a screen area and a key.
Nothing here reads a game's id, title or genre.

`ask(state, questions, image)` returns typed answers: a `choice` entry holds the
chosen criterion under "choice".
"""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
import io
from typing import Any

from PIL import Image

from explorer import Action, Explorer, Frame, Profile, regions

Questions = dict[str, dict[str, Any]]
Ask = Callable[[str, Questions, Image.Image], dict[str, dict[str, Any]]]
Advise = Callable[[str, Image.Image], str]
Record = Callable[[dict[str, Any], Image.Image], None]

MODEL_SIDE = 768  # longest screenshot side given to a model
ROWS = ("top", "middle", "bottom")
COLUMNS = ("left", "centre", "right")
CELLS = {f"{r} {c}": (row, col) for row, r in enumerate(ROWS) for col, c in enumerate(COLUMNS)}


def _choice(instructions: str, criteria: dict[str, str]) -> dict[str, Any]:
    return {"type": "choice", "instructions": instructions, "criteria": criteria}


def questions(brief: Profile) -> Questions:
    """What to ask, built only from the inputs the public brief mentions."""
    asked: Questions = {
        "screen": _choice(
            "What kind of screen is shown?",
            {
                "menu": "A title, menu or game over screen waiting for the player",
                "gameplay": "The game itself is being played",
            },
        )
    }
    if brief.moves and brief.turn_based:
        asked["step"] = _choice(
            "Which way should the player character step next?",
            {way: f"Step {way}" for way in ("up", "down", "left", "right")},
        )
    elif brief.moves:
        asked["horizontal"] = _choice(
            "How should the player move horizontally right now?",
            {"left": "Move left", "stay": "No horizontal movement", "right": "Move right"},
        )
        asked["vertical"] = _choice(
            "How should the player move vertically right now?",
            {"up": "Move up", "stay": "No vertical movement", "down": "Move down"},
        )
    if brief.mouse:
        aim = "shoot at" if brief.aim else "click"
        asked["target"] = _choice(
            f"Which part of the screen holds the most important thing to {aim}?",
            {cell: f"The {cell} of the screen" for cell in CELLS},
        )
    if brief.letters and not brief.aim:
        asked["key"] = _choice(
            "Which key should be pressed now, according to the controls?",
            {"none": "Press no key"} | {k: f"Press {k.upper()}" for k in brief.letters},
        )
    return asked


def state_text(info: dict[str, Any], hint: str = "") -> str:
    advice = f" Advice from a coach watching the game: {hint}" if hint else ""
    return (
        "You are playing a game you have not seen before. "
        f"Game: {info.get('description', '')} Controls: {info.get('controls', '')}"
        f"{advice}"
    )


@dataclass
class DecisionPlayer(Explorer):
    ask: Ask = field(kw_only=True)
    log: list[dict[str, str]] = field(default_factory=list[dict[str, str]])
    advise: Advise | None = None  # a slower teacher; its hint joins the state
    every: int = 25  # decisions between hints while the screen keeps changing
    hints: list[str] = field(default_factory=list[str])
    _since: int = 0
    record: Record | None = None  # receives every model decision, for traces

    def _play(
        self,
        image: bytes,
        info: dict[str, Any],
        brief: Profile,
        before: Frame,
        frame: Frame,
        changed: float,
    ) -> Action:
        del before
        size = (int(info["width"]), int(info["height"]))
        picture = Image.open(io.BytesIO(image)).convert("RGB")
        picture.thumbnail((MODEL_SIDE, MODEL_SIDE))  # full frames made d1 several times slower
        self._coach(info, picture, changed)
        hint = self.hints[-1] if self.hints else ""
        state = state_text(info, hint)
        answers = self.ask(state, questions(brief), picture)
        chosen = {name: str(answer["choice"]) for name, answer in answers.items()}
        self.log.append(chosen)
        if chosen["screen"] == "menu":
            action = self._probe_menu(brief, frame, size)
        else:
            action = self._act(brief, frame, size, chosen)
        if self.record is not None:
            entry = {"step": self._count, "size": size, "state": state, "hint": hint}
            self.record(entry | {"answers": answers, "action": action}, picture)
        return action

    def _coach(self, info: dict[str, Any], picture: Image.Image, changed: float) -> None:
        """Ask for a hint at a fixed pace, and sooner when the screen barely moves."""
        if self.advise is None:
            return
        wait = self.every // 5 if changed < 0.15 else self.every
        if not self.hints or self._since >= wait:
            self.hints.append(self.advise(state_text(info), picture))
            self._since = 0
        self._since += 1

    def _act(
        self, brief: Profile, frame: Frame, size: tuple[int, int], chosen: dict[str, str]
    ) -> Action:
        if "step" in chosen:
            return "press_key", {"key": _key(chosen["step"], brief)}
        keys = [
            _key(way, brief)
            for way in (chosen.get("horizontal"), chosen.get("vertical"))
            if way is not None and way != "stay"
        ]
        if "target" not in chosen:
            return "sequence", {"steps": [{"keys": keys, "duration_ms": 200}]}
        point = self._aim_point(frame, size, chosen["target"])
        if brief.aim:
            step = {"keys": keys, "buttons": ["left"], "duration_ms": 150, **point}
            return "sequence", {"steps": [step, {"keys": keys, "duration_ms": 0}]}
        key = chosen.get("key", "none")
        if key != "none":
            keys = [*keys, key]
        if not keys:
            return "click", point
        return "sequence", {
            "steps": [{"duration_ms": 50, **point}, {"keys": keys, "duration_ms": 150}]
        }

    def _aim_point(self, frame: Frame, size: tuple[int, int], cell: str) -> dict[str, int]:
        """A visible region inside the chosen cell, else a point near its centre."""
        row, col = CELLS[cell]
        inside = [(x, y) for x, y in regions(frame) if (int(y * 3), int(x * 3)) == (row, col)]
        if inside:
            x, y = self._rng.choice(inside[:4])
        else:
            x = (col + 0.5 + self._rng.uniform(-0.25, 0.25)) / 3
            y = (row + 0.5 + self._rng.uniform(-0.25, 0.25)) / 3
        width, height = size
        return {
            "x": min(width - 1, max(0, int(x * width))),
            "y": min(height - 1, max(0, int(y * height))),
        }

    def summary(self) -> dict[str, dict[str, int]]:
        """How often each answer was given: a stuck or blind model shows up here."""
        counts: dict[str, Counter[str]] = {}
        for chosen in self.log:
            for name, answer in chosen.items():
                counts.setdefault(name, Counter())[answer] += 1
        return {name: dict(count) for name, count in counts.items()}


def _key(way: str, brief: Profile) -> str:
    """The key for a direction, preferring arrows when the brief lists them."""
    if "ArrowUp" in brief.moves:
        return f"Arrow{way.title()}"
    return {"up": "w", "down": "s", "left": "a", "right": "d"}[way]
