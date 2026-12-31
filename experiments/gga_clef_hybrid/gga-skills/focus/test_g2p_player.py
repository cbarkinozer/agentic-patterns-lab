import pytest

from g2p_player import parse


def test_reads_keys_and_scales_coordinates() -> None:
    call = '<tool_call>{"name":"computer_use","arguments":{"action":"press_key","key":"w"}}</tool_call>'
    assert parse(call, 640, 400)[1]["steps"][0]["keys"] == ["w"]
    click = '<tool_call>{"arguments":{"action":"click","coordinate":[500,1000]}}</tool_call>'
    assert parse(click, 640, 400) == ("click", {"x": 320, "y": 399})
    with pytest.raises(ValueError):
        parse("I will move left", 640, 400)
