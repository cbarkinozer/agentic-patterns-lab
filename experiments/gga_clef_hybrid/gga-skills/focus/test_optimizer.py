import io

from PIL import Image, ImageDraw
import pytest

from optimizer import OptimizingPlayer, rehearse
from skills import Screen

INFO = {"description": "A game.", "controls": "Arrow keys move.", "width": 640, "height": 400}


def frame(offset: int) -> bytes:
    picture = Image.new("RGB", (640, 400), (10, 10, 30))
    ImageDraw.Draw(picture).rectangle((offset, 100, offset + 40, 140), fill="white")
    buffer = io.BytesIO()
    picture.save(buffer, format="PNG")
    return buffer.getvalue()


def test_the_written_skill_plays_and_is_revised() -> None:
    asked: list[str] = []

    def writer(text: str, pictures: list[Image.Image]) -> str:
        del pictures
        asked.append(text)
        if len(asked) == 2:
            return "```python\nimport os\n```"  # a bad revision
        return "```python\ndef act(screen, memory):\n    return screen.press('z')\n```"

    player = OptimizingPlayer(writer=writer, every=3)
    keys: list[object] = []
    for index in range(16):
        keys.append(player.step(frame(20 * index), INFO)[1].get("key"))
        if player._thread:
            player._thread.join()
    assert "z" in keys
    assert keys[-2:].count("z") >= 1  # the bad revision did not stop the skill
    assert player.versions[1].problem.startswith("ValueError")
    assert "could not be loaded" in asked[2]


@pytest.mark.parametrize("act", [lambda s, m: None, lambda s, m: "left", lambda s, m: s.gone])
def test_the_rehearsal_stops_a_useless_skill(act) -> None:
    screen = Screen([], ("ArrowUp",), (640, 400))
    with pytest.raises((ValueError, AttributeError)):
        rehearse(act, [screen])


def test_a_skill_that_scores_less_is_dropped_for_the_best_one() -> None:
    skills = iter("abcdefgh")
    scores = iter([0, 9, 9, 9, 9, 9, 9, 9, 9, 9, 9, 9, 9, 9])

    def writer(text: str, pictures: list[Image.Image]) -> str:
        del text, pictures
        return f"```python\ndef act(screen, memory):\n    return screen.press('{next(skills, 'z')}')\n```"

    player = OptimizingPlayer(writer=writer, judge=lambda _: float(next(scores, 9)), every=3)
    for index in range(20):
        player.step(frame(20 * (index % 10)), INFO)
        if player._thread:
            player._thread.join()
    assert player.best is not None and player.versions[0].gain is not None
    assert player.versions[0].gain > 0 and player.versions[1].gain == 0
    assert "'a'" in player.best[1]
