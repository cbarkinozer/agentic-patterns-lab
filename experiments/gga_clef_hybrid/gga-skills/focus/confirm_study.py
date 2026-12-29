"""Confirm the selected code controllers on a Kaggle CPU, three full runs per game.

Every game uses the notebook's solver; `main("off_line", line=True)` runs the image-only
horizon controller instead (the first confirmation, kernel version 1).
No model is loaded. Scores are the participant proxies of `public_games`.
"""

import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import public_games

MINUTES = 10
SEEDS = (0, 1, 2)


def setup():
    """Install the competition kit's browser and return the harness directory."""
    root = Path("/kaggle/input")
    harness = next(root.rglob("gga/protocol.py")).parents[1]
    kit = next(root.rglob("kit/wheels")).parent
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "--no-index", "--find-links",
         str(kit / "wheels"), "playwright"],
        check=True,
    )
    shutil.copytree(kit / "browsers", "/tmp/browsers", dirs_exist_ok=True)
    subprocess.run(["chmod", "-R", "+x", "/tmp/browsers"], check=True)
    subprocess.run(
        ["dpkg", "-i", *map(str, sorted((kit / "debs").glob("*.deb")))],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    subprocess.Popen(
        ["Xvfb", ":99", "-screen", "0", "1920x1080x24"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    os.environ.update(GGA_ROOT=str(harness), DISPLAY=":99", PLAYWRIGHT_BROWSERS_PATH="/tmp/browsers")
    os.environ.pop("GGA_BASELINE_SEED", None)
    sys.path.insert(0, str(harness))
    return harness


def line_actor():
    """A fresh Off Line controller as a `public_games.episode` actor."""
    from PIL import Image
    from visual_controller import LineController

    controller = LineController(planner="horizon")

    def act(game, obs):
        frame = Image.open(io.BytesIO(obs.image)).convert("RGB")
        return "sequence", controller.act(frame, obs.elapsed_s)[0]

    return act


def main(game, line=False):
    from study import install_public_score_reader

    setup()
    output = Path("/kaggle/working/confirm") / game
    output.mkdir(parents=True, exist_ok=True)
    install_public_score_reader(output / "reader-helper")
    public_games.install_readers()
    results = []
    for seed in SEEDS:
        folder = output / f"seed-{seed}"
        folder.mkdir(exist_ok=True)
        if line:
            result = public_games.episode(game, "idle", seed, MINUTES, folder, line_actor())
            result["policy"] = "line-horizon"
        else:
            result = public_games.episode(game, "original", seed, MINUTES, folder)
        results.append(result)
        (output / "results.json").write_text(json.dumps(results, indent=2))
        print("RESULT", json.dumps(result), flush=True)
