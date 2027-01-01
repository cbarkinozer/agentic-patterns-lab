from typing import Any

from PIL import Image, ImageDraw

from skills import Screen, Thing, Tracker, objects
from templates import collect, follow_line, grid, lanes


def picture(me: float = 0.2) -> Image.Image:
    made = Image.new("RGB", (640, 400), (16, 24, 40))
    draw = ImageDraw.Draw(made)
    draw.rectangle((me * 640 - 16, 184, me * 640 + 16, 216), fill="white")
    draw.ellipse((480, 90, 520, 130), fill=(250, 204, 21))
    return made


def test_splits_the_frame_into_coloured_things() -> None:
    assert sorted(t.colour for t in objects(picture())) == ["white", "yellow"]


def test_finds_me_as_what_moves_with_the_key() -> None:
    tracker = Tracker(("ArrowUp",), (640, 400))
    for index in range(4):
        screen = tracker.see(picture(0.2 + 0.05 * index))
        tracker.sent(screen.hold("right"))
    assert screen.me is not None and screen.me.colour == "white"


def test_a_read_colour_beats_what_merely_drifts() -> None:
    tracker = Tracker(("ArrowUp",), (640, 400), hint="yellow")
    screen = tracker.see(picture())
    assert screen.me is not None and screen.me.colour == "yellow"


def test_what_drifts_one_way_is_not_me() -> None:
    tracker = Tracker(("ArrowUp",), (640, 400))
    x, way = 0.3, "right"
    for index in range(12):
        made = Image.new("RGB", (640, 400), (16, 24, 40))
        draw = ImageDraw.Draw(made)
        draw.rectangle((x * 640 - 16, 184, x * 640 + 16, 216), fill="white")
        drift = 100 + 12 * index  # a pickup that always slides right
        draw.ellipse((drift, 50, drift + 40, 90), fill=(250, 204, 21))
        screen = tracker.see(made)
        way = "right" if index % 6 < 3 else "left"
        tracker.sent(screen.hold(way))
        x += 0.03 if way == "right" else -0.03
    assert tracker.sure and screen.me is not None and screen.me.colour == "white"


def test_a_thin_long_line_is_seen() -> None:
    made = Image.new("RGB", (640, 640), (253, 222, 170))
    ImageDraw.Draw(made).rectangle((318, 64, 322, 576), fill=(154, 205, 50))
    assert [t.colour for t in objects(made)] == ["green"]


def test_after_a_menu_me_is_known_again_by_its_looks() -> None:
    tracker = Tracker(("ArrowUp",), (640, 400))
    x = 0.3
    for index in range(12):
        way = "right" if index % 6 < 3 else "left"
        screen = tracker.see(picture(x))
        tracker.sent(screen.hold(way))
        x += 0.03 if way == "right" else -0.03
    assert tracker.sure
    menu = tracker.see(Image.new("RGB", (640, 400), (16, 24, 40)))
    assert menu.me is None
    again = tracker.see(picture(0.5))
    assert again.me is not None and again.me.colour == "white"


def test_one_of_many_look_alikes_is_never_proven_me() -> None:
    tracker = Tracker(("ArrowUp",), (640, 400))
    x = 0.1
    for index in range(12):
        made = Image.new("RGB", (640, 400), (16, 24, 40))
        for copy in range(6):
            left = int(x * 640) + copy * 70
            ImageDraw.Draw(made).rectangle((left, 184, left + 20, 204), fill="white")
        screen = tracker.see(made)
        way = "right" if index % 6 < 3 else "left"
        tracker.sent(screen.hold(way))
        x += 0.02 if way == "right" else -0.02
    assert not tracker.sure


def test_a_diagonal_drift_is_not_proven_by_neighbouring_pushes() -> None:
    tracker = Tracker(("ArrowUp",), (640, 400))
    for index in range(12):
        made = Image.new("RGB", (640, 400), (16, 24, 40))
        x, y = 500 - 12 * index, 300 - 9 * index  # a rock sliding up and left
        ImageDraw.Draw(made).ellipse((x, y, x + 40, y + 40), fill=(250, 204, 21))
        screen = tracker.see(made)
        tracker.sent(screen.hold("left") if index % 2 else screen.hold("left", "up"))
    assert not tracker.sure


def test_line_follower_returns_to_the_line_and_dodges_toward_a_pickup() -> None:
    me = Thing(0.3, 0.85, 0.05, 0.05, "black", 0.002)
    line = Thing(0.5, 0.5, 0.01, 0.9, "green", 0.008)
    act = follow_line(collect="blue", avoid="orange")
    assert _keys(act(_screen(line, me=me), {})) == ["ArrowRight"]
    on_line = Thing(0.5, 0.85, 0.05, 0.05, "black", 0.002)
    assert _keys(act(_screen(line, me=on_line), {})) == []
    hazard, pickup = _thing(0.5, 0.65, "orange"), _thing(0.3, 0.6, "blue")
    assert _keys(act(_screen(line, hazard, pickup, me=on_line), {})) == ["ArrowLeft"]


def _screen(*things: Thing, me: Thing) -> Screen:
    return Screen([me, *things], ("ArrowUp",), (640, 400), me)


def _thing(x: float, y: float, colour: str, vy: float = 0.0) -> Thing:
    return Thing(x, y, 0.05, 0.08, colour, 0.004, vy=vy)


def _keys(action: tuple[str, dict[str, Any]] | None) -> list[str]:
    assert action is not None
    return action[1]["steps"][0]["keys"]


def test_collect_heads_for_the_goal_and_backs_off_a_threat() -> None:
    me = _thing(0.5, 0.5, "white")
    goal = _thing(0.9, 0.5, "yellow")
    act = collect("yellow", avoid="red")
    assert _keys(act(_screen(goal, me=me), {})) == ["ArrowRight"]
    assert _keys(act(_screen(goal, _thing(0.55, 0.5, "red"), me=me), {})) == ["ArrowLeft"]


def test_lanes_steps_out_from_under_a_falling_thing() -> None:
    me = _thing(0.5, 0.9, "blue")
    rock = _thing(0.51, 0.5, "grey", vy=0.5)
    assert _keys(lanes(None, "grey")(_screen(rock, me=me), {}))


def test_grid_goes_round_a_wall() -> None:
    me = _thing(0.2, 0.5, "white")
    wall = Thing(0.3, 0.5, 0.06, 0.1, "grey", 0.006)
    goal = _thing(0.5, 0.5, "yellow")
    action = grid("yellow", wall="grey")(_screen(wall, goal, me=me), {"cell": 0.1})
    assert action is not None and action[1]["key"] in ("ArrowUp", "ArrowDown")


def test_an_action_asked_for_but_not_returned_still_happens() -> None:
    from skills import Screen, Thing, distance

    screen = Screen([], ("ArrowUp",), (640, 400))

    def forgetful(screen: Screen, memory: dict[str, object]) -> None:
        screen.press("Space")

    assert screen.run(forgetful, {}) == ("press_key", {"key": "Space"})
    assert screen.run(lambda s, m: None, {}) is None
    thing = Thing(0.3, 0.4, 0.1, 0.1, "red", 0.01)
    assert distance(thing, (0.0, 0.0)) == distance(thing.at, (0.0, 0.0))


def test_a_tiled_texture_does_not_hide_a_thin_sprite() -> None:
    made = Image.new("RGB", (1600, 1000), (10, 36, 62))
    draw = ImageDraw.Draw(made)
    for x in range(0, 800, 20):
        for y in range(0, 1000, 20):
            draw.rectangle((x, y, x + 14, y + 14), fill=(100, 140, 180))
    draw.rectangle((1200, 500, 1220, 540), outline=(240, 120, 40), width=5)
    things = objects(made)
    assert [t for t in things if t.colour == "orange" and abs(t.x - 0.756) < 0.02]


def two_tone(me: float) -> Image.Image:
    made = Image.new("RGB", (640, 400), (16, 24, 40))
    draw = ImageDraw.Draw(made)
    draw.rectangle((me * 640 - 16, 184, me * 640 + 16, 199), fill="white")
    draw.rectangle((me * 640 - 16, 200, me * 640 + 16, 216), fill=(250, 204, 21))
    return made


def test_parts_that_move_as_one_stay_one_thing_when_still() -> None:
    tracker = Tracker(("ArrowUp",), (640, 400))
    tracker.see(two_tone(0.2))
    tracker.see(two_tone(0.25))
    screen = tracker.see(two_tone(0.25))
    assert len(screen.things) == 1 and screen.things[0].h > 0.07


def test_a_line_whose_end_moves_is_not_me() -> None:
    tracker = Tracker(("ArrowUp",), (640, 400))
    for index, (key, top) in enumerate([("up", 100), ("up", 80), ("left", 80), ("down", 100), ("down", 120)] * 2):
        made = Image.new("RGB", (640, 400), (16, 24, 40))
        ImageDraw.Draw(made).rectangle((318, top, 322, 399), fill="white")
        screen = tracker.see(made)
        tracker.sent(screen.hold(key))
        assert index < 2 or not tracker.sure
