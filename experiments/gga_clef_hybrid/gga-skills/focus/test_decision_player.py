import io
from typing import Any

from PIL import Image, ImageDraw

from decision_player import DecisionPlayer, Questions, questions
from explorer import profile

INFO = {
    "description": "A game.",
    "controls": "Arrow keys move. Click to place. Press B to build.",
    "width": 800,
    "height": 600,
}


def frame(offset: int) -> bytes:
    picture = Image.new("RGB", (800, 600))
    ImageDraw.Draw(picture).rectangle((offset, 80, offset + 120, 130), fill="white")
    buffer = io.BytesIO()
    picture.save(buffer, format="PNG")
    return buffer.getvalue()


def scripted(**wanted: str):
    def ask(state: str, asked: Questions, image: Image.Image) -> dict[str, dict[str, Any]]:
        del state, image
        return {name: {"choice": wanted.get(name, next(iter(q["criteria"])))} for name, q in asked.items()}

    return ask


def test_questions_follow_the_controls_only() -> None:
    assert list(questions(profile("", "Arrow keys."))) == ["screen", "horizontal", "vertical"]
    assert "step" in questions(profile("Turn-based.", "Arrow keys."))
    assert "target" in questions(profile("", "Click the tiles."))


def test_model_choices_become_inputs() -> None:
    ask = scripted(screen="gameplay", horizontal="left", vertical="stay", target="top left")
    player = DecisionPlayer(ask=ask)
    player.step(frame(10), INFO)  # the first decision is a menu probe
    tool, params = player.step(frame(60), INFO)
    assert tool == "sequence"
    point, keys = params["steps"]
    assert point["x"] < 800 / 3
    assert point["y"] < 600 / 3
    assert keys["keys"] == ["ArrowLeft"]
    assert player.summary()["horizontal"] == {"left": 1}


def test_teacher_hint_reaches_the_model() -> None:
    states: list[str] = []

    def ask(state: str, asked: Questions, image: Image.Image) -> dict[str, dict[str, Any]]:
        states.append(state)
        return scripted(screen="gameplay")(state, asked, image)

    player = DecisionPlayer(ask=ask, advise=lambda state, image: "go left")
    player.step(frame(10), INFO)
    player.step(frame(60), INFO)
    assert states[-1].endswith("go left")


def test_every_model_decision_is_recorded() -> None:
    entries: list[dict[str, Any]] = []
    player = DecisionPlayer(
        ask=scripted(screen="gameplay"), record=lambda entry, image: entries.append(entry)
    )
    player.step(frame(10), INFO)
    player.step(frame(60), INFO)
    assert [e["step"] for e in entries] == [2]
    assert entries[0]["action"][0] == "sequence"


def test_menu_verdict_uses_the_shared_menu_skill() -> None:
    player = DecisionPlayer(ask=scripted(screen="menu"))
    player.step(frame(10), INFO)
    tool, _ = player.step(frame(60), INFO)
    assert tool in ("press_key", "click")
