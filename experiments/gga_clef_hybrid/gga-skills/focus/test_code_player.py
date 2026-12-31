from code_player import only_moves


def test_tells_a_bare_move_from_other_input() -> None:
    assert only_moves(("press_key", {"key": "ArrowUp"}))
    assert only_moves(("sequence", {"steps": [{"keys": [], "duration_ms": 200}]}))
    assert not only_moves(("press_key", {"key": "Space"}))
    assert not only_moves(("click", {"x": 1, "y": 2}))
    assert not only_moves(("sequence", {"steps": [{"keys": ["w"], "buttons": ["left"]}]}))
