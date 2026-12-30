from PIL import Image, ImageDraw

from snap import snap


def picture() -> Image.Image:
    made = Image.new("RGB", (640, 400), (20, 20, 40))
    ImageDraw.Draw(made).ellipse((300, 180, 340, 220), fill="red")
    return made


def test_moves_a_near_miss_onto_the_object() -> None:
    x, y = snap(picture(), (0.58, 0.55))
    assert abs(x - 0.5) < 0.02 and abs(y - 0.5) < 0.02


def test_keeps_a_guess_with_nothing_in_reach() -> None:
    assert snap(picture(), (0.1, 0.1)) == (0.1, 0.1)


def test_ignores_scenery() -> None:
    made = picture()
    ImageDraw.Draw(made).rectangle((0, 0, 200, 400), fill="white")
    assert snap(made, (0.2, 0.2)) == (0.2, 0.2)
