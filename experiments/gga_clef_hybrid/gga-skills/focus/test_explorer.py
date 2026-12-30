"""CPU-only checks of the game-agnostic player on synthetic frames."""

import io
import unittest

import numpy as np
from PIL import Image

from explorer import Explorer, camera_shift, moving_target, outlines, profile, regions



def jpeg(pixels: np.ndarray) -> bytes:
    out = io.BytesIO()
    Image.fromarray(pixels.astype(np.uint8)).save(out, "JPEG")
    return out.getvalue()


class ProfileTest(unittest.TestCase):
    def test_reads_inputs_from_the_brief(self):
        brief = profile("", "Use WASD or arrow keys, aim with the mouse. Press 'R' to restart.")
        self.assertIn("w", brief.moves)
        self.assertEqual(brief.restart, ("r",))
        self.assertTrue(brief.mouse and brief.aim and not brief.turn_based)


class VisionTest(unittest.TestCase):
    def test_finds_a_faint_outlined_button_below_a_panel(self):
        frame = np.zeros((100, 160), dtype=np.float32)
        frame[20:45, 40:120] = 25  # a dim panel
        for top in (60, 71):
            frame[top, 46:114] = 12  # button border, too faint for `regions`
        self.assertEqual(regions(frame * (frame == 12)), [])
        self.assertTrue(any(abs(x - 0.5) < 0.02 and 0.6 < y < 0.72 for x, y in outlines(frame)))

    def test_camera_shift_and_independent_motion(self):
        rng = np.random.default_rng(0)
        before = rng.uniform(0, 60, (100, 160)).astype(np.float32)
        after = np.roll(before, (3, -4), axis=(0, 1))
        self.assertEqual(camera_shift(before, after), (3, -4))
        after[20:25, 120:125] = 255.0
        target = moving_target(before, after)
        assert target is not None
        self.assertAlmostEqual(target[0], 0.77, delta=0.03)
        self.assertAlmostEqual(target[1], 0.23, delta=0.04)


class ExplorerTest(unittest.TestCase):
    def test_ignores_identity_and_stays_in_bounds(self):
        controls = "Click Play. Arrow keys scroll; press Q or W to build."
        image = jpeg(np.random.default_rng(1).uniform(0, 255, (100, 160, 3)))
        info = {"controls": controls, "description": "", "width": 160, "height": 100}
        named = {**info, "game_id": "x", "title": "y", "genre": "z"}
        first, second = Explorer(3), Explorer(3)
        for _ in range(120):
            tool, params = first.step(image, info)
            self.assertEqual((tool, params), second.step(image, named))
            for part in params.get("steps", [params]):
                self.assertLess(part.get("x", 0), 160)
                self.assertLess(part.get("y", 0), 100)


if __name__ == "__main__":
    unittest.main()
