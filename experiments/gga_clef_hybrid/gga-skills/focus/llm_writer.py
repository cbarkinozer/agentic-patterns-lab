"""The served model as the optimizer's writer and opener (OpenAI-style server)."""

import base64
import io
import json
import os
import urllib.request

from PIL import Image

import pick_program
from write_programs import SYSTEM

URL = os.environ.get("LLM_URL", "http://127.0.0.1:8080/v1/chat/completions")


def _encoded(picture: Image.Image) -> str:
    buffer = io.BytesIO()
    picture.save(buffer, format="JPEG", quality=85)
    return base64.b64encode(buffer.getvalue()).decode()


def write(text: str, pictures: list[Image.Image]) -> str:
    images = [
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{_encoded(p)}"}}
        for p in pictures
    ]
    # free replies explain themselves at length; a form holds the model to the code
    shape: dict[str, object] = {"type": "object", "required": ["why", "code"], "additionalProperties": False}
    why = {"type": "string", "maxLength": 200}  # one sentence of thought, before the code
    shape["properties"] = {"why": why, "code": {"type": "string", "maxLength": 500}}
    body = {
        "model": os.environ.get("LLM_MODEL", "local"),
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": [*images, {"type": "text", "text": text}]},
        ],
        "temperature": 0.3,
        "max_tokens": 300,
        "chat_template_kwargs": {"enable_thinking": False},
        "response_format": {"type": "json_schema", "json_schema": {"name": "c", "schema": shape}},
    }
    request = urllib.request.Request(
        URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        reply = json.loads(response.read())["choices"][0]["message"]["content"]
    return f"```python\n{json.loads(reply)['code']}\n```"


def pick(text: str, pictures: list[Image.Image]) -> str:
    """A template pick: the quick first skill while nothing is written yet."""
    return pick_program.pick({"text": text, "image": _encoded(pictures[-1])})["reply"]


def read_score(picture: Image.Image) -> float | None:
    """The score printed on the screen, or None."""
    shape = {"type": "object", "required": ["score"], "additionalProperties": False}
    shape["properties"] = {"score": {"type": ["number", "null"]}}
    image = f"data:image/jpeg;base64,{_encoded(picture)}"
    ask = "Read the player's score (points, items collected or kills) printed on this game "
    ask += "screen. null if none is shown."
    body = {
        "model": os.environ.get("LLM_MODEL", "local"),
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": image}},
                    {"type": "text", "text": ask},
                ],
            }
        ],
        "temperature": 0,
        "max_tokens": 40,
        "chat_template_kwargs": {"enable_thinking": False},
        "response_format": {"type": "json_schema", "json_schema": {"name": "s", "schema": shape}},
    }
    request = urllib.request.Request(
        URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        reply = json.loads(response.read())["choices"][0]["message"]["content"]
    score = json.loads(reply)["score"]
    return None if score is None else float(score)
