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


REVIEW = """Reply as a form. update: false keeps the current skill, when it is doing well or you have not
seen enough; true replaces it (always true when there is no skill or it is failing).
watch_seconds: how long to watch before looking again: short when unsure or doing badly,
longer when doing well.
One more whole skill: follow_line(collect=colour, avoid=colour) stays on a line or track."""


def write(text: str, pictures: list[Image.Image]) -> str:
    images = [
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{_encoded(p)}"}}
        for p in pictures
    ]
    # free replies explain themselves at length; a form holds the model to the code
    shape: dict[str, object] = {"type": "object", "required": ["why", "update", "watch_seconds", "code"]}
    shape["additionalProperties"] = False
    why = {"type": "string", "maxLength": 200}  # one sentence of thought, before the code
    shape["properties"] = {
        "why": why,
        "update": {"type": "boolean"},
        "watch_seconds": {"type": "integer", "minimum": 3, "maximum": 30},
        "code": {"type": "string", "maxLength": 500},
    }
    body = {
        "model": os.environ.get("LLM_MODEL", "local"),
        "messages": [
            {"role": "system", "content": f"{SYSTEM}\n\n{REVIEW}"},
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
    form = json.loads(reply)
    keep = "" if form["update"] else " KEEP"
    return f"WATCH {form['watch_seconds']}{keep}\n```python\n{form['code']}\n```"


COLOURS = "white black grey red orange yellow green cyan blue purple pink brown unknown none"


def read_game(text: str, pictures: list[Image.Image]) -> dict[str, str]:
    """What the game is about, read once from its description and one screen."""
    colour = {"type": "string", "enum": COLOURS.split()}
    line = {"type": "string", "maxLength": 200}
    fields: dict[str, object] = {"about": line, "scores_by": line, "loses_by": line, "me": colour}
    fields |= {"collect": colour, "avoid": colour, "wall": colour}
    fields |= {"skill": {"type": "string", "enum": [*pick_program.TEMPLATES, "follow_line"]}}
    shape: dict[str, object] = {"type": "object", "additionalProperties": False}
    shape |= {"required": list(fields), "properties": fields}
    ask = f"{text}\nRead this game before playing it. me = the colour of the object the player "
    ask += "controls (not of a pickup). collect, avoid, wall = colours as the object list names "
    ask += "them; none if the game has no such thing. collect is also what you shoot or click. "
    ask += "skill = the closest ready player:\n" + pick_program.SYSTEM.split("\n\n")[-1]
    ask += "\nfollow_line: the goal is to stay on a line or track; collect = pickups, avoid."
    images = [
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{_encoded(p)}"}}
        for p in pictures
    ]
    body = {
        "model": os.environ.get("LLM_MODEL", "local"),
        "messages": [{"role": "user", "content": [*images, {"type": "text", "text": ask}]}],
        "temperature": 0,
        "max_tokens": 400,
        "chat_template_kwargs": {"enable_thinking": False},
        "response_format": {"type": "json_schema", "json_schema": {"name": "g", "schema": shape}},
    }
    request = urllib.request.Request(
        URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(json.loads(response.read())["choices"][0]["message"]["content"])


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
