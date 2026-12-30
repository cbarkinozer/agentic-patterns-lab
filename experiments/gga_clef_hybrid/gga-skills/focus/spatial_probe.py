"""Can a model see where things are? Made-up frames with known answers. Kaggle GPU only.

Each frame has a red circle (the goal) and a white square (the player) in
different rows and columns of a 3x3 grid; only their positions change. Three
levels of question separate seeing from understanding the task:

  locate  where is the red circle
  told    which way to move, having been told what the player controls
  vague   which way to move, worded like the in-game player with no such help

`spatial_probe.py run MODEL` runs on the GPU; `build OUT` packs a Kaggle script.
"""

import argparse
import base64
from collections import Counter
from collections.abc import Callable
import json
from pathlib import Path
import random
import sys
from typing import Any

from PIL import Image, ImageDraw

SIZE = (768, 480)
COLUMNS = ("left", "centre", "right")
ROWS = ("top", "middle", "bottom")
STYLES = ("plain", "cluttered")  # cluttered: small objects among grey blocks
MODELS = ("reflex", "d1", "teacher")
TEACHER = "Qwen/Qwen3.5-4B"

Questions = dict[str, dict[str, Any]]
Ask = Callable[[str, Questions, Image.Image], dict[str, str]]
Frame = tuple[str, Image.Image, dict[str, str]]


def _choice(instructions: str, criteria: dict[str, str]) -> dict[str, Any]:
    return {"type": "choice", "instructions": instructions, "criteria": criteria}


MOVES: Questions = {
    "horizontal": _choice(
        "How should the player move horizontally right now?",
        {"left": "Move left", "stay": "No horizontal movement", "right": "Move right"},
    ),
    "vertical": _choice(
        "How should the player move vertically right now?",
        {"up": "Move up", "stay": "No vertical movement", "down": "Move down"},
    ),
}
LOCATE: Questions = {
    "side": _choice(
        "Where is the red circle from left to right?",
        {c: f"In the {c} third of the image" for c in COLUMNS},
    ),
    "height": _choice(
        "Where is the red circle from top to bottom?",
        {r: f"In the {r} third of the image" for r in ROWS},
    ),
    "cell": _choice(
        "Which part of the image holds the red circle?",
        {f"{r} {c}": f"The {r} {c} of the image" for r in ROWS for c in COLUMNS},
    ),
}
LEVELS: dict[str, tuple[str, Questions]] = {
    "locate": ("You are looking at an image.", LOCATE),
    "told": ("You control the white square. Move it onto the red circle.", MOVES),
    "vague": (
        "You are playing a game you have not seen before. "
        "Game: Reach the goal. Controls: Arrow keys move.",
        MOVES,
    ),
}


def frames(seed: int = 0, repeats: int = 4) -> list[Frame]:
    """Every goal cell equally often, so a constant answer scores at chance."""
    rng = random.Random(seed)
    cells = [(row, col) for row in range(3) for col in range(3)]
    made: list[Frame] = []
    for style in STYLES:
        for number, goal in enumerate(cells * repeats):
            player = rng.choice([c for c in cells if c[0] != goal[0] and c[1] != goal[1]])
            picture = _draw(rng, style, goal, player)
            truth = {
                "side": COLUMNS[goal[1]],
                "height": ROWS[goal[0]],
                "cell": f"{ROWS[goal[0]]} {COLUMNS[goal[1]]}",
                "horizontal": "right" if goal[1] > player[1] else "left",
                "vertical": "down" if goal[0] > player[0] else "up",
            }
            made.append((f"{style}-{number:02d}", picture, truth))
    return made


def _draw(
    rng: random.Random, style: str, goal: tuple[int, int], player: tuple[int, int]
) -> Image.Image:
    picture = Image.new("RGB", SIZE, (18, 20, 34))
    draw = ImageDraw.Draw(picture)
    radius = 40 if style == "plain" else 16

    def centre(cell: tuple[int, int]) -> tuple[float, float]:
        row, col = cell
        return (
            (col + 0.5 + rng.uniform(-0.2, 0.2)) * SIZE[0] / 3,
            (row + 0.5 + rng.uniform(-0.2, 0.2)) * SIZE[1] / 3,
        )

    if style == "cluttered":
        for _ in range(40):
            x, y = rng.uniform(0, SIZE[0]), rng.uniform(0, SIZE[1])
            side = rng.uniform(10, 34)
            grey = rng.randint(60, 130)
            draw.rectangle((x, y, x + side, y + side), fill=(grey, grey, grey))
    x, y = centre(goal)
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=(230, 40, 40))
    x, y = centre(player)
    draw.rectangle((x - radius, y - radius, x + radius, y + radius), fill=(255, 255, 255))
    return picture


def evaluate(ask: Ask, made: list[Frame]) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Accuracy per level, question and style, plus the commonest answer's share."""
    rows: list[dict[str, str]] = []
    for name, picture, truth in made:
        for level, (state, asked) in LEVELS.items():
            for question, answer in ask(state, asked, picture).items():
                row = {"frame": name, "level": level, "question": question}
                rows.append(row | {"answer": answer, "truth": truth[question]})
    summary: dict[str, Any] = {}
    for level, (_, asked) in LEVELS.items():
        for question in asked:
            picked = [r for r in rows if r["level"] == level and r["question"] == question]
            top, count = Counter(r["answer"] for r in picked).most_common(1)[0]
            result: dict[str, Any] = {"top_answer": top, "top_share": count / len(picked)}
            for style in STYLES:
                of_style = [r for r in picked if r["frame"].startswith(style)]
                result[style] = sum(r["answer"] == r["truth"] for r in of_style) / len(of_style)
            summary[f"{level}.{question}"] = result
    return summary, rows


def first_option(reply: str, options: list[str]) -> str:
    """The option named earliest in a free-text reply; longer names win ties."""
    text = reply.lower()
    found = [(text.find(o), -len(o), o) for o in options if o in text]
    return min(found)[2] if found else "none"


def load_decision_model(name: str) -> Ask:
    import player_study

    ask = player_study.load_reflex() if name == "reflex" else player_study.load_d1()

    def chosen(state: str, asked: Questions, image: Image.Image) -> dict[str, str]:
        return {q: str(a["choice"]) for q, a in ask(state, asked, image).items()}

    return chosen


def load_teacher() -> Ask:
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    processor = AutoProcessor.from_pretrained(TEACHER)
    model = AutoModelForImageTextToText.from_pretrained(TEACHER, dtype=torch.bfloat16)
    model = model.to("cuda").eval()

    def reply(prompt: str, image: Image.Image) -> str:
        content = [{"type": "image", "image": image}, {"type": "text", "text": prompt}]
        inputs = processor.apply_chat_template(
            [{"role": "user", "content": content}],
            add_generation_prompt=True,
            enable_thinking=False,
            tokenize=True,
            return_dict=True,
            return_tensors="pt",
        ).to(model.device)
        with torch.inference_mode():
            output = model.generate(**inputs, max_new_tokens=12, do_sample=False)
        new = output[0][inputs["input_ids"].shape[1] :]
        return processor.tokenizer.decode(new, skip_special_tokens=True)

    def ask(state: str, asked: Questions, image: Image.Image) -> dict[str, str]:
        answers = {}
        for name, question in asked.items():
            options = list(question["criteria"])
            prompt = (
                f"{state} {question['instructions']} "
                f"Answer with exactly one of: {', '.join(options)}."
            )
            answers[name] = first_option(reply(prompt, image), options)
        return answers

    return ask


def run(name: str, output: Path) -> None:
    ask = load_teacher() if name == "teacher" else load_decision_model(name)
    summary, rows = evaluate(ask, frames())
    (output / f"{name}.json").write_text(json.dumps({"summary": summary, "rows": rows}))
    print("SUMMARY", name, json.dumps(summary), flush=True)


KERNEL = {
    "id": "cbarkinozer/gga-spatial-probe",
    "title": "GGA Spatial Probe",
    "code_file": "kernel.py",
    "language": "python",
    "kernel_type": "script",
    "is_private": True,
    "enable_gpu": True,
    "enable_tpu": False,
    "enable_internet": True,
    "dataset_sources": [],
    "kernel_sources": [],
    "competition_sources": [],
}
MODULES = ("spatial_probe", "locate_probe", "player_study", "decision_player", "snap", "steering_player", "heldout", "explorer", "public_games", "study")
TEMPLATE = """# Generated by spatial_probe.py build; edit the source modules instead.
import base64
from pathlib import Path
import subprocess
import sys

FILES = {files}
root = Path("/kaggle/working/src")
root.mkdir(parents=True, exist_ok=True)
for name, data in FILES.items():
    (root / name).write_bytes(base64.b64decode(data))


def pip(*args):
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", *args], check=True)


pip("transformers==5.19.0", "flash-linear-attention==0.6.2", "bitsandbytes", "peft", "trl", "tyro")
pip("--no-deps", "unsloth", "unsloth_zoo")
for model in {models}:
    done = subprocess.run([sys.executable, str(root / "spatial_probe.py"), "run", model,
                           "--output", "/kaggle/working"])
    print("EXIT", model, done.returncode, flush=True)
"""


def build(output: Path) -> None:
    here = Path(__file__).resolve().parent
    encoded = {
        f"{n}.py": base64.b64encode((here / f"{n}.py").read_bytes()).decode("ascii")
        for n in MODULES
    }
    output.mkdir(parents=True, exist_ok=True)
    script = TEMPLATE.replace("{files}", json.dumps(encoded, indent=1))
    (output / "kernel.py").write_text(script.replace("{models}", repr(MODELS)))
    (output / "kernel-metadata.json").write_text(json.dumps(KERNEL, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    runner = commands.add_parser("run")
    runner.add_argument("model", choices=MODELS)
    runner.add_argument("--output", type=Path, required=True)
    commands.add_parser("build").add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "build":
        build(args.output)
    else:
        run(args.model, args.output)


if __name__ == "__main__":
    sys.exit(main())
