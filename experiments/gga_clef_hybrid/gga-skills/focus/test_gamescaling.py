"""CPU-only checks of the GameScaling action grammar and GGA mapping."""

import unittest

from gamescaling import NO_OP, PREFILL, history_text, messages, parse, to_sequence

REPLY = "<think></think><|action_start|>100 -50 0 ; W LB ; W ; Space ; ; ; A<|action_end|>"


class ParseTest(unittest.TestCase):
    def test_round_trip(self):
        action = parse(REPLY)
        self.assertEqual(action, (100, -50, [["W", "LB"], ["W"], ["Space"], [], [], ["A"]]))
        self.assertEqual(parse(history_text(action)), action)

    def test_missing_groups_and_noop(self):
        self.assertEqual(parse("0 0 0 ; Up")[2], [["Up"], [], [], [], [], []])
        self.assertEqual(parse(NO_OP), (0, 0, [[], [], [], [], [], []]))
        self.assertIsNone(parse("<think> still thinking"))
        self.assertIsNone(parse("I will move left"))
        self.assertIsNone(parse("nan 0 0 ; W"))


class SequenceTest(unittest.TestCase):
    def test_taps_survive_and_mouse_is_relative(self):
        params, pointer = to_sequence(parse(REPLY), (800, 500), 1600, 1000)
        steps = params["steps"]
        self.assertEqual(pointer, (960, 450))
        self.assertEqual(len(steps), 4)
        self.assertEqual(steps[0]["keys"], ["w"])
        self.assertEqual(steps[0]["buttons"], ["left"])
        self.assertEqual([step["keys"] for step in steps[1:]], [["Space"], [], ["a"]])

    def test_keyboard_only_leaves_pointer_alone(self):
        params, pointer = to_sequence(parse("0 0 0 ; Left"), (5, 5), 1600, 1000)
        self.assertNotIn("x", params["steps"][0])
        self.assertEqual(pointer, (5, 5))

    def test_pointer_is_clamped(self):
        _, pointer = to_sequence((1000, -1000, [[]] * 6), (800, 500), 1600, 1000)
        self.assertEqual(pointer, (1599, 0))


class MessageTest(unittest.TestCase):
    def test_history_is_bounded_and_prefilled(self):
        turns = messages("system", [(i, NO_OP) for i in range(9)], 9)
        self.assertEqual(len(turns), 1 + 5 * 2 + 2)
        self.assertEqual(turns[1]["content"][1]["image"], 4)
        self.assertEqual(turns[-1]["content"][0]["text"], PREFILL)


if __name__ == "__main__":
    unittest.main()
