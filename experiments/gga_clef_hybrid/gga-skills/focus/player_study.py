"""In-game comparison: heuristic explorer against decision-model players.

Every arm shares the explorer's skills; only the in-play choices differ. Runs on
a Kaggle GPU (model arms) from the single file build_player_study.py packs.
The harness runs in lockstep, so a slow model loses no game time: scores
compare decision quality, not reaction speed.
"""

import argparse
import asyncio
import base64
import io
import json
import os
from pathlib import Path
import sys
import time

from PIL import Image

from decision_player import Advise, Ask, DecisionPlayer, Record, questions
from explorer import Explorer, profile
import heldout
import locate_probe
import public_games
from steering_player import Find, SteeringPlayer
import study

D1_REVISION = "8d1a2371d74692795ed438fef5c425f2978c80f0"
# "-steer" arms: the model only locates what a teacher names. "human" names are
# written per game by a person: a diagnostic ceiling, not a general player.
ARMS = ("explorer", "reflex", "d1", "reflex-hint", "d1-hint", "d1-steer", "d1-steer-human")
NAMER = (
    "Look at this game screen. Name three things by how they look (colour and shape), "
    "as they appear now. Reply with exactly three lines:\n"
    "you: what the player controls\ngoal: what to move to or click\n"
    "avoid: what to keep away from or shoot\n"
    "The three must be different things. Write none when there is no such thing."
)
TEACHER = "Qwen/Qwen3.5-4B"
COACH = (
    "You coach a fast player who sees the same screen but cannot plan. In at most two "
    "short sentences say which object it controls, what to do next and what to avoid. "
    "Use screen directions."
)
WALL_S = 3600
FIND = "zoom"  # how the steering arms locate a named thing: see locate_probe
PAUSED_WALL_S = 4 * 3600  # waiting for a model is not game time


def load_reflex() -> Ask:
    from huggingface_hub import snapshot_download
    from unsloth import FastDecisionModel

    folder = snapshot_download("cbarkinozer/Reflex-1", allow_patterns=["adapter/*"])
    model, processor = FastDecisionModel.from_pretrained(
        model_name=str(Path(folder) / "adapter"), load_in_4bit=True
    )
    FastDecisionModel.for_inference(model)

    def ask(state, asked, image):
        return FastDecisionModel.predict(model, processor, state, asked, images=[image])

    return ask


def load_d1() -> Ask:
    import torch
    from transformers import AutoModel

    model = AutoModel.from_pretrained(
        # T4 has no native bfloat16: float16 ran 5x faster and located as well
        "LiquidAI/d1-2B", revision=D1_REVISION, trust_remote_code=True, dtype=torch.float16
    )
    model = model.to("cuda").eval()

    def ask(state, asked, image):
        with torch.inference_mode():
            return model.system_one(state, asked, media=[image])["answers"]

    return ask


def load_teacher(prompt: str = COACH) -> Advise:
    """An open vision-language model on the second GPU."""
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    processor = AutoProcessor.from_pretrained(TEACHER)
    model = AutoModelForImageTextToText.from_pretrained(TEACHER, dtype=torch.float16)
    model = model.to("cuda:1").eval()

    def advise(state, image):
        content = [
            {"type": "image", "image": image},
            {"type": "text", "text": f"{prompt} {state}"},
        ]
        inputs = processor.apply_chat_template(
            [{"role": "user", "content": content}],
            add_generation_prompt=True,
            enable_thinking=False,
            tokenize=True,
            return_dict=True,
            return_tensors="pt",
        ).to(model.device)
        with torch.inference_mode():
            output = model.generate(**inputs, max_new_tokens=80, do_sample=False)
        new = output[0][inputs["input_ids"].shape[1] :]
        return processor.tokenizer.decode(new, skip_special_tokens=True).strip()

    return advise


def locator(ask: Ask) -> Find:
    def find(image, thing):
        def choose(state, asked, picture):
            return {q: str(a["choice"]) for q, a in ask(state, asked, picture).items()}

        return locate_probe.METHODS[FIND](choose, image, thing)

    return find


def human_teacher(game_id: str) -> Advise:
    public = json.loads(Path(__file__).with_name("human_names.json").read_text())
    reply = (public | heldout.HUMAN_NAMES)[game_id]
    return lambda state, image: reply


def preflight(ask: Ask) -> None:
    """Fail before any game time if the model cannot answer the widest question set."""
    brief = profile("Build.", "Arrow keys move. Click to place. Press B to build.")
    for _ in range(3):
        start = time.monotonic()
        answers = ask("A game.", questions(brief), Image.new("RGB", (1280, 800)))
        print("PREFLIGHT", round(time.monotonic() - start, 3), flush=True)
    for name, asked in questions(brief).items():
        if answers[name]["choice"] not in asked["criteria"]:
            raise ValueError(f"unexpected answer for {name}: {answers[name]}")


def pause_while_deciding() -> None:
    """Hold the game at each grid point until the reply to the last frame arrives.

    Not the official timing: it separates decision quality from model speed.
    """
    import gga.game
    from gga.game import Game

    reach = Game._at_point

    async def patient(game, point):
        # nothing to wait for until the first observation exists
        while (game._handed >= 0 or game._published) and not (game._queued or game._stopped):
            await asyncio.sleep(0.005)
        return await reach(game, point)

    Game._at_point = patient
    # A reply counts as received when its observation was handed out: it takes
    # effect at the very next grid point.
    gga.game.counted_frame = lambda run, handed, latency, fps: run if handed is None else handed


def tracer(folder: Path, arm: str, game_id: str) -> Record:
    """Keep every decision in trace.jsonl; keep and stream a sample of screenshots."""
    (folder / "trace").mkdir(exist_ok=True)
    calls = 0

    def record(entry, picture):
        nonlocal calls
        calls += 1
        entry = entry | {"arm": arm, "game": game_id, "call": calls}
        if calls <= 5 or calls % 10 == 0:
            entry["image"] = f"trace/{calls:05d}.jpg"
            picture.save(folder / entry["image"], quality=70)
        with (folder / "trace.jsonl").open("a") as log:
            log.write(json.dumps(entry) + "\n")
        if calls <= 3 or calls % 30 == 0:  # visible in the live kernel log
            small = picture.copy()
            small.thumbnail((400, 400))
            buffer = io.BytesIO()
            small.save(buffer, format="JPEG", quality=55)
            jpeg = base64.b64encode(buffer.getvalue()).decode("ascii")
            print("TRACE", json.dumps(entry | {"jpeg": jpeg}), flush=True)

    return record


def run(
    arm: str, harness: Path, output: Path, minutes: float, seed: int, paused: bool, held: int
) -> None:
    package = output / "solver-source"
    if held:
        harness = heldout.install(harness, output)
    sys.path[:0] = [str(harness), str(package)]
    os.environ["GGA_HEADLESS"] = "1"
    os.environ.pop("GGA_BASELINE_SEED", None)
    from gga import browser

    browser.CHROMIUM_ARGS.append("--use-angle=swiftshader")  # the GPU is the model's
    study.install_public_score_reader(output / "reader-helper")
    if held:
        heldout.register_readers(harness)
    else:
        public_games.install_readers()
    if paused:
        pause_while_deciding()
    ask, advise, name, find = None, None, None, None
    if arm != "explorer":
        ask = load_reflex() if arm.startswith("reflex") else load_d1()
        preflight(ask)
    if arm.endswith("-hint"):
        advise = load_teacher()
        print("TEACHER", advise("A game.", Image.new("RGB", (1280, 800))), flush=True)
    if "-steer" in arm:
        find = locator(ask)
        if not arm.endswith("-human"):
            name = load_teacher(NAMER)
            print("TEACHER", name("A game.", Image.new("RGB", (1280, 800))), flush=True)
    for game_id in (public_games.GAMES, heldout.GAMES, heldout.SET2)[held]:
        folder = output / f"{game_id}-{arm}-s{seed}"
        folder.mkdir(exist_ok=True)
        if ask is None:
            player = Explorer(seed)
        elif find is not None:
            namer = name or human_teacher(game_id)
            player = SteeringPlayer(seed, ask=ask, name=namer, find=find)
        else:
            player = DecisionPlayer(seed, ask=ask, advise=advise)
        if isinstance(player, (DecisionPlayer, SteeringPlayer)):
            player.record = tracer(folder, arm, game_id)
        result = public_games.episode(
            game_id, arm, seed, minutes, folder, generic=player, wall_s=PAUSED_WALL_S if paused else WALL_S
        )
        if isinstance(player, SteeringPlayer):
            result["teacher_replies"] = player.replies[:6]
            (folder / "answers.json").write_text(json.dumps(player.log))
        if isinstance(player, DecisionPlayer):
            result["answers"] = player.summary()
            (folder / "answers.json").write_text(json.dumps(player.log))
            (folder / "hints.json").write_text(json.dumps(player.hints))
            result["hint_count"] = len(player.hints)
            result["hint_samples"] = player.hints[1::8][:4]
        (folder / "result.json").write_text(json.dumps(result, indent=2))
        result["paused"] = paused
        print("RESULT", json.dumps(result), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=ARMS)
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--minutes", type=float, default=3)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--paused", action="store_true")
    parser.add_argument("--heldout", type=int, choices=(0, 1, 2), default=0, help="held-out set")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    package = args.output / "solver-source" / "solvers"
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text("")
    # Only the Cavebots scene detector is used, to time survival.
    source = Path(__file__).with_name("cavebots_scene.py")
    (package / "cavebots.py").write_text(
        source.read_text() if source.exists() else public_games.solver_sources()["cavebots"]
    )
    run(args.arm, args.harness, args.output, args.minutes, args.seed, args.paused, args.heldout)


if __name__ == "__main__":
    main()
