from PIL import Image

from spatial_probe import STYLES, Questions, evaluate, first_option, frames


def test_a_constant_answer_scores_at_chance() -> None:
    def constant(state: str, asked: Questions, image: Image.Image) -> dict[str, str]:
        del state, image
        return {name: next(iter(q["criteria"])) for name, q in asked.items()}

    summary, _ = evaluate(constant, frames())
    for style in STYLES:
        assert summary["locate.side"][style] == 1 / 3
        assert summary["locate.cell"][style] == 1 / 9
        assert summary["told.horizontal"][style] <= 0.67
    assert summary["told.horizontal"]["top_share"] == 1.0


def test_the_drawn_circle_is_where_the_truth_says() -> None:
    for _, picture, truth in frames():
        width, height = picture.size
        pixels = picture.load()
        assert pixels is not None
        red = [
            (x, y)
            for x in range(0, width, 4)
            for y in range(0, height, 4)
            if pixels[x, y] == (230, 40, 40)
        ]
        x = sum(p[0] for p in red) / len(red)
        y = sum(p[1] for p in red) / len(red)
        assert truth["side"] == ("left", "centre", "right")[int(x * 3 / width)]
        assert truth["height"] == ("top", "middle", "bottom")[int(y * 3 / height)]


def test_reads_the_first_option_in_a_reply() -> None:
    cells = ["top left", "top centre", "left"]
    assert first_option("The top left, not the left.", cells) == "top left"
    assert first_option("no idea", cells) == "none"
