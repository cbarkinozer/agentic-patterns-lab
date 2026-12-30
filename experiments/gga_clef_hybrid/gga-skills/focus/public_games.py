"""Scored episodes for all four public games under official GGA timing.

Callers may pass an `actor(game, obs)` to `episode`; it plays after the same
start input as `idle`. CPU policies: `original` runs the scripted solver from the supplied 0.429 notebook,
loaded from the notebook at runtime; `idle` only starts the game. Actors see
screenshots. `explorer` and `random` (explorer.py) are game-agnostic and also
choose the start input. Scores are evaluator-only participant proxies, never the withheld
official verifiers:

- Off Line, Asteroid Capitalist, Blarglike: a hash-pinned JavaScript reader.
- Cavebots (compiled WASM): game seconds from the first battle frame to the
  first results frame, read from screenshots at decision resolution.
"""

import argparse
import importlib
import io
import json
import os
from pathlib import Path
import sys
import time

GAMES = ("asteroid_capitalist", "blarglike", "cavebots", "off_line")
GENERIC = ("explorer", "random")
NOTEBOOK = Path(__file__).resolve().parents[2] / "gga-agent-0-429.ipynb"
CELL_PREFIX = "%%writefile /kaggle/working/solvers/"

# game: (bundle path, pinned sha256, exact anchor, replacement, reader body)
READERS = {
    "asteroid_capitalist": (
        "Action/asteroid-capitalist/web_build/dist/app.js",
        "9e2953a511d63e12c5d0171b58750d8dce6f6f8660d184d558fbcfb80057fefb",
        "var x={score:0};",
        "var x={score:0};globalThis.__ggaProxy=x;",
        "const p=globalThis.__ggaProxy; if(!p) return {state:'loading',value:0};"
        " return {state:'playing',value:p.score};",
    ),
    "blarglike": (
        "Adventure/blarglike/web_build/html5game/Blarglike.js",
        "99b7a2a6ed3fca7d63fd2b5b0fc235f1ffc8fa9362e118f80bc230706bd15a17",
        None,
        None,
        "if(typeof global!=='object' || typeof global.gmlplayer_score!=='number')"
        " return {state:'loading',value:0};"
        " return {state:'playing',value:global.gmlplayer_score};",
    ),
}


def solver_sources(notebook=NOTEBOOK):
    """Module name -> source for every solver cell of the supplied notebook."""
    sources = {}
    for cell in json.loads(Path(notebook).read_text())["cells"]:
        text = "".join(cell["source"])
        if text.startswith(CELL_PREFIX):
            header, body = text.split("\n", 1)
            sources[header[len(CELL_PREFIX) :].removesuffix(".py")] = body
    return sources


def survival_seconds(frames):
    """Longest battle in [(game_seconds, scene)]; an unfinished one counts to its last frame."""
    best, start, last = 0.0, None, 0.0
    for seconds, scene in frames:
        if scene == "battle":
            start = seconds if start is None else start
            last = seconds
        elif scene == "results" and start is not None:
            best = max(best, seconds - start)
            start = None
    return max(best, last - start) if start is not None else best


def idle_start(game):
    """The single (tool, params) that leaves the title screen."""
    if game == "asteroid_capitalist":
        return "click", {"x": 800, "y": 625}
    if game == "cavebots":
        return "click", {"x": 800, "y": 335}
    return "press_key", {"key": "Space"}


def install_readers():
    """Add participant score proxies; refuse to replace an official verifier."""
    import gga.readers
    from gga.state import Hook, Reader, reader_js

    for game, (path, digest, anchor, replacement, body) in READERS.items():
        if game in gga.readers.READERS:
            raise RuntimeError(f"official reader present for {game}")
        hook = Hook(
            path=path,
            sha256=digest,
            replace=() if anchor is None else ((anchor, replacement),),
            append=reader_js(body),
        )
        gga.readers.READERS[game] = Reader(game=game, hooks=(hook,), note="participant proxy")


def episode(game_id, policy, seed, minutes, folder, actor=None, generic=None, wall_s=None):
    from gga import browser
    from gga.game import Game
    from gga.protocol import EpisodeEnded
    import numpy as np
    from PIL import Image

    os.environ["GGA_SEED"] = str(seed)
    game = Game(game_id)
    solver = None
    if policy == "original":
        solver = importlib.import_module(f"solvers.{game_id}").Solver()
        if hasattr(solver, "reset_game"):
            solver.reset_game()
    cavebots = importlib.import_module("solvers.cavebots").Solver
    if generic is None and policy in GENERIC:
        explorer = importlib.import_module("explorer")
        player = explorer.Explorer if policy == "explorer" else explorer.RandomPlayer
        generic = player(seed)
    count, errors, scenes, latencies = 0, [], [], []
    error = None
    next_frame = 0.0
    try:
        game.initialize({"minutes": minutes, "wall_s": wall_s or minutes * 240 + 300})
        tools = game.tools()
        with (folder / "actions.jsonl").open("w") as log:
            while not game.is_terminal():
                try:
                    obs = game.get_observation()
                except EpisodeEnded:
                    break
                if game.is_terminal():
                    break
                if game_id == "cavebots":
                    pixels = np.asarray(Image.open(io.BytesIO(obs.image)).convert("RGB"))
                    scenes.append((obs.elapsed_s, cavebots.detect_scene(pixels)))
                if obs.elapsed_s >= next_frame:
                    (folder / f"frame-{int(obs.elapsed_s):04d}.jpg").write_bytes(obs.image)
                    next_frame += max(5.0, minutes * 3)
                start = time.monotonic()
                if generic is not None:  # no game-specific start click
                    tool, params = generic.step(obs.image, obs.info)
                elif actor is not None and count > 0:
                    tool, params = actor(game, obs)
                elif solver is None:
                    tool, params = idle_start(game_id) if count == 0 else ("skip", {})
                else:
                    try:
                        action = solver.step(obs, tools)
                        tool, params = action.tool, action.params
                    except Exception as exc:  # the notebook dispatcher also skips
                        errors.append(f"{type(exc).__name__}: {exc}")
                        tool, params = "skip", {}
                latencies.append(time.monotonic() - start)
                result = game.handle_tool(tool, params)
                log.write(
                    json.dumps(
                        {"t": obs.elapsed_s, "tool": tool, "params": params, "result": result}
                    )
                    + "\n"
                )
                count += 1
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    finally:
        game.stop()
    raw = game.best_value
    normalized = game.get_score()
    source = "participant JavaScript proxy"
    if game_id == "cavebots":
        raw = survival_seconds(scenes)
        normalized = min(raw / game.spec.scoring["reference"], 1.0)
        source = "participant screenshot timer"
    elif game_id == "off_line":
        source = "participant public proxy"
    ordered = sorted(latencies)
    return {
        "game": game_id,
        "policy": policy,
        "seed": seed,
        "minutes": minutes,
        "raw_score": raw,
        "normalized_score": normalized,
        "decisions": count,
        "solver_errors": len(errors),
        "first_solver_error": errors[0] if errors else None,
        "error": error,
        "driver_error": game.driver_error,
        "latency_p50_s": ordered[len(ordered) // 2] if ordered else None,
        "render_stats": game.render_stats,
        "score_source": source,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--game", choices=GAMES, required=True)
    parser.add_argument("--policy", choices=("original", "idle", *GENERIC), default="original")
    parser.add_argument("--minutes", type=float, default=1)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0])
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    package = args.output / "solver-source" / "solvers"
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text("")
    for name, source in solver_sources().items():
        if name != "__init__":
            (package / f"{name}.py").write_text(source)
    sys.path[:0] = [str(args.harness), str(package.parent)]
    os.environ["GGA_HEADLESS"] = "1"
    os.environ.pop("GGA_BASELINE_SEED", None)

    from gga import browser

    from study import install_public_score_reader

    # Software rendering: the local GPU belongs to another workload.
    browser.CHROMIUM_ARGS.append("--use-angle=swiftshader")
    install_public_score_reader(args.output / "reader-helper")
    install_readers()

    results = []
    for seed in args.seeds:
        folder = args.output / f"seed-{seed}"
        folder.mkdir(exist_ok=True)
        result = episode(args.game, args.policy, seed, args.minutes, folder)
        (folder / "result.json").write_text(json.dumps(result, indent=2))
        results.append(result)
        (args.output / "results.json").write_text(json.dumps(results, indent=2))
        print("RESULT", json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
