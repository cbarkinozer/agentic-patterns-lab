"""Image-only d1 actor study using the official, continuously running GGA game.

Scores are evaluator-only. No inherited solver, DOM observations, or game state
is supplied to the actor. Run this script on Kaggle, never on the local GPU.
"""
import base64
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

SCORE_PATH = "Racing/off-line/web_build/src/js/script.js"
SCORE_SHA256 = "9a5bdb2ef5087c8f4d6561299d996147952642ac4634053018e41733282cce30"
SCREEN_MODES = ("joint", "exclusive")
SCORE_JS = """
if (typeof score !== 'number' || !Number.isFinite(score) || typeof gameScene === 'undefined')
  return {state:'unavailable',value:null,reason:'game not ready'};
const state = gameScene.visible ? (player.inner.height <= 0 ? 'terminal' : 'playing') : 'menu';
return {state, value:Math.floor(score/10)};
"""


def install_public_score_reader(helper_root=None):
    """Evaluator-only metric hook; this is our public proxy, not the withheld verifier."""
    import gga.readers
    from gga.state import Hook, Reader, reader_js

    if "off_line" in gga.readers.READERS:
        raise RuntimeError("Expected withheld reader; refusing to replace an official verifier")
    # The dataset withholds this helper alongside all score readers. The public
    # game has no pause suppression supplied here: preserve its ordinary timing.
    helper = Path(helper_root or "/kaggle/working/public-score-readers")
    helper.mkdir(exist_ok=True)
    (helper / "pause.py").write_text("def without_pause(reader):\n    return reader\n\n"
                                    "def pause_input_script(game_id):\n    return ''\n")
    gga.readers.__path__.append(str(helper))
    gga.readers.READERS["off_line"] = Reader(
        game="off_line", hooks=(Hook(path=SCORE_PATH, sha256=SCORE_SHA256, append=reader_js(SCORE_JS)),),
        note="Participant-created public score proxy; screenshot-only actor; unchanged game mechanics")


def questions(action_mode="joint"):
    result = {
        "horizontal": {"type": "choice", "instructions": "Choose horizontal steering for the next 200ms.",
                       "criteria": {"left": "Hold ArrowLeft", "neutral": "Release horizontal arrows",
                                    "right": "Hold ArrowRight"}},
        "vertical": {"type": "choice", "instructions": "Choose vertical steering for the next 200ms.",
                     "criteria": {"up": "Hold ArrowUp", "neutral": "Release vertical arrows",
                                  "down": "Hold ArrowDown"}},
        "restart": {"type": "noul", "instructions": "Is the game waiting for Space to start or restart after death?"},
    }
    if action_mode in {"exclusive", "semantic"}:
        result.pop("horizontal")
        result.pop("vertical")
        result["movement"] = {"type": "choice", "instructions": "Choose the best immediate movement to survive and score.",
                              "criteria": {"neutral": "Remain at current position",
                                           "left": "Move left", "right": "Move right",
                                           "up": "Move up", "down": "Move down"}}
    if action_mode == "semantic":
        result["movement"]["instructions"] = (
            "Read the NEWEST screenshot. Identify the large player square and vertical line. "
            "Select the action whose described situation matches what you can see. "
            "Prioritize remaining on the line, then avoiding imminent orange contact.")
        result["movement"]["criteria"] = {
            "neutral": "Release arrows. Player already overlaps the vertical line and no orange square threatens it immediately.",
            "left": "ArrowLeft decreases screen x. Correct when player is RIGHT of the line; also evades an orange threat to its right.",
            "right": "ArrowRight increases screen x. Correct when player is LEFT of the line; also evades an orange threat to its left.",
            "up": "ArrowUp decreases screen y. Move toward the top to intercept a healing blue square or change obstacle timing while on the line.",
            "down": "ArrowDown increases screen y. Move toward the bottom to delay an approaching orange square while staying on the line.",
        }
        result["restart"]["instructions"] = (
            "Does the NEWEST screenshot visibly show the start menu with 'press space to start'? "
            "Answer no during active gameplay, even if previous actions contain Space.")
    return result


def decode_answers(answers):
    keys = []
    axes = {"horizontal": {"left": "ArrowLeft", "right": "ArrowRight"},
            "vertical": {"up": "ArrowUp", "down": "ArrowDown"}}
    if "movement" in answers:
        axes = {"movement": {"left": "ArrowLeft", "right": "ArrowRight",
                             "up": "ArrowUp", "down": "ArrowDown"}}
    for axis, mapping in axes.items():
        value = answers[axis]["choice"]
        if value not in {*mapping, "neutral"}:
            raise ValueError(f"Unexpected {axis} choice: {value}")
        if value in mapping:
            keys.append(mapping[value])
    restart = float(answers["restart"]["noul"]) > 0.5
    steps = []
    if restart:
        # Space is an event, not continuous movement. Release it before the
        # next decision can replace this program, or a death may leave it held.
        steps.append({"keys": [*keys, "Space"], "duration_frames": 1})
    steps.append({"keys": keys, "duration_frames": 3 if restart else 4})
    # Explicit release bounds stale inputs even if subsequent inference fails.
    return {"steps": [*steps, {"keys": [], "duration_frames": 0}]}


def setup():
    if not Path("/kaggle/input").exists():
        raise RuntimeError("GPU inference is authorized on Kaggle only")
    root = Path("/kaggle/input")
    harness = next(root.rglob("gga/protocol.py")).parents[1]
    kit = next(root.rglob("kit/wheels")).parent
    cache = next(root.rglob("actor-cache-manifest.json")).parent
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-index", "--find-links",
                    str(kit / "wheels"), "playwright"], check=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-index", "--find-links",
                    str(cache / "actor-wheels"), "transformers==5.19.0", "accelerate==1.16.0",
                    "safetensors", "Pillow"], check=True)
    shutil.copytree(kit / "browsers", "/tmp/browsers", dirs_exist_ok=True)
    subprocess.run(["chmod", "-R", "+x", "/tmp/browsers"], check=True)
    subprocess.run(["dpkg", "-i", *map(str, sorted((kit / "debs").glob("*.deb")))], check=True,
                   stdout=subprocess.DEVNULL)
    subprocess.Popen(["Xvfb", ":99", "-screen", "0", "1920x1080x24"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.environ.update(GGA_ROOT=str(harness), DISPLAY=":99", PLAYWRIGHT_BROWSERS_PATH="/tmp/browsers",
                      HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
    os.environ.pop("GGA_BASELINE_SEED", None)
    sys.path.insert(0, str(harness))
    install_public_score_reader()
    return cache


def episode(model, repetition, minutes, output, action_mode="joint"):
    import torch
    from PIL import Image
    from gga.game import Game
    from gga.protocol import EpisodeEnded, validate

    os.environ["GGA_SEED"] = str(repetition)
    game = Game("off_line")
    latencies = []
    refusals = 0
    failures = 0
    error = None
    elapsed = 0.0
    count = 0
    began = time.monotonic()
    previous = None
    folder = output / f"repeat-{repetition}"
    folder.mkdir(exist_ok=True)
    try:
        game.initialize({"minutes": minutes, "wall_s": minutes * 60 + 240})
        with (folder / "actions.jsonl").open("w") as log:
            while not game.is_terminal():
                try:
                    obs = game.get_observation()
                except EpisodeEnded:
                    break
                if game.is_terminal():
                    break
                elapsed = obs.elapsed_s
                frame = Image.open(io.BytesIO(obs.image)).convert("RGB")
                state = {"description": obs.info.get("description"), "controls": obs.info.get("controls"),
                         "instruction": "Follow the green line, avoid orange obstacles, collect blue healing squares. "
                                        "The game continues while you decide. Steer using both axes when needed.",
                         "elapsed_s": elapsed, "held": obs.held,
                         "previous_action": obs.last_action}
                if action_mode in {"exclusive", "semantic"}:
                    state["instruction"] = (
                        "Off Line accepts one movement axis at a time. The large blue/black square is the player; "
                        "its black portion is missing health. Stay overlapping the stationary vertical line to score. "
                        "Orange squares fall down: evade briefly, then return to the line. Small blue squares heal. "
                        "Up/down movement can time obstacle crossings while staying on the line. "
                        "Images are oldest then newest. Space starts/restarts only from the menu.")
                media = [previous, frame] if previous is not None else [frame]
                start = time.monotonic()
                with torch.inference_mode():
                    reply = model.system_one(state, questions(action_mode), media=media)
                torch.cuda.synchronize()
                latency = time.monotonic() - start
                latencies.append(latency)
                try:
                    params = decode_answers(reply["answers"])
                    validate("sequence", params, obs.info["width"], obs.info["height"])
                except (KeyError, TypeError, ValueError) as exc:
                    failures += 1
                    raise ValueError("Invalid decision output") from exc
                result = game.handle_tool("sequence", params)
                refusals += int(not result.get("ok", False))
                record = {"t": elapsed, "latency_s": latency, "action": params,
                          "answers": reply["answers"], "result": result, "last_action": obs.last_action}
                log.write(json.dumps(record) + "\n")
                log.flush()
                if count % 100 == 0:
                    frame.save(folder / f"frame-{count:05d}.jpg")
                    print("EPISODE_PROGRESS", repetition, elapsed, latency, flush=True)
                    print("FRAME_SAMPLE", json.dumps({"repeat": repetition, "t": elapsed,
                          "jpeg": base64.b64encode(obs.image).decode("ascii")}), flush=True)
                previous = frame
                count += 1
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        print("EPISODE_ERROR", error, flush=True)
    finally:
        game.stop()
    ordered = sorted(latencies)
    result = {"repeat": repetition, "model": "d1-2b", "minutes": minutes, "action_mode": action_mode,
              "normalized_score": game.get_score(), "raw_score": game.best_value,
              "target_raw": 547, "decisions": count, "invalid_outputs": failures,
              "refusals": refusals, "error": error, "driver_error": game.driver_error,
              "last_observed_game_s": elapsed, "wall_s": time.monotonic() - began,
              "latency_p50_s": ordered[len(ordered)//2] if ordered else None,
              "latency_p95_s": ordered[min(len(ordered)-1, int(len(ordered)*.95))] if ordered else None,
              "render_stats": game.render_stats, "score_source": "participant public proxy; official readers withheld",
              "score_hook_sha256": SCORE_SHA256,
              "course": "official fixed course; repeats are not unseen courses"}
    (folder / "result.json").write_text(json.dumps(result, indent=2))
    print("EPISODE_RESULT", json.dumps(result), flush=True)
    if error or game.driver_error or not count or result["normalized_score"] is None:
        raise RuntimeError("Episode invalid; inspect saved result")
    return result


def main():
    cache = setup()
    import torch
    from PIL import Image
    from transformers import AutoModel

    if not torch.cuda.is_available():
        raise RuntimeError("Kaggle CUDA GPU is required")
    output = Path("/kaggle/working/offline-study")
    output.mkdir(exist_ok=True)
    manifest = json.loads((cache / "actor-cache-manifest.json").read_text())
    assert manifest["d1-2b"]["revision"] == "8d1a2371d74692795ed438fef5c425f2978c80f0"
    started = time.monotonic()
    model = AutoModel.from_pretrained(cache / "d1-2b", trust_remote_code=True,
                                     dtype=torch.bfloat16).to("cuda").eval()
    with torch.inference_mode():
        warm = model.system_one("Warmup: choose neutral steering; no game running.", questions(),
                                media=[Image.new("RGB", (640, 640))])
    decode_answers(warm["answers"])
    print("MODEL_READY", time.monotonic() - started, flush=True)
    results = []
    # Matched short screening first. Neither arm changes weights or reads scores.
    for mode in SCREEN_MODES:
        arm = output / mode
        arm.mkdir(exist_ok=True)
        results.append(episode(model, 0, 1, arm, mode))
        (output / "results.json").write_text(json.dumps(results, indent=2))
    winner = max(results, key=lambda row: row["normalized_score"])
    if winner["normalized_score"] < .25:
        print("SCREEN_STOP", "Neither pilot clears 0.25; diagnose before long repeats", flush=True)
        return
    mode = winner["action_mode"]
    for repetition in (1, 2, 3):
        results.append(episode(model, repetition, 10, output / mode, mode))
        (output / "results.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
