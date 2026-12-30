"""Which d1 settings are fast enough on a T4 and still find objects? Kaggle GPU only.

For each number format and image size: seconds per call by question count, and
locate accuracy on the labelled real screens with two or one question per look.

  run            on the GPU
  build FRAMES OUT   pack a Kaggle script
"""

import argparse
import base64
import json
from pathlib import Path
import sys
import time

from PIL import Image

import locate_probe
from spatial_probe import KERNEL, TEMPLATE, _choice

DTYPES = ("bfloat16", "float16")
SIDES = (768, 512)
CELLS = {
    f"{row} {column}": (x, y)
    for y, row in enumerate(("top", "middle", "bottom"))
    for x, column in enumerate(("left", "centre", "right"))
}


def cell_look(ask, picture: Image.Image, thing: str) -> tuple[float, float]:
    """One question with nine answers instead of two with three."""
    asked = {
        "cell": _choice(
            f"Which part of the image holds {thing}?",
            {cell: f"The {cell} of the image" for cell in CELLS},
        )
    }
    column, row = CELLS[ask("You are looking at a video game screen.", asked, picture)["cell"]]
    return (column + 0.5) / 3, (row + 0.5) / 3


def cell_zoom(ask, picture: Image.Image, thing: str) -> tuple[float, float]:
    x, y = cell_look(ask, picture, thing)
    left, top = max(0.0, x - 0.25), max(0.0, y - 0.25)
    right, bottom = min(1.0, x + 0.25), min(1.0, y + 0.25)
    width, height = picture.size
    crop = picture.crop(
        (int(left * width), int(top * height), int(right * width), int(bottom * height))
    )
    u, v = cell_look(ask, crop.resize((width, height)), thing)
    return left + u * (right - left), top + v * (bottom - top)


METHODS = {"xy_zoom": locate_probe.zoomed, "cell_zoom": cell_zoom}


def timed(ask, picture: Image.Image, count: int) -> float:
    asked = {
        f"q{i}": _choice("Where is the ship?", {"left": "Left", "right": "Right"})
        for i in range(count)
    }
    start = time.monotonic()
    for _ in range(5):
        ask("A game.", asked, picture)
    return (time.monotonic() - start) / 5


def measure(ask, folder: Path, side: int) -> dict[str, float]:
    truth = json.loads((folder / "truth.json").read_text())
    pictures = {}
    for name in truth:
        pictures[name] = Image.open(folder / name).convert("RGB")
        pictures[name].thumbnail((side, side))
    first = next(iter(pictures.values()))
    timed(ask, first, 1)  # warm up
    result = {f"seconds_{n}q": round(timed(ask, first, n), 3) for n in (1, 2, 6)}
    for method, find in METHODS.items():
        close = []
        for name, label in truth.items():
            phrases = locate_probe.OBJECTS[label["game"]][2]
            thing = phrases.get("role", phrases["looks"])
            x, y = find(ask, pictures[name], thing)
            close.append(
                abs(x - label["point"][0]) <= 0.1 and abs(y - label["point"][1]) <= 0.1
            )
        result[f"close_{method}"] = round(sum(close) / len(close), 3)
    return result


def run(output: Path) -> None:
    import torch
    from transformers import AutoModel

    from player_study import D1_REVISION

    results = {}
    for dtype in DTYPES:
        model = AutoModel.from_pretrained(
            "LiquidAI/d1-2B",
            revision=D1_REVISION,
            trust_remote_code=True,
            dtype=getattr(torch, dtype),
        )
        model = model.to("cuda").eval()

        def ask(state, asked, image, model=model):
            with torch.inference_mode():
                answers = model.system_one(state, asked, media=[image])["answers"]
            return {q: str(a["choice"]) for q, a in answers.items()}

        for side in SIDES:
            key = f"{dtype}-{side}"
            results[key] = measure(ask, Path(__file__).with_name("frames"), side)
            print("SPEED", key, json.dumps(results[key]), flush=True)
            (output / "speed.json").write_text(json.dumps(results, indent=1))
        del model, ask
        torch.cuda.empty_cache()


def build(frames: Path, output: Path) -> None:
    here = Path(__file__).resolve().parent
    modules = ("speed_probe", "locate_probe", "spatial_probe", "player_study", "decision_player")
    modules += ("snap", "steering_player", "heldout", "explorer", "public_games", "study")
    files = {f"{n}.py": here / f"{n}.py" for n in modules}
    files |= {f"frames/{p.name}": p for p in sorted(frames.iterdir())}
    encoded = {k: base64.b64encode(p.read_bytes()).decode("ascii") for k, p in files.items()}
    script = TEMPLATE.split("for model in")[0].replace(
        "    (root / name).write_bytes",
        "    (root / name).parent.mkdir(exist_ok=True)\n    (root / name).write_bytes",
    )
    script += 'subprocess.run([sys.executable, str(root / "speed_probe.py"), "run"], check=True)\n'
    output.mkdir(parents=True, exist_ok=True)
    (output / "kernel.py").write_text(script.replace("{files}", json.dumps(encoded)))
    metadata = KERNEL | {"id": "cbarkinozer/gga-speed-probe", "title": "GGA Speed Probe"}
    (output / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("run")
    builder = commands.add_parser("build")
    builder.add_argument("frames", type=Path)
    builder.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "run":
        run(Path("/kaggle/working"))
    else:
        build(args.frames, args.output)


if __name__ == "__main__":
    sys.exit(main())
