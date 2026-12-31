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
# template -> its arguments; the first is the thing to go for, asked as "target"
TEMPLATES: dict[str, tuple[str, ...]] = {
    "collect": ("goal", "avoid"),
    "clicker": ("target",),
    "lanes": ("catch", "avoid"),
    "grid": ("goal", "wall", "avoid"),
    "shooter": ("enemy",),
}
ASKED = ("target", "avoid", "wall")  # one name per idea, or models fill the wrong slot
SYSTEM = """You choose how to play a video game you have never seen, from one screenshot.
Pick one template and the colours of the things it needs. Use "none" for an argument that does
not apply. Only objects listed for the screenshot exist.

target = the colour to go for, click or shoot. avoid = the colour that hurts.
wall = the colour that blocks the way.

collect: top-down, you move in all directions; target, avoid.
clicker: mouse only; target.
lanes: you move only left and right while things fall or approach; target, avoid.
grid: turn-based tiles, one step per key; target, wall, avoid.
shooter: aim and fire with the mouse; target."""


def schema() -> dict[str, Any]:
    colour = {"type": "string", "enum": [*COLOURS, "none"]}
    return {
        "type": "object",
        "properties": {
            "why": {"type": "string", "maxLength": 200},
            "template": {"type": "string", "enum": list(TEMPLATES)},
        }
        | dict.fromkeys(ASKED, colour),
        "required": ["why", "template", *ASKED],
        "additionalProperties": False,
    }


def as_code(choice: dict[str, str]) -> str:
    """The pick as a program the sandbox can load."""
    name = choice["template"]
    main = TEMPLATES[name][0]
    asked = {a: choice["target" if a == main else a] for a in TEMPLATES[name]}
    given = {a: None if colour == "none" else colour for a, colour in asked.items()}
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
