"""CPU-only checks of the survival timer and notebook solver extraction."""

import unittest

from public_games import GAMES, solver_sources, survival_seconds


class SurvivalTest(unittest.TestCase):
    def test_finished_battle_ignores_menu_time(self):
        frames = [(0.0, "menu"), (1.0, "battle"), (90.0, "battle"), (91.0, "results")]
        self.assertEqual(survival_seconds(frames), 90.0)

    def test_longest_and_unfinished_battle(self):
        frames = [(1.0, "battle"), (11.0, "results"), (20.0, "battle"), (50.0, "battle")]
        self.assertEqual(survival_seconds(frames), 30.0)

    def test_no_battle(self):
        self.assertEqual(survival_seconds([(5.0, "menu")]), 0.0)


class NotebookTest(unittest.TestCase):
    def test_every_public_game_has_a_solver(self):
        self.assertLessEqual(set(GAMES), set(solver_sources()))


if __name__ == "__main__":
    unittest.main()
