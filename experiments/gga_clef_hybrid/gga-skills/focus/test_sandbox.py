import pytest

from sandbox import after, load


def test_loads_a_template_and_an_own_function() -> None:
    assert callable(load("```python\nact = collect(goal='yellow', avoid='red')\n```"))
    program = load("def act(screen, memory):\n    return ('skip', {})")
    delayed = after(program, 2)
    memory: dict[str, int] = {}
    assert [delayed(None, memory) for _ in range(3)] == [None, None, ("skip", {})]


@pytest.mark.parametrize(
    "code",
    [
        "import os\nact = clicker()",
        "act = ().__class__",
        "def act(s, m):\n    while True: pass",
        "x = 1",
    ],
)
def test_refuses_what_could_leave_the_game_or_hang(code: str) -> None:
    with pytest.raises(ValueError):
        load(code)


def test_has_no_file_access() -> None:
    with pytest.raises(NameError):
        load("act = open('x')")
