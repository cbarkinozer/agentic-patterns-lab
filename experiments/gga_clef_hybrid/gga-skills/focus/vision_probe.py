"""Can the candidate players read game screenshots, and how fast? Kaggle GPU only.

Each decision model answers the same questions about labelled frames, once with
the image and once without it, so an answer that ignores the picture shows up.
GameScaling is only timed. Run one model per process: `vision_probe.py MODEL`.
"""

import io
import json
from pathlib import Path
import sys
import time

WORK = Path("/kaggle/working")
MODELS = ("reflex", "d1", "gamescaling")
STATE = "You are looking at a screenshot of a video game. Judge only what is visible."
KINDS = {
    "space_shooter": "Spaceships and asteroids in open space",
    "dungeon_maze": "A grid dungeon or maze built from wall tiles",
    "base_strategy": "A top-down base-building map with resources",
    "dodging_squares": "Small squares moving around a line on a plain background",
}
QUESTIONS = {
    "screen": {
        "type": "choice",
        "instructions": "What kind of screen is shown?",
        "criteria": {
            "menu": "A title screen or menu waiting for the player to start",
            "gameplay": "The game itself is being played",
        },
    },
    "play_button": {"type": "noul", "instructions": "Is there a button labelled PLAY?"},
    "kind": {"type": "choice", "instructions": "Which game is this?", "criteria": KINDS},
}


def percentile(values, fraction):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * fraction))]


def frames():
    from PIL import Image

    labels = json.loads((WORK / "src/frames/labels.json").read_text())
    for name, truth in labels.items():
        yield name, truth, Image.open(WORK / "src/frames" / name).convert("RGB")


def correct(name, answer, truth):
    if name == "play_button":
        return (float(answer["noul"]) > 0.5) == truth
    return answer["choice"] == truth


def evaluate(model, ask):
    """Accuracy per question with and without the image, then timed calls."""
    rows = []
    for name, truth, image in frames():
        for seen in (True, False):
            answers = ask(image if seen else None)
            for question, answer in answers.items():
                rows.append(
                    {
                        "frame": name,
                        "question": question,
                        "image": seen,
                        "answer": answer,
                        "correct": correct(question, answer, truth[question]),
                    }
                )
    _, _, image = next(frames())
    latencies = []
    for _ in range(12):
        start = time.monotonic()
        ask(image)
        latencies.append(time.monotonic() - start)
    score = {}
    for question in QUESTIONS:
        for seen in (True, False):
            picked = [r for r in rows if r["question"] == question and r["image"] == seen]
            key = f"{question}_{'image' if seen else 'blind'}"
            score[key] = f"{sum(r['correct'] for r in picked)}/{len(picked)}"
    summary = {
        "model": model,
        "score": score,
        "latency_p50_s": percentile(latencies[2:], 0.5),
        "latency_max_s": max(latencies[2:]),
    }
    (WORK / f"{model}.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=2))
    print("SUMMARY", json.dumps(summary), flush=True)


def reflex():
    from huggingface_hub import snapshot_download
    from unsloth import FastDecisionModel

    folder = snapshot_download("cbarkinozer/Reflex-1", allow_patterns=["adapter/*"])
    model, processor = FastDecisionModel.from_pretrained(
        model_name=str(Path(folder) / "adapter"), load_in_4bit=True
    )
    FastDecisionModel.for_inference(model)
    example = {
        "route": {
            "type": "choice",
            "instructions": "Select one route for the request.",
            "criteria": {
                "get_storage_info": "Inspect storage space",
                "get_battery_info": "Inspect battery level",
                "answer": "Ordinary conversation",
            },
        }
    }
    print(
        "TEXT_CHECK",
        FastDecisionModel.predict(model, processor, "How much free storage is left?", example),
    )

    def ask(image):
        images = None if image is None else [image]
        return FastDecisionModel.predict(model, processor, STATE, QUESTIONS, images=images)

    evaluate("reflex", ask)


def d1():
    import torch
    from transformers import AutoModel

    model = AutoModel.from_pretrained(
        "LiquidAI/d1-2B",
        revision="8d1a2371d74692795ed438fef5c425f2978c80f0",
        trust_remote_code=True,
        dtype=torch.bfloat16,
    )
    model = model.to("cuda").eval()

    def ask(image):
        with torch.inference_mode():
            media = {} if image is None else {"media": [image]}
            answers = model.system_one(STATE, QUESTIONS, **media)["answers"]
        torch.cuda.synchronize()
        return answers

    evaluate("d1", ask)


def gamescaling_latency():
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    import gamescaling

    repo = "THUSI-Lab/GameScaling-0.8B-S3"
    processor = AutoProcessor.from_pretrained(repo)
    model = AutoModelForImageTextToText.from_pretrained(repo, dtype=torch.float16)
    model = model.to("cuda").eval()
    system = gamescaling.system_prompt("Unknown game", "A browser game.", "Arrow keys and mouse.")
    history, records = [], []
    for name, _, image in list(frames())[:8]:
        image = image.resize((1280, 800))
        start = time.monotonic()
        inputs = processor.apply_chat_template(
            gamescaling.messages(system, history, image),
            tokenize=True,
            continue_final_message=True,
            return_dict=True,
            return_tensors="pt",
        ).to("cuda")
        with torch.inference_mode():
            output = model.generate(
                **inputs,
                max_new_tokens=160,
                do_sample=False,
                stop_strings=[gamescaling.ACTION_END],
                tokenizer=processor.tokenizer,
            )
        new = output[0][inputs["input_ids"].shape[1] :]
        reply = processor.tokenizer.decode(new, skip_special_tokens=False)
        seconds = time.monotonic() - start
        action = gamescaling.parse(reply)
        history = [*history, (image, gamescaling.history_text(action))][-gamescaling.HISTORY :]
        records.append({"frame": name, "latency_s": seconds, "tokens": len(new), "reply": reply})
        print("REPLY", json.dumps(records[-1]), flush=True)
    summary = {
        "model": "gamescaling-0.8b",
        "latency_p50_s": percentile([r["latency_s"] for r in records[1:]], 0.5),
    }
    (WORK / "gamescaling.json").write_text(json.dumps({"summary": summary, "rows": records}))
    print("SUMMARY", json.dumps(summary), flush=True)


if __name__ == "__main__":
    {"reflex": reflex, "d1": d1, "gamescaling": gamescaling_latency}[sys.argv[1]]()
