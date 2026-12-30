"""A game-agnostic player: screenshots plus the public description and controls.

It never reads the game id, title or genre, and has no per-game branches.
`Explorer` picks a play style from the controls text:

- turn-based: tap the direction tried least on the current screen;
- aim and fire: hold the button, aim at what moves against the camera;
- steering: hold one direction, or none, for a few decisions;
- pointer: click salient regions and press the listed letter keys on them.

When the screen stops changing, and at a fixed period, it probes for a menu with
confirm keys, listed restart keys and clicks on button-like regions.

`RandomPlayer` draws from the same controls with no screen feedback.
"""

from dataclasses import dataclass, field
import io
import random
import re
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image

Frame = NDArray[np.float32]
Action = tuple[str, dict[str, Any]]

SMALL = (160, 100)  # width, height of the analysis frame
ARROWS = ("ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight")


@dataclass(frozen=True)
class Profile:
    moves: tuple[str, ...]
    letters: tuple[str, ...]
    restart: tuple[str, ...]
    mouse: bool
    aim: bool
    turn_based: bool


def profile(description: str, controls: str) -> Profile:
    """Which inputs the public brief mentions."""
    text = f"{description} {controls}".lower()
    moves: list[str] = list(ARROWS) if "arrow" in text else []
    if "wasd" in text:
        moves += ["w", "a", "s", "d"]
    restart = tuple(sorted(set(re.findall(r"press '?([b-hj-z])'? ", controls.lower()))))
    letters = tuple(
        letter.lower()
        for letter in sorted(set(re.findall(r"\b([B-HJ-Z])\b", controls)))
        if letter.lower() not in restart or "build" in text
    )
    return Profile(
        moves=tuple(moves),
        letters=letters,
        restart=restart,
        mouse="click" in text or "mouse" in text,
        aim="aim" in text,
        turn_based="turn-based" in text or "per press" in text,
    )


def small_frame(image: bytes) -> Frame:
    picture = Image.open(io.BytesIO(image)).convert("L").resize(SMALL)
    return np.asarray(picture, dtype=np.float32)


def camera_shift(before: Frame, after: Frame) -> tuple[int, int]:
    """Global (dy, dx) translation between frames, by phase correlation."""
    cross = np.fft.rfft2(after) * np.conj(np.fft.rfft2(before))
    response = np.fft.irfft2(cross / (np.abs(cross) + 1e-6), s=before.shape)
    peak_y, peak_x = divmod(int(np.argmax(response)), before.shape[1])
    height, width = before.shape
    return (
        peak_y - height if peak_y > height // 2 else peak_y,
        peak_x - width if peak_x > width // 2 else peak_x,
    )


def moving_target(before: Frame, after: Frame) -> tuple[float, float] | None:
    """(x, y) in 0..1 of the nearest thing moving against the camera, off centre."""
    residual = np.abs(after - np.roll(before, camera_shift(before, after), axis=(0, 1)))
    height, width = residual.shape
    cells = residual.reshape(height // 5, 5, width // 5, 5).mean(axis=(1, 3))
    rows, cols = np.nonzero(cells > max(12.0, 4.0 * float(cells.mean())))
    best: tuple[float, float, float] | None = None
    for row, col in zip(rows.tolist(), cols.tolist(), strict=True):
        x, y = (col + 0.5) * 5 / width, (row + 0.5) * 5 / height
        distance = (x - 0.5) ** 2 + (y - 0.5) ** 2
        if distance > 0.006 and (best is None or distance < best[0]):
            best = (distance, x, y)
    return None if best is None else (best[1], best[2])


def regions(frame: Frame) -> list[tuple[float, float]]:
    """Centres (0..1) of compact high-contrast regions.

    Button-shaped boxes (wide and low) come first, then nearest the centre.
    """
    edges = np.abs(np.diff(frame, axis=0, prepend=frame[:1])) + np.abs(
        np.diff(frame, axis=1, prepend=frame[:, :1])
    )
    height, width = edges.shape
    busy = edges.reshape(height // 4, 4, width // 4, 4).mean(axis=(1, 3)) > 14.0
    todo = {(int(r), int(c)) for r, c in zip(*np.nonzero(busy), strict=True)}
    found: list[tuple[bool, float, float, float]] = []
    while todo:
        stack = [todo.pop()]
        cells = list(stack)
        while stack:
            row, col = stack.pop()
            for near in ((row + 1, col), (row - 1, col), (row, col + 1), (row, col - 1)):
                if near in todo:
                    todo.remove(near)
                    stack.append(near)
                    cells.append(near)
        rows, cols = [r for r, _ in cells], [c for _, c in cells]
        if 3 <= len(cells) <= 120:
            tall, wide = max(rows) - min(rows) + 1, max(cols) - min(cols) + 1
            x = (min(cols) + max(cols) + 1) * 2 / width
            y = (min(rows) + max(rows) + 1) * 2 / height
            button = 1.5 <= wide / tall <= 8 and tall <= 4
            found.append((not button, (x - 0.5) ** 2 + (y - 0.5) ** 2, x, y))
    return [(x, y) for _, _, x, y in sorted(found)]


def outlines(frame: Frame) -> list[tuple[float, float]]:
    """Centres (0..1) of outlined boxes, nearest the centre first.

    A faint button border is too weak and thin for `regions`: here a box is two
    horizontal edges of matching extent, one a little above the other.
    """
    edge = np.abs(np.diff(frame, axis=0)) > 6.0
    height, width = frame.shape
    runs: list[tuple[int, int, int]] = []
    for row, line in enumerate(edge):
        bounds = np.flatnonzero(np.diff(np.concatenate(([0], line.astype(np.int8), [0]))))
        pairs = zip(bounds[::2].tolist(), bounds[1::2].tolist(), strict=True)
        runs.extend((row, left, right) for left, right in pairs if right - left >= 16)
    found: list[tuple[float, float]] = []
    for top, left, right in runs:
        below = [
            low
            for low, other_left, other_right in runs
            if 5 <= low - top <= 22
            and abs(left - other_left) <= 3
            and abs(right - other_right) <= 3
            and 2 <= (right - left) / (low - top) <= 12
        ]
        if not below:
            continue
        x, y = (left + right) / 2 / width, (top + min(below) + 1) / 2 / height
        if all(abs(x - u) > 0.05 or abs(y - v) > 0.05 for u, v in found):
            found.append((x, y))
    return sorted(found, key=lambda p: (p[0] - 0.5) ** 2 + (p[1] - 0.5) ** 2)


def signature(frame: Frame) -> bytes:
    """A coarse screen identity that ignores small animation."""
    cells = frame.reshape(10, 10, 10, 16).mean(axis=(1, 3))
    return (cells // 24).astype(np.uint8).tobytes()


@dataclass
class Explorer:
    seed: int = 0
    period: int = 20  # decisions between menu probes
    _rng: random.Random = field(init=False)
    _before: Frame | None = None
    _count: int = 0
    _still: int = 0
    _probe: int = 0
    _click: int = 0
    _held: tuple[str, ...] = ()
    _hold_left: int = 0
    _tried: dict[tuple[bytes, str], int] = field(default_factory=dict[tuple[bytes, str], int])
    _last: tuple[bytes, str] | None = None

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)

    def step(self, image: bytes, info: dict[str, Any]) -> Action:
        brief = profile(str(info.get("description", "")), str(info.get("controls", "")))
        size = (int(info["width"]), int(info["height"]))
        frame = small_frame(image)
        before = frame if self._before is None else self._before
        self._before = frame
        self._count += 1
        changed = float(np.abs(frame - before).mean())
        self._still = self._still + 1 if changed < 0.15 else 0
        stalled = self._still >= (8 if brief.turn_based else 5)
        if stalled or self._count % self.period == 1:
            self._still = 0
            return self._probe_menu(brief, frame, size)
        return self._play(image, info, brief, before, frame, changed)

    def _play(
        self,
        image: bytes,
        info: dict[str, Any],
        brief: Profile,
        before: Frame,
        frame: Frame,
        changed: float,
    ) -> Action:
        """Choose one in-play action. Overridden by model-driven players."""
        del image  # the heuristics read only the small frame
        size = (int(info["width"]), int(info["height"]))
        if brief.turn_based and brief.moves:
            return self._turn(brief, frame, changed)
        if brief.aim:
            return self._shoot(brief, before, frame, size)
        if brief.mouse:
            return self._pointer(brief, frame, size)
        return self._steer(brief)

    def _probe_menu(self, brief: Profile, frame: Frame, size: tuple[int, int]) -> Action:
        keys = [*brief.restart, "Space", "Enter"]
        options = [o for key in keys for o in ((key, "click") if brief.mouse else (key,))]
        choice = options[self._probe % len(options)]
        self._probe += 1
        if choice != "click":
            return "press_key", {"key": choice}
        spots = [*outlines(frame)[:4], *regions(frame)[:8], (0.5, 0.5)]
        x, y = spots[self._click % len(spots)]
        self._click += 1
        return "click", _pixel(x, y, size)

    def _turn(self, brief: Profile, frame: Frame, changed: float) -> Action:
        if self._count % 2 == 0:  # let the step animation finish
            return "skip", {}
        state = signature(frame)
        if self._last is not None and changed < 0.15:  # blocked: avoid it here
            self._tried[self._last] = self._tried.get(self._last, 0) + 3
        key = min(
            brief.moves, key=lambda k: (self._tried.get((state, k), 0), self._rng.random())
        )
        self._last = (state, key)
        self._tried[self._last] = self._tried.get(self._last, 0) + 1
        return "press_key", {"key": key}

    def _persist(self, choices: list[tuple[str, ...]], low: int, high: int) -> list[str]:
        if self._hold_left <= 0:
            self._held = self._rng.choice(choices)
            self._hold_left = self._rng.randint(low, high)
        self._hold_left -= 1
        return list(self._held)

    def _shoot(self, brief: Profile, before: Frame, frame: Frame, size: tuple[int, int]) -> Action:
        target = moving_target(before, frame)
        if target is None:  # sweep around the centre
            angle = self._count * 0.6
            target = (0.5 + 0.2 * float(np.cos(angle)), 0.5 + 0.3 * float(np.sin(angle)))
        keys = self._persist([(), *((move,) for move in brief.moves)], 3, 12)
        step = {"keys": keys, "buttons": ["left"], "duration_ms": 400, **_pixel(*target, size)}
        release = {"keys": keys, "duration_ms": 0}  # so that menus see a whole click
        return "sequence", {"steps": [{**step, "duration_ms": 150}, release]}

    def _steer(self, brief: Profile) -> Action:
        if not brief.moves:
            return "press_key", {"key": "Space"}
        keys = self._persist([(), *((move,) for move in brief.moves)], 1, 4)
        return "sequence", {"steps": [{"keys": keys, "duration_ms": 200}]}

    def _pointer(self, brief: Profile, frame: Frame, size: tuple[int, int]) -> Action:
        spots = regions(frame)
        if spots and self._rng.random() < 0.6:
            x, y = self._rng.choice(spots)
            x += self._rng.uniform(-0.04, 0.04)
            y += self._rng.uniform(-0.04, 0.04)
        else:
            x, y = self._rng.uniform(0.05, 0.95), self._rng.uniform(0.05, 0.95)
        point = _pixel(x, y, size)
        roll = self._rng.random()
        if brief.letters and roll < 0.4:
            key = self._rng.choice(brief.letters)
            return "sequence", {
                "steps": [{"duration_ms": 50, **point}, {"keys": [key], "duration_ms": 100}]
            }
        return "click", point


@dataclass
class RandomPlayer:
    seed: int = 0
    _rng: random.Random = field(init=False)

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)

    def step(self, image: bytes, info: dict[str, Any]) -> Action:
        del image  # deliberately blind
        brief = profile(str(info.get("description", "")), str(info.get("controls", "")))
        keys = [*brief.moves, *brief.letters, *brief.restart, "Space", "Enter"]
        if brief.mouse and self._rng.random() < 0.5:
            size = (int(info["width"]), int(info["height"]))
            return "click", _pixel(self._rng.random(), self._rng.random(), size)
        return "press_key", {"key": self._rng.choice(keys)}


def _pixel(x: float, y: float, size: tuple[int, int]) -> dict[str, int]:
    width, height = size
    return {
        "x": min(width - 1, max(0, int(x * width))),
        "y": min(height - 1, max(0, int(y * height))),
    }
