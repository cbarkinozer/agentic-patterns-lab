"""A game-playing model as the player: one model call per action (Game2Player).

The prompt follows the public model card and repository: rules and controls in
the system message; recent screens and action notes, then the current screen.
The game keeps running while the model thinks. Needs an OpenAI-style server.
"""

import base64
from collections import deque
import io
import json
import os
import re
import time
from typing import Any
import urllib.request

from PIL import Image

from skills import Action

URL = os.environ.get("LLM_URL", "http://127.0.0.1:8080/v1/chat/completions")
KEYS = ("ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "w", "a", "s", "d", "Space", "Enter")
INSTRUCTION = """# Computer-use output
Encode the action as one JSON object inside <tool_call></tool_call>. Do not write prose outside the
tool-call tags or a Markdown fence. Put every action parameter directly inside `arguments`.
Every action also takes note: one short sentence on why.

Example:
<tool_call>{{"name":"computer_use","arguments":{{"action":"press_key","key":"ArrowUp","note":"why"}}}}</tool_call>

Coordinates are [x, y] in a normalized 0-1000 range mapped to the {width}x{height} viewport.
Allowed key values: {keys}. Do not use any other value as a key.

Available actions and fields:
- press_key: key, optional duration in seconds.
- press_keys: keys, optional duration; press simultaneously, then release.
- click: coordinate.
- click_hold: coordinate, optional duration.
- mouse_move: coordinate.
- wait: optional duration."""


def parse(reply: str, width: int, height: int) -> Action:
    """The harness action a reply asks for; ValueError when it asks for none."""
    found = re.search(r"\{.*\}", reply, re.DOTALL)
    if not found:
        raise ValueError(f"no action in {reply[:80]!r}")
    body = json.loads(found.group(0))
    args = body.get("arguments", body)
    kind = args.get("action")
    seconds = args.get("duration")
    ms = int(1000 * min(1.0, max(0.05, float(seconds)))) if seconds is not None else 200
    if kind in ("press_key", "press_keys", "set_keys"):
        keys = args.get("keys") or [args["key"]]
        return "sequence", {"steps": [{"keys": list(keys), "duration_ms": ms}]}
    if kind in ("click", "click_hold", "mouse_move"):
        u, v = args["coordinate"]
        point = {
            "x": min(width - 1, max(0, int(u / 1000 * width))),
            "y": min(height - 1, max(0, int(v / 1000 * height))),
        }
        if kind == "click":
            return "click", point
        buttons = ["left"] if kind == "click_hold" else []
        return "sequence", {"steps": [{"buttons": buttons, "duration_ms": ms, **point}]}
    if kind == "wait":
        return "skip", {}
    raise ValueError(f"unknown action {kind!r}")


def _picture(image: bytes) -> dict[str, Any]:
    picture = Image.open(io.BytesIO(image)).convert("RGB")
    picture.thumbnail((768, 768))
    buffer = io.BytesIO()
    picture.save(buffer, format="JPEG", quality=85)
    url = "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()
    return {"type": "image_url", "image_url": {"url": url}}


def _text(value: str) -> dict[str, Any]:
    return {"type": "text", "text": value}


class ModelPlayer:
    def __init__(self, frames: int = 2, notes: int = 8) -> None:
        self.history: deque[tuple[bytes, str]] = deque(maxlen=notes)
        self.frames = frames
        self.used = 0
        self.errors: list[str] = []
        self.seconds: list[float] = []

    def step(self, image: bytes, info: dict[str, Any]) -> Action:
        width, height = int(info["width"]), int(info["height"])
        system = (
            "You are an expert game agent. Choose the next action from the screenshot.\n\n"
            f"# Game Rules\n{info.get('description', '')}\n\n"
            f"# Role and Controls\n{info.get('controls', '')}\n\n"
            "# Task Instruction\nGet the highest score you can.\n\n"
            + INSTRUCTION.format(width=width, height=height, keys=", ".join(KEYS))
        )
        content: list[dict[str, Any]] = []
        past = list(self.history)
        for index, (frame, note) in enumerate(past):
            if index >= len(past) - self.frames:
                content += [_text("Earlier screen:\n"), _picture(frame)]
            content.append(_text(f"Action taken: {note}\n"))
        content += [_text("# Current step\nCurrent game screen:\n"), _picture(image)]
        content.append(_text("\nReturn the next action."))
        body = {
            "model": os.environ.get("LLM_MODEL", "local"),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": content},
            ],
            "temperature": 0.3,
            "max_tokens": 96,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        request = urllib.request.Request(
            URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}
        )
        start = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                reply = json.loads(response.read())["choices"][0]["message"]["content"]
            action = parse(reply, width, height)
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.errors.append(f"{type(error).__name__}: {error}")
            return "skip", {}
        finally:
            self.seconds.append(time.monotonic() - start)
        self.used += 1
        self.history.append((image, reply.replace("<tool_call>", "").split("</tool_call>")[0]))
        return action
