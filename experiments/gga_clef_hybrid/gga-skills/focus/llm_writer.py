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
    body = {
        "model": os.environ.get("LLM_MODEL", "local"),
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": [*images, {"type": "text", "text": text}]},
        ],
        "temperature": 0.3,
        "max_tokens": 700,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    request = urllib.request.Request(
        URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read())["choices"][0]["message"]["content"]


def pick(text: str, pictures: list[Image.Image]) -> str:
    """A template pick: the quick first skill while nothing is written yet."""
    return pick_program.pick({"text": text, "image": _encoded(pictures[-1])})["reply"]
