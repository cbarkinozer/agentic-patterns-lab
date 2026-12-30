"""In-game comparison: heuristic explorer against decision-model players.

Every arm shares the explorer's skills; only the in-play choices differ. Runs on
a Kaggle GPU (model arms) from the single file build_player_study.py packs.
The harness runs in lockstep, so a slow model loses no game time: scores
compare decision quality, not reaction speed.
"""

import argparse
import json
import os
from pathlib import Path
import sys
import time

from PIL import Image

from decision_player import Advise, Ask, DecisionPlayer, questions
from explorer import Explorer, profile
import public_games
import study

D1_REVISION = "8d1a2371d74692795ed438fef5c425f2978c80f0"
ARMS = ("explorer", "reflex", "d1", "reflex-hint", "d1-hint")
TEACHER = "Qwen/Qwen3.5-4B"
COACH = (
    "You coach a fast player who sees the same screen but cannot plan. In at most two "
    "short sentences say which object it controls, what to do next and what to avoid. "
    "Use screen directions."
)
WALL_S = 3600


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
        "LiquidAI/d1-2B", revision=D1_REVISION, trust_remote_code=True, dtype=torch.bfloat16
    )
    model = model.to("cuda").eval()

    def ask(state, asked, image):
        with torch.inference_mode():
            return model.system_one(state, asked, media=[image])["answers"]

    return ask


def load_teacher() -> Advise:
    """An open vision-language model on the second GPU."""
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    processor = AutoProcessor.from_pretrained(TEACHER)
    model = AutoModelForImageTextToText.from_pretrained(TEACHER, dtype=torch.bfloat16)
    model = model.to("cuda:1").eval()

    def advise(state, image):
        content = [
            {"type": "image", "image": image},
            {"type": "text", "text": f"{COACH} {state}"},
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


def run(arm: str, harness: Path, output: Path, minutes: float, seed: int) -> None:
    package = output / "solver-source"
    sys.path[:0] = [str(harness), str(package)]
    os.environ["GGA_HEADLESS"] = "1"
    os.environ.pop("GGA_BASELINE_SEED", None)
    from gga import browser

    browser.CHROMIUM_ARGS.append("--use-angle=swiftshader")  # the GPU is the model's
    study.install_public_score_reader(output / "reader-helper")
    public_games.install_readers()
    ask, advise = None, None
    if arm != "explorer":
        ask = load_reflex() if arm.startswith("reflex") else load_d1()
        preflight(ask)
    if arm.endswith("-hint"):
        advise = load_teacher()
        print("TEACHER", advise("A game.", Image.new("RGB", (1280, 800))), flush=True)
    for game_id in public_games.GAMES:
        folder = output / f"{game_id}-{arm}-s{seed}"
        folder.mkdir(exist_ok=True)
        player = Explorer(seed) if ask is None else DecisionPlayer(seed, ask=ask, advise=advise)
        result = public_games.episode(
            game_id, arm, seed, minutes, folder, generic=player, wall_s=WALL_S
        )
        if isinstance(player, DecisionPlayer):
            result["answers"] = player.summary()
            (folder / "answers.json").write_text(json.dumps(player.log))
            (folder / "hints.json").write_text(json.dumps(player.hints))
            result["hint_count"] = len(player.hints)
            result["hint_samples"] = player.hints[1::8][:4]
        (folder / "result.json").write_text(json.dumps(result, indent=2))
        print("RESULT", json.dumps(result), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=ARMS)
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--minutes", type=float, default=3)
    parser.add_argument("--seed", type=int, default=0)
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
    run(args.arm, args.harness, args.output, args.minutes, args.seed)


if __name__ == "__main__":
    main()
