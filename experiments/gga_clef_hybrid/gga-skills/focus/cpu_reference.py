"""Run the new visual-controller ablation on CPU with official GGA timing."""
import argparse
import io
import json
import os
from pathlib import Path
import sys
import time

from study import install_public_score_reader
from visual_controller import LineController


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--minutes", type=float, default=1)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--seed-start", type=int, default=0)
    parser.add_argument("--planner", choices=("greedy", "horizon"), default="greedy")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(args.harness))
    os.environ["GGA_HEADLESS"] = "1"
    os.environ.pop("GGA_BASELINE_SEED", None)
    install_public_score_reader(args.output / "reader-helper")
    from PIL import Image
    from gga import browser
    from gga.game import Game
    from gga.protocol import EpisodeEnded

    # Keep rendering on software too; the user's local GPU is occupied.
    browser.CHROMIUM_ARGS.append("--use-angle=swiftshader")

    results = []
    for repetition in range(args.seed_start, args.seed_start+args.repeats):
        os.environ["GGA_SEED"] = str(repetition)
        game = Game("off_line")
        controller = LineController(planner=args.planner)
        folder = args.output / f"repeat-{repetition}"
        folder.mkdir(exist_ok=True)
        count = 0
        error = None
        try:
            game.initialize({"minutes": args.minutes, "wall_s": args.minutes*60+240})
            with (folder / "actions.jsonl").open("w") as log:
                while not game.is_terminal():
                    try:
                        obs = game.get_observation()
                    except EpisodeEnded:
                        break
                    if game.is_terminal():
                        break
                    frame = Image.open(io.BytesIO(obs.image)).convert("RGB")
                    start = time.monotonic()
                    action, diagnostics = controller.act(frame, obs.elapsed_s)
                    latency = time.monotonic()-start
                    result = game.handle_tool("sequence", action)
                    log.write(json.dumps({"t": obs.elapsed_s, "action": action, "result": result,
                                          "latency_s": latency, "vision": diagnostics})+"\n")
                    log.flush()
                    if count % 50 == 0:
                        frame.save(folder / f"frame-{count:05d}.jpg")
                        print("REFERENCE_PROGRESS", repetition, obs.elapsed_s, diagnostics, flush=True)
                    count += 1
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
        finally:
            game.stop()
        result = {"repeat": repetition, "minutes": args.minutes, "policy": "new image-only CV reference",
                  "planner": args.planner, "normalized_score": game.get_score(), "raw_score": game.best_value,
                  "decisions": count, "error": error, "driver_error": game.driver_error,
                  "render_stats": game.render_stats, "score_source": "participant public proxy"}
        (folder / "result.json").write_text(json.dumps(result, indent=2))
        results.append(result)
        (args.output / "results.json").write_text(json.dumps(results, indent=2))
        print("REFERENCE_RESULT", json.dumps(result), flush=True)
        if error or game.driver_error or result["normalized_score"] is None:
            raise RuntimeError("Invalid CPU reference episode; inspect result")


if __name__ == "__main__":
    main()
