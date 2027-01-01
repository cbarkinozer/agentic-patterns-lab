import io
import threading

from PIL import Image
import pytest

from fixer import PROTECT, FixingPlayer, Seen, failure
from optimizer import Version
from skills import Screen, Tracker

WAIT = "sequence", {"steps": [{"keys": [], "duration_ms": 200}]}
LEFT = "press_key", {"key": "ArrowLeft"}


@pytest.mark.parametrize(
    ("seen", "word"),
    [
        ([Seen(None, (0.5, 0.5))] * 10, "no move"),
        ([Seen(WAIT, (0.5, 0.5))] * 10, "only waits"),
        ([Seen(LEFT, None)] * 10, "not found"),
        ([Seen(LEFT, (0.5, 0.5))] * 10, "not moved"),
    ],
)
def test_names_what_is_visibly_wrong(seen: list[Seen], word: str) -> None:
    assert word in failure(seen, 0, moves=True)


def test_reads_the_game_first_and_tells_the_writer() -> None:
    asked: list[str] = []

    def write(text: str, pictures: list[Image.Image]) -> str:
        asked.append(text)
        return ""

    player = FixingPlayer(0, writer=write, reader=lambda text, picture: {"me": "black"})
    assert not player._due()
    player.screen = Screen([], (), (10, 10))
    player._ask("report", [Image.new("RGB", (10, 10))], None)
    assert asked == ["report\nWhat you read about this game: me: black."]


def test_the_read_game_pulls_a_ready_skill_without_writing() -> None:
    def write(text: str, pictures: list[Image.Image]) -> str:
        raise AssertionError("a template needs no writing")

    notes = {"skill": "shooter", "collect": "red", "me": "white"}
    player = FixingPlayer(0, writer=write, reader=lambda text, picture: notes)
    player.screen = Screen([], (), (10, 10))
    player._ask("report", [Image.new("RGB", (10, 10))], None)
    assert player._reply == "```python\nact = shooter(enemy='red')\n```"


@pytest.mark.parametrize(("head", "versions", "kept"), [("WATCH 20 KEEP", 1, 1), ("WATCH 20", 2, 0)])
def test_the_model_chooses_to_keep_or_change(head: str, versions: int, kept: int) -> None:
    player = FixingPlayer(0, writer=lambda text, pictures: "", code="act = None")
    player._thread = threading.Thread()
    player._reply = f"{head}\n```python\ndef act(screen, memory):\n    return screen.press('Space')\n```"
    player._adopt()
    assert (len(player.versions), player.kept, player.patience) == (versions, kept, 100)


def test_a_plain_failure_is_reviewed_at_once_and_only_once() -> None:
    player = FixingPlayer(0, writer=lambda text, pictures: "", code="act = None")
    player._window.extend([Seen(None, None)] * 20)
    player._since = 20
    assert player._due()
    assert not player._due()


def test_plays_whole_steps_from_menu_to_pushing_each_way() -> None:
    made = io.BytesIO()
    Image.new("RGB", (640, 400), (10, 10, 30)).save(made, "PNG")
    info = {"width": 640, "height": 400, "controls": "arrow keys", "description": ""}
    player = FixingPlayer(0, writer=lambda text, pictures: "", code="act = None")
    actions = [player.step(made.getvalue(), info) for _ in range(45)]
    keys = {k for tool, p in actions if tool == "sequence" for s in p["steps"] for k in s["keys"]}
    assert keys >= {"ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"}


def test_a_skill_that_gets_somewhere_is_left_alone() -> None:
    assert failure([Seen(LEFT, (0.1 * i, 0.5)) for i in range(10)], 0, moves=True) == ""
    assert failure([Seen(("click", {"x": 1, "y": 1}), None)] * 10, 0, moves=False) == ""


def test_starts_from_the_given_code_and_waits_for_a_full_window() -> None:
    player = FixingPlayer(0, writer=lambda text, pictures: "", code="act = None")
    assert [v.code for v in player.versions] == ["act = None"]
    assert not player._due()


def test_a_ready_skill_gets_a_fair_watch() -> None:
    player = FixingPlayer(writer=lambda text, pictures: "")
    player.versions.append(Version("act = follow_line()", 10))
    player._template_at = 10
    player._decisions, player._since = 60, 50
    player.patience = 20
    assert not player._due()
    player._decisions = 10 + PROTECT
    assert player._due()


def test_without_a_character_the_ready_skill_stays_out() -> None:
    player = FixingPlayer(writer=lambda text, pictures: "", reader=lambda text, pictures: {})
    player._moves, player.notes = True, {"skill": "shooter"}
    player._tracker = Tracker(("w",), (640, 400))
    assert not player._fits()
    player._tracker.ever = True
    assert player._fits()
