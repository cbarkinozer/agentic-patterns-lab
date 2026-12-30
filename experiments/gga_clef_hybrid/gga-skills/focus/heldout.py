"""Held-out games the players were never written or tuned for.

Four small original games with different mechanics, added after the steering
player was frozen (commit 1002df4). Do not change a player to fit them: a result
here is only worth something while that holds.

  python heldout.py --harness DIR --output DIR --policy explorer --seeds 0 1 2

`install` adds them to a copy of the GGA harness, so they run like the public games.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

import public_games

HERE = Path(__file__).resolve().parent
PAGE = (
    "<!doctype html><meta charset=utf-8><body style='margin:0'>"
    "<canvas id=c width=800 height=600></canvas><script src=game.js></script></body>"
)
# id -> (title, description, controls), written the way the public briefs are
GAMES: dict[str, tuple[str, str, str]] = {
    "gem_run": (
        "Gem Run",
        "Collect the yellow gems while red hunters chase you. Score is the gems collected.",
        "Press Space to start, and again after being caught. Move with the arrow keys.",
    ),
    "balloon_pop": (
        "Balloon Pop",
        "Pop balloons before they float away; five misses end the run. Score is balloons popped.",
        "Click START, then click the balloons with the mouse.",
    ),
    "rock_rain": (
        "Rock Rain",
        "Dodge the falling rocks. Score is the seconds survived in one run.",
        "Press Enter to begin. Use the left and right arrow keys.",
    ),
    "step_maze": (
        "Step Maze",
        "A turn-based grid: walk around the walls to the exit. Score is the exits reached.",
        "Press any key to begin; use the arrow keys for one grid step per press.",
    ),
}
# Set 2, added after steering v2 was frozen (commit 702c0a0): the results on set 1
# prompted v2's changes, so set 1 is a development set for it.
SET2: dict[str, tuple[str, str, str]] = {
    "fish_feast": (
        "Fish Feast",
        "Eat the small fish and keep away from the big one. Score is the fish eaten.",
        "Press Space to start, and again after being eaten. Swim with WASD.",
    ),
    "mole_patch": (
        "Mole Patch",
        "Hit the mole before it hides; six misses end the run. Score is moles hit.",
        "Click PLAY, then click the mole with the mouse.",
    ),
    "apple_catch": (
        "Apple Catch",
        "Catch the falling apples and let the bombs drop. Score is apples caught.",
        "Press Enter to play. Use the left and right arrow keys.",
    ),
    "star_floor": (
        "Star Floor",
        "A turn-based floor: step onto the stars and stay off the lava. Score is stars taken.",
        "Press any key to begin; use WASD for one tile per press.",
    ),
}
ALL = GAMES | SET2
# what a person watching would name, for the human-teacher diagnostic only
HUMAN_NAMES = {
    "gem_run": "you: the white square\ngoal: the yellow diamond\navoid: a red circle",
    "balloon_pop": "goal: a balloon",
    "rock_rain": "you: the blue square\navoid: the lowest grey rock",
    "step_maze": "you: the orange circle\ngoal: the light blue square",
    "fish_feast": "you: the yellow fish\ngoal: a small green fish\navoid: the big purple fish",
    "mole_patch": "goal: the brown mole",
    "apple_catch": "you: the brown basket\ngoal: a red apple\navoid: a black bomb",
    "star_floor": "you: the white circle\ngoal: the yellow star\navoid: a red square",
}
READER = (
    "const h=globalThis.__h; if(!h) return {state:'loading',value:0};"
    " return {state:h.state,value:h.score};"
)


def install(harness: Path, output: Path) -> Path:
    """A copy of the harness whose game list holds only the held-out games."""
    root = output / "heldout-harness"
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(harness / "gga", root / "gga")
    rows = {}
    for game_id, (title, description, controls) in ALL.items():
        folder = root / "assets" / game_id
        folder.mkdir(parents=True)
        (folder / "index.html").write_text(PAGE)
        shutil.copy(HERE / "heldout_games" / f"{game_id}.js", folder / "game.js")
        rows[game_id] = {
            "title": title,
            "genre": "Held out",
            "description": description,
            "controls": controls,
            "entry": f"{game_id}/index.html",
            "published": True,
            "scoring": {"metric": "points", "direction": "maximize", "reference": 100},
        }
    listing = {"default_viewport": [800, 600], "default_minutes": 3, "games": rows}
    (root / "games.json").write_text(json.dumps(listing, indent=1))
    return root


def register_readers(root: Path) -> None:
    import gga.readers
    from gga.state import Hook, Reader, reader_js

    for game_id in ALL:
        path = f"{game_id}/game.js"
        digest = hashlib.sha256((root / "assets" / path).read_bytes()).hexdigest()
        hook = Hook(path=path, sha256=digest, append=reader_js(READER))
        gga.readers.READERS[game_id] = Reader(game=game_id, hooks=(hook,), note="held out")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--policy", choices=("explorer", "random"), required=True)
    parser.add_argument("--games", nargs="+", choices=ALL, default=list(SET2))
    parser.add_argument("--minutes", type=float, default=3)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0])
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    root = install(args.harness, args.output)
    package = args.output / "solver-source" / "solvers"
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text("")
    # episode() imports the Cavebots detector whatever the game
    (package / "cavebots.py").write_text(public_games.solver_sources()["cavebots"])
    sys.path[:0] = [str(root), str(package.parent)]
    os.environ["GGA_HEADLESS"] = "1"
    os.environ.pop("GGA_BASELINE_SEED", None)
    from gga import browser

    browser.CHROMIUM_ARGS.append("--use-angle=swiftshader")
    import study

    # the dataset ships without the pause helper the browser imports
    study.install_public_score_reader(args.output / "reader-helper")
    register_readers(root)
    results = []
    for game_id in args.games:
        for seed in args.seeds:
            folder = args.output / f"{game_id}-{args.policy}-s{seed}"
            folder.mkdir(exist_ok=True)
            result = public_games.episode(game_id, args.policy, seed, args.minutes, folder)
            (folder / "result.json").write_text(json.dumps(result, indent=2))
            results.append(result)
            (args.output / "results.json").write_text(json.dumps(results, indent=2))
            print("RESULT", json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
