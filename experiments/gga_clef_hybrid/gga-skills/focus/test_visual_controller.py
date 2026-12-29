"""Image fixtures exercise menu handling and imminent obstacle avoidance."""
import json
import unittest

from PIL import Image, ImageDraw

from visual_controller import LineController


class VisualControllerTest(unittest.TestCase):
    def test_menu_uses_a_pulse(self):
        action, diagnostics = LineController().act(Image.new("RGB", (640, 640), "navajowhite"), 0)
        self.assertEqual(diagnostics["mode"], "menu")
        self.assertEqual(action["steps"][0], {"keys": ["Space"], "duration_frames": 1})
        self.assertEqual(action["steps"][1]["keys"], [])

    def test_clear_line_needs_no_movement(self):
        image = Image.new("RGB", (640, 640), "navajowhite")
        draw = ImageDraw.Draw(image)
        draw.rectangle((318, 64, 322, 575), fill="yellowgreen")
        draw.rectangle((304, 512, 335, 543), fill="dodgerblue")
        action, diagnostics = LineController().act(image, 1)
        self.assertEqual(diagnostics["mode"], "follow")
        self.assertEqual(action["steps"][0]["keys"], [])

    def test_falling_obstacle_causes_evasion(self):
        image = Image.new("RGB", (640, 640), "navajowhite")
        draw = ImageDraw.Draw(image)
        draw.rectangle((318, 64, 322, 575), fill="yellowgreen")
        draw.rectangle((304, 512, 335, 543), fill="dodgerblue")
        draw.rectangle((306, 450, 333, 477), fill="orange")
        action, diagnostics = LineController().act(image, 1)
        self.assertEqual(diagnostics["mode"], "follow")
        self.assertGreater(abs(diagnostics["target_x"]-320), 30)
        self.assertIn(action["steps"][0]["keys"], (["ArrowLeft"], ["ArrowRight"]))
        json.dumps({"action": action, "diagnostics": diagnostics})

    def test_compensates_for_already_scheduled_motion(self):
        image = Image.new("RGB", (640, 640), "navajowhite")
        draw = ImageDraw.Draw(image)
        draw.rectangle((318, 64, 322, 575), fill="yellowgreen")
        draw.rectangle((304, 512, 335, 543), fill="dodgerblue")
        controller = LineController()
        controller.pending_dx = 48
        action, diagnostics = controller.act(image, 1)
        self.assertEqual(diagnostics["execution_x"], 368)
        self.assertEqual(action["steps"][0]["keys"], ["ArrowLeft"])


if __name__ == "__main__":
    unittest.main()
