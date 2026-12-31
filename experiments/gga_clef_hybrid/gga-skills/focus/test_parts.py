from parts import chase, combine, dodge, flee, shoot, use
import sandbox
from skills import Screen, Thing


def thing(x: float, y: float, colour: str, vx: float = 0.0) -> Thing:
    return Thing(x, y, 0.05, 0.08, colour, 0.004, vx=vx)


def screen(*things: Thing) -> Screen:
    me = thing(0.5, 0.5, "white")
    return Screen([me, *things], ("ArrowUp",), (640, 400), me)


def test_moving_aiming_and_firing_go_in_one_input() -> None:
    act = combine(chase("yellow"), flee("red"), shoot("red"))
    action = act(screen(thing(0.9, 0.5, "yellow"), thing(0.5, 0.56, "red")), {})
    assert action is not None
    step = action[1]["steps"][0]
    assert step["buttons"] == ["left"] and {"ArrowUp", "ArrowRight"} <= set(step["keys"])
    assert (step["x"], step["y"]) == (320, 224)


def test_dodge_steps_across_the_path_of_an_incoming_thing() -> None:
    action = combine(dodge("grey"))(screen(thing(0.2, 0.5, "grey", vx=0.6)), {})
    assert action is not None
    assert action[1]["steps"][0]["keys"] in (["ArrowUp"], ["ArrowDown"])
    assert combine(dodge("grey"))(screen(thing(0.8, 0.5, "grey", vx=0.6)), {}) is None


def test_use_presses_only_within_reach_and_a_written_line_loads() -> None:
    assert combine(use("brown"))(screen(thing(0.9, 0.5, "brown")), {}) is None
    act = sandbox.load('```python\nact = combine(chase("brown"), use("brown"))\n```')
    action = act(screen(thing(0.56, 0.5, "brown")), {})
    assert action is not None and "Space" in action[1]["steps"][0]["keys"]


def test_an_extra_argument_and_a_whole_skill_inside_combine_work() -> None:
    act = sandbox.load('act = combine(shoot("red", weight=2))')
    assert act(screen(thing(0.9, 0.5, "red")), {}) is not None
    stepped = sandbox.load('act = combine(grid("yellow"))')(screen(thing(0.9, 0.5, "yellow")), {})
    assert stepped is not None
