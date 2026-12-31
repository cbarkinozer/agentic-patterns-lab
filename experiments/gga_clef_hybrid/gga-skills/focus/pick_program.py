"""A small model picks a template and colours instead of writing code.

The server enforces the answer's shape, so a model too weak to write a working
program can still steer the skills. Needs a llama-server on port 8080.

  python pick_program.py REQUESTS OUT
"""

import json
import os
from pathlib import Path
import sys
import time
from typing import Any
import urllib.request

COLOURS = "white black grey red orange yellow green cyan blue purple pink brown".split()
# template -> its arguments, and which of them may be "none"
TEMPLATES: dict[str, tuple[str, ...]] = {
    "collect": ("goal", "avoid"),
    "clicker": ("target",),
    "lanes": ("catch", "avoid"),
    "grid": ("goal", "wall", "avoid"),
    "shooter": ("enemy",),
}
SYSTEM = """You choose how to play a video game you have never seen, from one screenshot.
Pick one template and the colours of the things it needs. Use "none" for an argument that does
not apply. Only objects listed for the screenshot exist.

collect: top-down, you move in all directions; goal = colour to touch, avoid = colour to flee.
clicker: mouse only; target = colour to click.
lanes: you move only left and right while things fall or approach; catch = good colour, avoid = bad.
grid: turn-based tiles, one step per key; goal = colour to reach, wall = colour that blocks,
      avoid = colour that kills.
shooter: aim and fire with the mouse; enemy = colour to shoot."""


def schema() -> dict[str, Any]:
    colour = {"type": "string", "enum": [*COLOURS, "none"]}
    arguments = sorted({a for names in TEMPLATES.values() for a in names})
    return {
        "type": "object",
        "properties": {
            "why": {"type": "string", "maxLength": 200},
            "template": {"type": "string", "enum": list(TEMPLATES)},
        }
        | dict.fromkeys(arguments, colour),
        "required": ["why", "template", *arguments],
        "additionalProperties": False,
    }


def as_code(choice: dict[str, str]) -> str:
    """The pick as a program the sandbox can load."""
    name = choice["template"]
    given = {a: None if choice[a] == "none" else choice[a] for a in TEMPLATES[name]}
    return f"act = {name}({', '.join(f'{a}={v!r}' for a, v in given.items())})"


def pick(request: dict[str, str]) -> dict[str, Any]:
    image = f"data:image/jpeg;base64,{request['image']}"
    content = [
        {"type": "image_url", "image_url": {"url": image}},
        {"type": "text", "text": request["text"]},
    ]
    body = {
        "model": os.environ.get("LLM_MODEL", "local"),
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}],
        "temperature": 0.2,
        "max_tokens": 600,
        "chat_template_kwargs": {"enable_thinking": False},  # or it never answers
        "response_format": {"type": "json_schema", "json_schema": {"name": "pick", "schema": schema()}},
    }
    call = urllib.request.Request(
        os.environ.get("LLM_URL", "http://127.0.0.1:8080/v1/chat/completions"),
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    start = time.monotonic()
    with urllib.request.urlopen(call, timeout=300) as response:
        reply = json.loads(response.read())
    choice = json.loads(reply["choices"][0]["message"]["content"])
    return {
        "choice": choice,
        "reply": as_code(choice),
        "seconds": round(time.monotonic() - start, 1),
    }


def main() -> None:
    requests = json.loads(Path(sys.argv[1]).read_text())
    replies = {}
    for game, request in requests.items():
        replies[f"{game}|quick"] = pick(request)
        print(game, replies[f"{game}|quick"]["seconds"], replies[f"{game}|quick"]["reply"])
        Path(sys.argv[2]).write_text(json.dumps(replies, indent=1))


if __name__ == "__main__":
    main()
