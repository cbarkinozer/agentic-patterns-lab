"""Can a model find a named object on a real game screen? Kaggle GPU only.

A diagnostic, not a player: the true positions come from per-game colour rules
applied to saved screenshots. The player never uses those rules.

  prepare TRACES OUT   label saved frames (local)
  run MODEL            ask where each object is, at three resolutions (GPU)
  build FRAMES OUT     pack a Kaggle script
"""

import argparse
import base64
from collections.abc import Callable
import json
from pathlib import Path
import random
import sys
from typing import Any

from PIL import Image

from spatial_probe import TEMPLATE, KERNEL, Questions, _choice

WIDTH = 640  # packed frames must keep the kernel script small
MODELS = ("d1", "reflex")
NAMES = {
    3: (("left", "centre", "right"), ("top", "middle", "bottom")),
    5: (
        ("far left", "left", "centre", "right", "far right"),
        ("top", "upper", "middle", "lower", "bottom"),
    ),
}
Pixel = Callable[[int, int, int], bool]
Ask = Callable[[str, Questions, Image.Image], dict[str, str]]
Point = tuple[float, float]

# game -> (colour of the object, plausible blob area at 768 px wide, phrasings)
OBJECTS: dict[str, tuple[Pixel, tuple[int, int], dict[str, str]]] = {
    "asteroid_capitalist": (
        lambda r, g, b: g > 170 and r > 90 and g - b > 18 and g >= r,
        (60, 450),
        {"looks": "the pale green spaceship", "role": "the ship the player controls"},
    ),
    "off_line": (
        lambda r, g, b: (b > 150 and r < 140) or r + g + b < 60,
        (600, 1400),
        {"looks": "the largest square", "role": "the square the player controls"},
    ),
    "cavebots": (
        lambda r, g, b: b > 130 and 90 < r < 190 and g < 120 and r - g > 25 and b - r > 15,
        (150, 900),
        {"looks": "the purple machine"},
    ),
    "blarglike": (
        lambda r, g, b: r > 140 and g > 140 and g - b > 30 and r - b > 25,
        (60, 700),
        {"looks": "the yellow box"},
    ),
}


def blobs(picture: Image.Image, wanted: Pixel, solid: bool = False) -> list[tuple[int, Point]]:
    """Connected areas of the wanted colour: (area, normalised centre), largest first."""
    width, height = picture.size
    raw = picture.convert("RGB").tobytes()
    todo = {
        (i % width, i // width)
        for i in range(width * height)
        if wanted(raw[3 * i], raw[3 * i + 1], raw[3 * i + 2])
    }
    found: list[tuple[int, Point]] = []
    while todo:
        stack = [todo.pop()]
        members: list[tuple[int, int]] = []
        while stack:
            x, y = stack.pop()
            members.append((x, y))
            for near in ((x + dx, y + dy) for dx in range(-2, 3) for dy in range(-2, 3)):
                if near in todo:
                    todo.remove(near)
                    stack.append(near)
        xs, ys = [m[0] for m in members], [m[1] for m in members]
        if max(xs) - min(xs) < 4 or max(ys) - min(ys) < 4:
            continue  # thin lines
        wide, high = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
        if solid and (len(members) < 0.8 * wide * high or not 0.8 < wide / high < 1.25):
            continue  # not a filled square
        centre = (sum(xs) / len(xs) / width, sum(ys) / len(ys) / height)
        found.append((len(members), centre))
    return sorted(found, reverse=True)


def locate_one(picture: Image.Image, game: str) -> Point | None:
    """The object's centre, only when exactly one blob has a plausible size."""
    wanted, (low, high), _ = OBJECTS[game]
    fits = [
        centre
        for area, centre in blobs(picture, wanted, solid=game == "off_line")
        if low <= area <= high and centre[1] > 0.07  # status icons sit above this
    ]
    return fits[0] if len(fits) == 1 else None


def shifted(picture: Image.Image, point: Point, target: Point) -> Image.Image:
    """Slide the screen so the object lands on the target; fill the gap flat.

    The saved runs leave most objects in a few places, which a fixed answer
    could match by luck.
    """
    width, height = picture.size
    colours = picture.getcolors(width * height) or []
    fill = max(colours)[1] if colours else (0, 0, 0)
    moved = Image.new("RGB", picture.size, fill)
    offset = (int((target[0] - point[0]) * width), int((target[1] - point[1]) * height))
    moved.paste(picture, offset)
    return moved


def prepare(traces: Path, output: Path, per_game: int = 8, seed: int = 0) -> None:
    output.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    truth: dict[str, dict[str, Any]] = {}
    for game in OBJECTS:
        found: list[tuple[Point, Path]] = []
        for path in sorted(traces.rglob(f"{game}-*/trace/*.jpg")):
            point = locate_one(Image.open(path).convert("RGB"), game)
            if point is not None:
                found.append((point, path))
        picked = rng.sample(found, min(per_game, len(found)))
        for number, (point, path) in enumerate(picked):
            target = (rng.uniform(0.08, 0.92), rng.uniform(0.12, 0.88))
            picture = shifted(Image.open(path).convert("RGB"), point, target)
            picture.thumbnail((WIDTH, WIDTH))
            name = f"{game}-{number}.jpg"
            picture.save(output / name, quality=55)
            truth[name] = {"game": game, "point": target}
        print(game, len(found), "labelled frames,", len(picked), "used")
    (output / "truth.json").write_text(json.dumps(truth, indent=1))


def where(thing: str, bins: int) -> Questions:
    columns, rows = NAMES[bins]
    return {
        "x": _choice(
            f"Where is {thing} from left to right?",
            {c: f"In the {c} part of the image" for c in columns},
        ),
        "y": _choice(
            f"Where is {thing} from top to bottom?",
            {r: f"In the {r} part of the image" for r in rows},
        ),
    }


def binned(ask: Ask, picture: Image.Image, thing: str, bins: int) -> Point:
    columns, rows = NAMES[bins]
    answer = ask("You are looking at a video game screen.", where(thing, bins), picture)
    return (
        (columns.index(answer["x"]) + 0.5) / bins,
        (rows.index(answer["y"]) + 0.5) / bins,
    )


def zoomed(ask: Ask, picture: Image.Image, thing: str) -> Point:
    """Pick a ninth of the screen, enlarge it with a margin, and ask again."""
    x, y = binned(ask, picture, thing, 3)
    left, top = max(0.0, x - 0.25), max(0.0, y - 0.25)
    right, bottom = min(1.0, x + 0.25), min(1.0, y + 0.25)
    width, height = picture.size
    crop = picture.crop(
        (int(left * width), int(top * height), int(right * width), int(bottom * height))
    )
    crop = crop.resize((width, height))
    u, v = binned(ask, crop, thing, 3)
    return left + u * (right - left), top + v * (bottom - top)


METHODS: dict[str, Callable[[Ask, Image.Image, str], Point]] = {
    "bins3": lambda ask, picture, thing: binned(ask, picture, thing, 3),
    "bins5": lambda ask, picture, thing: binned(ask, picture, thing, 5),
    "zoom": zoomed,
}


def evaluate(ask: Ask, folder: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Distance from the true point, and the share within a tenth of the screen."""
    truth = json.loads((folder / "truth.json").read_text())
    rows: list[dict[str, Any]] = []
    for name, label in truth.items():
        picture = Image.open(folder / name).convert("RGB")
        for phrasing, thing in OBJECTS[label["game"]][2].items():
            for method, find in METHODS.items():
                x, y = find(ask, picture, thing)
                dx, dy = abs(x - label["point"][0]), abs(y - label["point"][1])
                rows.append(
                    {
                        "frame": name,
                        "game": label["game"],
                        "phrasing": phrasing,
                        "method": method,
                        "guess": (x, y),
                        "truth": label["point"],
                        "error": (dx * dx + dy * dy) ** 0.5,
                        "close": dx <= 0.1 and dy <= 0.1,
                    }
                )
    summary: dict[str, Any] = {}
    for key in sorted({(r["game"], r["phrasing"], r["method"]) for r in rows}):
        picked = [r for r in rows if (r["game"], r["phrasing"], r["method"]) == key]
        summary[" ".join(key)] = {
            "n": len(picked),
            "close": sum(r["close"] for r in picked) / len(picked),
            "error": sum(r["error"] for r in picked) / len(picked),
        }
    return summary, rows


def run(name: str, output: Path) -> None:
    import spatial_probe

    ask = spatial_probe.load_decision_model(name)
    summary, rows = evaluate(ask, Path(__file__).with_name("frames"))
    (output / f"{name}.json").write_text(json.dumps({"summary": summary, "rows": rows}))
    print("SUMMARY", name, json.dumps(summary), flush=True)


def build(frames: Path, output: Path) -> None:
    here = Path(__file__).resolve().parent
    modules = ("locate_probe", "spatial_probe", "player_study", "decision_player", "snap", "steering_player", "heldout", "explorer")
    files = {f"{n}.py": here / f"{n}.py" for n in (*modules, "public_games", "study")}
    files |= {f"frames/{p.name}": p for p in sorted(frames.iterdir())}
    encoded = {k: base64.b64encode(p.read_bytes()).decode("ascii") for k, p in files.items()}
    # edit the launcher before the files go in: their names must not change
    script = TEMPLATE.replace("spatial_probe.py", "locate_probe.py").replace(
        "    (root / name).write_bytes",
        "    (root / name).parent.mkdir(exist_ok=True)\n    (root / name).write_bytes",
    )
    script = script.replace("{files}", json.dumps(encoded, indent=1))
    script = script.replace("{models}", repr(MODELS))
    output.mkdir(parents=True, exist_ok=True)
    (output / "kernel.py").write_text(script)
    metadata = KERNEL | {"id": "cbarkinozer/gga-locate-probe", "title": "GGA Locate Probe"}
    (output / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2))
    print(len(script), "bytes")


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    preparer = commands.add_parser("prepare")
    preparer.add_argument("traces", type=Path)
    preparer.add_argument("output", type=Path)
    runner = commands.add_parser("run")
    runner.add_argument("model", choices=MODELS)
    runner.add_argument("--output", type=Path, required=True)
    builder = commands.add_parser("build")
    builder.add_argument("frames", type=Path)
    builder.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.traces, args.output)
    elif args.command == "run":
        run(args.model, args.output)
    else:
        build(args.frames, args.output)


if __name__ == "__main__":
    sys.exit(main())
