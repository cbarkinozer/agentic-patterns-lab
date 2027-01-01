"""How far do the skill templates get when a person picks one per game? CPU, real time.

The picks below are per game, so this is a ceiling for the skills, not a general
player: the question is what a model could reach if it chose well.

  python template_study.py --harness DIR --output DIR --suite set1 --seeds 0 1 2
"""

import argparse
import json
import os
from pathlib import Path
import sys

from code_player import CodePlayer
from fixer import FixingPlayer
from g2p_player import ModelPlayer
import heldout
import llm_writer
from optimizer import OptimizingPlayer
import public_games
import sandbox
import templates

PICKS: dict[str, templates.Program] = {
    "gem_run": templates.collect("yellow", avoid="red"),
    "balloon_pop": templates.clicker(),
    "rock_rain": templates.lanes(None, "grey"),
    "step_maze": templates.grid("cyan", wall="grey"),
    "fish_feast": templates.collect("green", avoid="purple"),
    "mole_patch": templates.clicker("pink", smallest=0.0001),
    "apple_catch": templates.lanes("red", "black"),
    "star_floor": templates.grid("yellow", avoid="red"),
    "asteroid_capitalist": templates.shooter("red"),
    "off_line": templates.lanes("blue", "orange"),
}
SUITES = {
    "set1": tuple(heldout.GAMES),
    "set2": tuple(heldout.SET2),
    "public": ("asteroid_capitalist", "off_line", "blarglike", "cavebots"),
}


def prepare(harness: Path, output: Path, *, held: bool) -> None:
    """Make the games importable and their scores readable for this process."""
    output.mkdir(parents=True, exist_ok=True)
    root = heldout.install(harness, output) if held else harness
    package = output / "solver-source" / "solvers"
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text("")
    (package / "cavebots.py").write_text(public_games.solver_sources()["cavebots"])
    sys.path[:0] = [str(root), str(package.parent)]
    os.environ["GGA_HEADLESS"] = "1"
    os.environ.pop("GGA_BASELINE_SEED", None)
    from gga import browser

    import study

    browser.CHROMIUM_ARGS.append("--use-angle=swiftshader")
    study.install_public_score_reader(output / "reader-helper")
    if held:
        heldout.register_readers(root)
    else:
        public_games.install_readers()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--games", nargs="+", help="only these games of the suite")
    parser.add_argument("--suite", choices=SUITES, required=True)
    parser.add_argument("--minutes", type=float, default=2)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0])
    parser.add_argument("--programs", type=Path, help="replies.json written by a model")
    parser.add_argument("--mode", choices=("quick", "think"), default="quick")
    parser.add_argument("--direct", action="store_true", help="the served model plays")
    parser.add_argument("--optimize", action="store_true", help="the served model writes and revises")
    parser.add_argument("--fix", action="store_true", help="the served model repairs --programs")
    parser.add_argument("--learn", action="store_true", help="read the game, write, repair")
    parser.add_argument("--ready", action="store_true", help="with --learn: never rewrite")
    parser.add_argument("--explorer", action="store_true", help="the baseline: no skill at all")
    args = parser.parse_args()
    replies = json.loads(args.programs.read_text()) if args.programs else None
    prepare(args.harness, args.output, held=args.suite != "public")
    results = []
    for game_id in args.games or SUITES[args.suite]:
        for seed in args.seeds:
            folder = args.output / f"{game_id}-template-s{seed}"
            folder.mkdir(exist_ok=True)
            program, failure, wrote = None if args.explorer else PICKS.get(game_id), "", 0.0
            if replies is not None:
                reply = replies[f"{game_id}|{args.mode}"]
                wrote = reply["seconds"]
                try:
                    program = sandbox.after(sandbox.load(reply["reply"]), int(wrote * 5))
                except (SyntaxError, ValueError, NameError, TypeError) as error:
                    program, failure = None, f"{type(error).__name__}: {error}"
            if args.learn:
                player = FixingPlayer(
                    seed, writer=llm_writer.write, reader=llm_writer.read_game,
                    judge=llm_writer.read_score, rewrite=not args.ready,
                )
            elif args.fix:
                code = sandbox.code_block(replies[f"{game_id}|{args.mode}"]["reply"])
                player = FixingPlayer(
                    seed, program=program, writer=llm_writer.write, code=code, grace=int(wrote * 5)
                )
            elif args.direct:
                player = ModelPlayer()
            elif args.optimize:
                player = OptimizingPlayer(seed, writer=llm_writer.write, opener=llm_writer.pick, judge=llm_writer.read_score)
            else:
                player = CodePlayer(seed, program=program)
            result = public_games.episode(
                game_id, "template", seed, args.minutes, folder, generic=player
            )
            errors = [failure] if failure else player.errors[:3]
            if isinstance(player, ModelPlayer):
                wrote = sorted(player.seconds)[len(player.seconds) // 2]  # per action
            result |= {"used": player.used, "program_errors": errors, "wrote_s": wrote}
            if isinstance(player, FixingPlayer):
                result["complaints"] = player.complaints
                result["notes"] = player.notes
                result["kept"] = player.kept
            if isinstance(player, OptimizingPlayer):
                result["versions"] = [vars(v) for v in player.versions]
            results.append(result)
            (args.output / "results.json").write_text(json.dumps(results, indent=2))
            print("RESULT", json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
