"""Grade code-generation rows with hidden tests (Spec IL, never shown to any arm).

Each row's method is spliced into the task's real module in place of the reference
method; the hidden IL is compiled and run against it. Solved = every hidden test
passes and the generated method actually ran.

Usage: PYTHONPATH=src uv run python scripts/score_codegen.py <rows.jsonl> [...]
       (several files: also prints paired win/loss counts between the first and each other)
Hidden tests: experiments/spec_il_pilot/codegen_inputs/hidden/<task_id>.yaml
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from math import comb
from pathlib import Path

from agentic_patterns_lab.domains.unit_test_generation.dataset import load_tasks
from agentic_patterns_lab.domains.unit_test_generation.experiment_config import DATASET_PATH
from agentic_patterns_lab.evaluation.sandbox import run_generated_test
from agentic_patterns_lab.patterns.spec_first.codegen import owner_of, splice
from agentic_patterns_lab.spec_il import as_generation_text, compile_pytest, parse_spec

HIDDEN = Path("experiments/spec_il_pilot/codegen_inputs/hidden")


def sign_test_p(wins: int, losses: int) -> float:
    n, k = wins + losses, min(wins, losses)
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2**n)


def grade(path: Path, tasks: dict, hidden: dict[str, str]) -> dict[str, bool]:
    rows = [json.loads(line) for line in path.open() if line.strip()]
    solved: dict[str, bool] = {}
    reasons: Counter[str] = Counter()
    by_level: dict[str, Counter[str]] = defaultdict(Counter)
    partial = []
    for row in rows:
        t = tasks[row["task_id"]]
        if t.id not in hidden:
            continue
        spliced = splice(t.reference_module, owner_of(t.reference_module, t.func_name),
                         t.func_name, row["text"])
        if spliced is None:
            ok, reason, frac = False, "no_method", 0.0
        else:
            r = run_generated_test(hidden[t.id], spliced, t.func_name, require_focal_execution=True)
            ok, reason = r.passed, r.reason
            frac = (r.tests_passed or 0) / r.tests_total if r.tests_total else 0.0
        solved[t.id] = ok
        reasons[reason] += 1
        by_level[t.dependency_level]["n"] += 1
        by_level[t.dependency_level]["ok"] += int(ok)
        partial.append(frac)
    n = len(solved)
    print(f"\n{path.name}: solved {sum(solved.values())}/{n}"
          f" = {sum(solved.values()) / max(n, 1):.0%}; mean hidden tests passed "
          f"{sum(partial) / max(len(partial), 1):.0%}")
    print("  by level: " + "  ".join(f"{lv} {c['ok']}/{c['n']}" for lv, c in sorted(by_level.items())))
    print("  outcomes: " + ", ".join(f"{k}={v}" for k, v in reasons.most_common()))
    return solved


def main(argv: list[str]) -> int:
    tasks = {t.id: t for t in load_tasks(DATASET_PATH, unwrap_solution=True)}
    hidden = {f.stem: as_generation_text(compile_pytest(parse_spec(f.read_text(encoding="utf-8"))))
              for f in sorted(HIDDEN.glob("*.yaml"))}
    print(f"hidden test files: {len(hidden)}")
    results = [(Path(p), grade(Path(p), tasks, hidden)) for p in argv]
    if len(results) > 1:
        base_name, base = results[0][0].name, results[0][1]
        print(f"\npaired vs {base_name} (tasks in both):")
        for name, other in ((p.name, s) for p, s in results[1:]):
            common = base.keys() & other.keys()
            wins = sum(other[i] and not base[i] for i in common)
            losses = sum(base[i] and not other[i] for i in common)
            print(f"  {name}: +{wins} / -{losses} on {len(common)} tasks, "
                  f"net {wins - losses:+d} ({(wins - losses) / max(len(common), 1):+.0%}), "
                  f"sign test p={sign_test_p(wins, losses):.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
