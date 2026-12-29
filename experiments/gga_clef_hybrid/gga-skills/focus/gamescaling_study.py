"""Neural-only GameScaling-2B-S3 screen on the four public games. Kaggle GPU only.

One 60 s seed-0 episode per game. The model gets screenshots, the public brief
and its own past actions; the harness sends one start input. Build the single
kernel file with build_gamescaling.py.
"""

import io
import json
from pathlib import Path
import time

import gamescaling
import public_games
import study

REVISION = "fcfc1e90b83eed3e914bb74eb217ff2d7cafd702"
FRAME_SIZE = (1280, 800)


class Actor:
    def __init__(self, model, processor, folder):
        self.model, self.processor, self.folder = model, processor, folder
        self.history, self.pointer, self.records = [], None, []

    def generate(self, turns):
        import torch

        inputs = self.processor.apply_chat_template(
            turns,
            tokenize=True,
            continue_final_message=True,
            return_dict=True,
            return_tensors="pt",
        ).to(self.model.device)
        with torch.inference_mode():
            output = self.model.generate(
                **inputs,
                do_sample=True,
                temperature=1.0,
                top_k=0,
                top_p=1.0,
                max_new_tokens=160,
                stop_strings=[gamescaling.ACTION_END],
                tokenizer=self.processor.tokenizer,
            )
        new = output[0][inputs["input_ids"].shape[1] :]
        return self.processor.tokenizer.decode(new, skip_special_tokens=False)

    def __call__(self, game, obs):
        from PIL import Image

        width, height = obs.info["width"], obs.info["height"]
        if self.pointer is None:
            self.pointer = (width // 2, height // 2)
        frame = Image.open(io.BytesIO(obs.image)).convert("RGB")
        frame = frame.resize(FRAME_SIZE, Image.Resampling.BILINEAR)
        system = gamescaling.system_prompt(
            game.spec.id.replace("_", " ").title(),
            obs.info.get("description") or "",
            obs.info.get("controls") or "",
        )
        start = time.monotonic()
        reply = self.generate(gamescaling.messages(system, self.history, frame))
        latency = time.monotonic() - start
        action = gamescaling.parse(reply)
        self.history = [*self.history, (frame, gamescaling.history_text(action))]
        self.history = self.history[-gamescaling.HISTORY :]
        params, self.pointer = gamescaling.to_sequence(action, self.pointer, width, height)
        record = {
            "t": obs.elapsed_s,
            "latency_s": latency,
            "reply": reply,
            "parsed": action is not None,
        }
        self.records.append(record)
        with (self.folder / "replies.jsonl").open("a") as log:
            log.write(json.dumps(record) + "\n")
        if len(self.records) % 50 == 1:
            print("REPLY_SAMPLE", json.dumps(record), flush=True)
        return "sequence", params


def main():
    cache = study.setup()
    public_games.install_readers()
    import torch
    from PIL import Image
    from transformers import AutoModelForImageTextToText, AutoProcessor

    if not torch.cuda.is_available():
        raise RuntimeError("Kaggle CUDA GPU is required")
    output = Path("/kaggle/working/gamescaling")
    output.mkdir(exist_ok=True)
    manifest = json.loads((cache / "actor-cache-manifest.json").read_text())
    assert manifest["gamescaling-2b-s3"]["revision"] == REVISION
    path = cache / "gamescaling-2b-s3"
    processor = AutoProcessor.from_pretrained(path)
    model = AutoModelForImageTextToText.from_pretrained(path, dtype=torch.bfloat16)
    model = model.to("cuda").eval()

    # Fail before spending game time if the template or prefill is wrong.
    warm = Actor(model, processor, output)
    blank = Image.new("RGB", FRAME_SIZE)
    turns = gamescaling.messages(
        gamescaling.system_prompt("Test", "Move right.", "Arrow keys."),
        [(blank, gamescaling.NO_OP)],
        blank,
    )
    prompt = processor.apply_chat_template(turns, tokenize=False, continue_final_message=True)
    print("PROMPT_TAIL", json.dumps(prompt[-400:]), flush=True)
    reply = warm.generate(turns)
    print("WARMUP_REPLY", json.dumps(reply), flush=True)
    if gamescaling.parse(reply) is None:
        raise RuntimeError("Warmup reply has no action; check the template before any game")

    results = []
    for game_id in public_games.GAMES:
        folder = output / game_id
        folder.mkdir(exist_ok=True)
        torch.manual_seed(0)
        actor = Actor(model, processor, folder)
        result = public_games.episode(game_id, "gamescaling-2b-s3", 0, 1, folder, actor)
        latencies = sorted(r["latency_s"] for r in actor.records)
        result["latency_p50_s"] = latencies[len(latencies) // 2] if latencies else None
        result["unparsed"] = sum(not r["parsed"] for r in actor.records)
        results.append(result)
        (output / "results.json").write_text(json.dumps(results, indent=2))
        print("RESULT", json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
