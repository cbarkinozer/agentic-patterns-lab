import io
from typing import Any

from PIL import Image, ImageDraw

from explorer import profile
from steering_player import SteeringPlayer, direction_keys, heading, parse_roles

MOVES = profile("A game.", "Arrow keys move.")
INFO = {"description": "A game.", "controls": "Arrow keys move.", "width": 800, "height": 600}


def frame(offset: int) -> bytes:
    picture = Image.new("RGB", (800, 600))
    ImageDraw.Draw(picture).rectangle((offset, 80, offset + 120, 130), fill="white")
    buffer = io.BytesIO()
    picture.save(buffer, format="PNG")
    return buffer.getvalue()


def test_reads_roles_and_drops_none() -> None:
    reply = "**You:** the white square.\n- goal: the red circle\navoid: none\nnotes: hi"
    assert parse_roles(reply) == {"you": "the white square", "goal": "the red circle"}


def test_flees_a_near_threat_before_seeking_the_goal() -> None:
    assert heading((0.5, 0.5), (0.9, 0.5), (0.55, 0.5)) == (0.5 - 0.55, 0.0)
    assert heading((0.5, 0.5), (0.9, 0.5), (0.5, 0.9)) == (0.9 - 0.5, 0.0)
    assert heading((0.5, 0.5), None, None) is None


def test_keys_follow_the_heading() -> None:
    assert direction_keys((0.4, -0.3), MOVES, one_axis=False) == ["ArrowRight", "ArrowUp"]
    assert direction_keys((0.2, -0.3), MOVES, one_axis=True) == ["ArrowUp"]
    assert direction_keys((0.01, 0.01), MOVES, one_axis=False) == []


def test_moves_from_you_to_the_goal() -> None:
    def ask(state: str, asked: dict[str, Any], image: Image.Image) -> dict[str, Any]:
        del state, asked, image
        return {"screen": {"choice": "gameplay"}}

    def name(state: str, image: Image.Image) -> str:
        del state, image
        return "you: ship\ngoal: star"

    def find(image: Image.Image, thing: str) -> tuple[float, float]:
        del image
        return {"ship": (0.2, 0.8), "star": (0.8, 0.2)}[thing]

    player = SteeringPlayer(ask=ask, name=name, find=find)
    player.step(frame(0), INFO)  # the first decision probes the menu
    tool, params = player.step(frame(200), INFO)
    assert tool == "sequence"
    assert params["steps"][0]["keys"] == ["ArrowRight", "ArrowUp"]


def test_tries_the_other_axis_after_a_wall() -> None:
    player = SteeringPlayer(
        ask=lambda state, asked, image: {}, name=lambda state, image: "", find=lambda i, t: (0, 0)
    )
    turns = profile("A turn-based game.", "Arrow keys move one step per press.")
    found = {"you": (0.2, 0.2), "goal": (0.8, 0.5)}
    player._count = 1
    assert player._move(turns, found, (800, 600)) == ("press_key", {"key": "ArrowRight"})
    player._notice_walls(changed=0.0)
    assert player._move(turns, found, (800, 600)) == ("press_key", {"key": "ArrowDown"})
