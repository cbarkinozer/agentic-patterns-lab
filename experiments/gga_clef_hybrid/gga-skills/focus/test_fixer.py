import pytest

from fixer import FixingPlayer, Seen, failure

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


def test_a_skill_that_gets_somewhere_is_left_alone() -> None:
    assert failure([Seen(LEFT, (0.1 * i, 0.5)) for i in range(10)], 0, moves=True) == ""
    assert failure([Seen(("click", {"x": 1, "y": 1}), None)] * 10, 0, moves=False) == ""


def test_starts_from_the_given_code_and_waits_for_a_full_window() -> None:
    player = FixingPlayer(0, writer=lambda text, pictures: "", code="act = None")
    assert [v.code for v in player.versions] == ["act = None"]
    assert not player._due()
