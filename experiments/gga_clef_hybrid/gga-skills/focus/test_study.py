"""CPU-only checks of simultaneous keys, neutral release, and malformed output."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from study import decode_answers, episode, questions


class ActionsTest(unittest.TestCase):
    def test_diagonal_and_restart(self):
        value = decode_answers({"horizontal": {"choice": "right"}, "vertical": {"choice": "up"},
                                "restart": {"noul": .9}})
        self.assertEqual(value["steps"][0]["keys"], ["ArrowRight", "ArrowUp", "Space"])
        self.assertEqual(value["steps"][0]["duration_frames"], 1)
        self.assertEqual(value["steps"][1], {"keys": ["ArrowRight", "ArrowUp"], "duration_frames": 3})
        self.assertEqual(value["steps"][-1], {"keys": [], "duration_frames": 0})

    def test_neutral(self):
        value = decode_answers({"horizontal": {"choice": "neutral"}, "vertical": {"choice": "neutral"},
                                "restart": {"noul": .1}})
        self.assertEqual(value["steps"][0]["keys"], [])

    def test_invalid_choice(self):
        with self.assertRaises(ValueError):
            decode_answers({"horizontal": {"choice": "teleport"}})

    def test_exclusive_schema_preserves_restarts(self):
        schema = questions("exclusive")
        self.assertEqual(set(schema), {"movement", "restart"})
        action = decode_answers({"movement": {"choice": "up"}, "restart": {"noul": .9}})
        self.assertEqual(action["steps"][0]["keys"], ["ArrowUp", "Space"])
        self.assertEqual(action["steps"][1]["keys"], ["ArrowUp"])

    def test_episode_reads_score_only_after_stop(self):
        from PIL import Image

        image = io.BytesIO()
        Image.new("RGB", (2, 2)).save(image, format="JPEG")

        class GameDouble:
            def __init__(self, name):
                self.finished = False
                self.stopped = False
                self.driver_error = None

            def initialize(self, config):
                self.config = config

            def is_terminal(self):
                return self.finished

            def get_observation(self):
                return SimpleNamespace(image=image.getvalue(), elapsed_s=.2,
                                       info={"width": 640, "height": 640, "description": "Public rules",
                                             "controls": "Arrows and Space"}, held={}, last_action={})

            def handle_tool(self, tool, params):
                self.finished = True
                return {"ok": True}

            def stop(self):
                self.stopped = True

            def get_score(self):
                if not self.stopped:
                    raise AssertionError("Score read before stopping")
                return .25

            @property
            def best_value(self):
                if not self.stopped:
                    raise AssertionError("Privileged value read during play")
                return 195.25

            @property
            def render_stats(self):
                return {"game_s": 60}

        states = []

        def infer(state, questions, media):
            states.append(state)
            return {"answers": {"horizontal": {"choice": "right"}, "vertical": {"choice": "neutral"},
                                "restart": {"noul": 0}}}

        modules = {"torch": SimpleNamespace(inference_mode=contextlib.nullcontext,
                                            cuda=SimpleNamespace(synchronize=lambda: None)),
                   "gga.game": SimpleNamespace(Game=GameDouble),
                   "gga.protocol": SimpleNamespace(EpisodeEnded=EOFError, validate=lambda *args: None)}
        with tempfile.TemporaryDirectory() as directory, patch.dict("sys.modules", modules):
            result = episode(SimpleNamespace(system_one=infer), 1, 1, Path(directory))
            saved = json.loads((Path(directory) / "repeat-1/result.json").read_text())
        self.assertEqual(result["normalized_score"], .25)
        self.assertEqual(saved["render_stats"]["game_s"], 60)
        self.assertEqual(result["decisions"], 1)
        self.assertEqual(set(states[0]), {"description", "controls", "instruction", "elapsed_s", "held", "previous_action"})


if __name__ == "__main__":
    unittest.main()
