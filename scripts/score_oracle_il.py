"""Score hand-written ("oracle") Spec IL files against the real tasks.

Usage: PYTHONPATH=src uv run python scripts/score_oracle_il.py <dir with <task_id>.yaml> [-v]
"""

from __future__ import annotations

import sys
from pathlib import Path

from agentic_patterns_lab.domains.unit_test_generation.dataset import load_tasks
from agentic_patterns_lab.domains.unit_test_generation.experiment_config import DATASET_PATH
from agentic_patterns_lab.evaluation.mutation import run_mutation_analysis
from agentic_patterns_lab.evaluation.sandbox import run_generated_test
from agentic_patterns_lab.spec_il import SpecError, as_generation_text, compile_pytest, parse_spec
from agentic_patterns_lab.spec_il.consistency import check_consistency


def main(argv: list[str]) -> int:
    folder, verbose = Path(argv[0]), "-v" in argv
    tasks = {t.id: t for t in load_tasks(DATASET_PATH, unwrap_solution=True)}
    passed = killed = total_mut = 0
    files = sorted(folder.glob("*.yaml"))
    for f in files:
        t = tasks[f.stem]
        try:
            spec = parse_spec(f.read_text(encoding="utf-8"))
        except SpecError as exc:
            print(f"{f.stem} {t.dependency_level} INVALID IL: {exc.problems}")
            continue
        text = as_generation_text(compile_pytest(spec))
        r = run_generated_test(text, t.reference_module, t.func_name, require_focal_execution=True)
        m = run_mutation_analysis(r, text, t.reference_module, t.func_name)
        passed += int(r.passed)
        killed += m.mutants_killed
        total_mut += m.mutants_total
        cons = check_consistency(spec)
        print(f"{f.stem} {t.dependency_level} {t.func_name[:26]:26s} {r.reason:20s} "
              f"tests={r.tests_passed}/{r.tests_total} focal={r.focal_lines_covered}/"
              f"{r.focal_lines_total} mutants={m.mutants_killed}/{m.mutants_total}"
              + (f" consistency={cons}" if cons else ""))
        if verbose and not r.passed:
            print("   " + r.stdout_tail[-1500:].replace("\n", "\n   "))
    print(f"strict pass {passed}/{len(files)}; mutants killed {killed}/{total_mut}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
