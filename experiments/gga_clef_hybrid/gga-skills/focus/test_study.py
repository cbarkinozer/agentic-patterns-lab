"""CPU-only checks of simultaneous keys, neutral release, and malformed output."""
import unittest

from study import decode_answers


class ActionsTest(unittest.TestCase):
    def test_diagonal_and_restart(self):
        value = decode_answers({"horizontal": {"choice": "right"}, "vertical": {"choice": "up"},
                                "restart": {"noul": .9}})
        self.assertEqual(value["steps"][0]["keys"], ["ArrowRight", "ArrowUp", "Space"])
        self.assertEqual(value["steps"][-1], {"keys": [], "duration_frames": 0})

    def test_neutral(self):
        value = decode_answers({"horizontal": {"choice": "neutral"}, "vertical": {"choice": "neutral"},
                                "restart": {"noul": .1}})
        self.assertEqual(value["steps"][0]["keys"], [])

    def test_invalid_choice(self):
        with self.assertRaises(ValueError):
            decode_answers({"horizontal": {"choice": "teleport"}})


if __name__ == "__main__":
    unittest.main()
