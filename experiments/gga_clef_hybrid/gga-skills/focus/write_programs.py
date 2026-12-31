"""An open model writes each game's player program from one screenshot.

The model sees only what a player may see: a screenshot, the public brief and
controls, and the objects the skill library finds in that screenshot.

  prepare SHOTS OUT   SHOTS is a json {game: screenshot path}; local
  build OUT           pack a Kaggle script that runs llama.cpp
  run                 on the GPU
"""

import argparse
import base64
from collections import defaultdict
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any
import urllib.request

REPO = "unsloth/Qwen4-35B-A3B-GGUF"
QUANT = "UD-Q4_K_S"
SIDE = 768
# any OpenAI-style server: llama-server here, or LM Studio with LLM_MODEL set
URL = os.environ.get("LLM_URL", "http://127.0.0.1:8080/v1/chat/completions")
MODEL = os.environ.get("LLM_MODEL", "local")
SYSTEM = """You write the player program for a video game you have never seen.
The program runs 5 times a second while the game keeps running, and sees only objects found in the
screen. Positions are fractions of the screen: x 0..1 left to right, y 0..1 top to bottom.

def act(screen, memory):   # memory: a dict that persists; return an action, or None to let a
                           # generic menu-passing explorer decide this tick
screen.things   list of Thing(x, y, w, h, colour, area, vx, vy); vx, vy are per second
screen.me       the Thing you control (learned from what moves with your keys), or None at first
screen.find(colour=None, smallest=0, largest=1)   things except me; area is a share of the screen
screen.nearest(things, to=None)   closest to `to`, or to me; None for an empty list
screen.move(dx, dy, dead=0.02)    hold the keys heading that way (dead: ignore smaller offsets)
screen.hold("left", "up", ms=200)   screen.step("left")  (one tap, for turn-based games)
screen.click((x, y))             screen.press("Space")
Colours are words: white black grey red orange yellow green cyan blue purple pink brown.
distance(a, b) takes two (x, y) pairs; thing.at is (x, y).

BEST: stack small abilities into one line. They all act at once (move, aim and fire together):
act = combine(chase("yellow"), flee("red"), shoot("red"))

moving:  chase(colour)  flee(colour, danger=0.16)  dodge(colour) (moving things on a hit course)
         keep_away(colour, gap=0.3)  line_up(colour, axis="x") (catch or block)
         go("right")  wander()
acting:  shoot(colour) (mouse aim + hold button)  click_on(colour)  point_at(colour) (mouse follows)
         use(colour, key="Space") (swing, dig, pick up when next to it)  tap("Space", every=3)
         jump(hazard=None, way="right")
Give a part more weight with chase("yellow", weight=2).

Two whole skills that are not stacked:
grid(goal, wall=None, avoid=None)   turn-based tiles: route to the goal round walls
lanes(catch, avoid)                 things fall; move left/right into the safe one

Answer with one python code block that defines `act`: preferably one `act = combine(...)` line,
or your own function when that is not enough. An action only happens if act returns it.
No imports, no printing, no comments. Write nothing outside the code block: time is short."""


def describe(things: list[Any]) -> str:
    groups: defaultdict[str, list[Any]] = defaultdict(list)
    for thing in things:
        groups[thing.colour].append(thing)
    lines = []
    for colour, found in sorted(groups.items(), key=lambda g: -len(g[1])):
        shown = ", ".join(f"({t.x:.2f},{t.y:.2f} area {t.area:.4f})" for t in found[:4])
        lines.append(f"{colour}: {len(found)} things, largest at {shown}")
    return "\n".join(lines)


def prepare(shots: Path, output: Path) -> None:
    from PIL import Image

    import heldout
    import skills

    public = json.loads(PUBLIC_BRIEFS.read_text())["games"]
    requests = {}
    for game, shot in json.loads(shots.read_text()).items():
        if game in heldout.ALL:
            _, description, controls = heldout.ALL[game]
        else:
            description, controls = public[game]["description"], public[game]["controls"]
        picture = Image.open(shot).convert("RGB")
        text = (
            f"Game: {description}\nControls: {controls}\n"
            f"Objects found in this screenshot:\n{describe(skills.objects(picture))}"
        )
        picture.thumbnail((SIDE, SIDE))
        buffer = io.BytesIO()
        picture.save(buffer, format="JPEG", quality=80)
        requests[game] = {"text": text, "image": base64.b64encode(buffer.getvalue()).decode()}
    output.write_text(json.dumps(requests))


PUBLIC_BRIEFS = Path(__file__).with_name("public_briefs.json")


def ask(request: dict[str, str], thinking: bool) -> dict[str, Any]:
    image = f"data:image/jpeg;base64,{request['image']}"
    content = [
        {"type": "image_url", "image_url": {"url": image}},
        {"type": "text", "text": request["text"]},
    ]
    body = {
        "model": MODEL,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}],
        "temperature": 0.6,
        "top_p": 0.9,
        "max_tokens": 6000 if thinking else 1200,
        # the model refuses a reasoning level together with thinking switched off
        "chat_template_kwargs": {"reasoning_effort": "low"} if thinking else {"enable_thinking": False},
    }
    call = urllib.request.Request(
        URL,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    start = time.monotonic()
    with urllib.request.urlopen(call, timeout=900) as response:
        reply = json.loads(response.read())
    message = reply["choices"][0]["message"]
    return {
        "reply": message.get("content") or "",
        "seconds": round(time.monotonic() - start, 1),
        "tokens": reply.get("usage", {}).get("completion_tokens"),
    }


def run(folder: Path, output: Path) -> None:
    from huggingface_hub import snapshot_download

    def sh(command: str) -> None:
        print("$", command, flush=True)
        subprocess.run(command, shell=True, check=True)

    sh("git clone --depth 1 https://github.com/ggml-org/llama.cpp /tmp/llama.cpp")
    # Kaggle's driver library has no unversioned name, so CMake cannot find it alone
    driver = "/usr/local/nvidia/lib64/libcuda.so.1"  # not the Julia packages' copies
    sh(
        "cmake /tmp/llama.cpp -B /tmp/llama.cpp/build -DGGML_CUDA=ON -DLLAMA_CURL=OFF"
        f" -DBUILD_SHARED_LIBS=OFF -DCUDA_cuda_driver_LIBRARY={driver} > /tmp/cmake.log"
    )
    sh("cmake --build /tmp/llama.cpp/build -j 4 --target llama-server > /tmp/build.log")
    model = Path(
        snapshot_download(
            REPO, allow_patterns=[f"{QUANT}/*", "mmproj-F16.gguf"], local_dir="/tmp/model"
        )
    )
    first = sorted((model / QUANT).glob("*-00001-of-*.gguf"))[0]
    server = subprocess.Popen(
        [
            "/tmp/llama.cpp/build/bin/llama-server", "--model", str(first),
            "--mmproj", str(model / "mmproj-F16.gguf"), "-ngl", "99", "-c", "12288",
            "--load-mode", "mmap", "--lazy-mode", "on", "-ot", "per_layer_token_embd=CPU",
            "--jinja", "--port", "8080",
        ],
        stdout=(output / "server.log").open("w"),
        stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(180):
            if server.poll() is not None:
                raise RuntimeError((output / "server.log").read_text()[-3000:])
            try:
                urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=5)
                break
            except OSError:
                time.sleep(5)
        requests = json.loads((folder / "requests.json").read_text())
        replies: dict[str, dict[str, Any]] = {}
        import pick_program

        picks: dict[str, dict[str, Any]] = {}
        for game, request in requests.items():  # picks first: they are quick
            try:
                picks[f"{game}|quick"] = pick_program.pick(request)
                print("PICK", game, json.dumps(picks[f"{game}|quick"]), flush=True)
                (output / "picks.json").write_text(json.dumps(picks, indent=1))
            except (OSError, ValueError, KeyError) as error:
                print("FAILED pick", game, error, flush=True)
        for thinking in (False, True):
            for game, request in requests.items():
                key = f"{game}|{'think' if thinking else 'quick'}"
                try:
                    replies[key] = ask(request, thinking)
                except (OSError, ValueError, KeyError) as error:
                    print("FAILED", key, error, flush=True)
                    continue
                print("REPLY", key, json.dumps(replies[key]), flush=True)
                (output / "replies.json").write_text(json.dumps(replies, indent=1))
    finally:
        server.kill()


TEMPLATE = """# Generated by write_programs.py build; edit the source module instead.
import base64
from pathlib import Path
import subprocess
import sys

root = Path("/kaggle/working/src")
root.mkdir(parents=True, exist_ok=True)
for name, data in {files}.items():
    (root / name).write_bytes(base64.b64decode(data))
subprocess.run([sys.executable, str(root / "write_programs.py"), "run"], check=True)
"""


def build(requests: Path, output: Path) -> None:
    files = {
        "write_programs.py": base64.b64encode(Path(__file__).read_bytes()).decode(),
        "pick_program.py": base64.b64encode(
            Path(__file__).with_name("pick_program.py").read_bytes()
        ).decode(),
        "requests.json": base64.b64encode(requests.read_bytes()).decode(),
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "kernel.py").write_text(TEMPLATE.replace("{files}", json.dumps(files)))
    metadata = {
        "id": "cbarkinozer/gga-write-programs",
        "title": "GGA Write Programs",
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
    (output / "kernel-metadata.json").write_text(json.dumps(metadata, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    preparer = commands.add_parser("prepare")
    preparer.add_argument("shots", type=Path)
    preparer.add_argument("output", type=Path)
    builder = commands.add_parser("build")
    builder.add_argument("requests", type=Path)
    builder.add_argument("output", type=Path)
    commands.add_parser("run")
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.shots, args.output)
    elif args.command == "build":
        build(args.requests, args.output)
    else:
        run(Path(__file__).parent, Path("/kaggle/working"))


if __name__ == "__main__":
    sys.exit(main())
