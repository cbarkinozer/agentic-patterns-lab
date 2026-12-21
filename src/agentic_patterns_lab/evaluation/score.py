"""Score a raw-generation jsonl file (from patterns/single_shot/run.py) with
the from-scratch sandbox and report Execution Pass@1, overall and broken down
by context tier and dependency level. Also reports static oracle-quality
(trivial/weak/strong/unknown, from this project's own paper's taxonomy) and
test-smell prevalence (8 classic smells, also from the paper) -- both purely
AST-based, no extra subprocess runs. Additionally runs bounded mutation
testing (from scratch, not Pynguin/any existing engine) on generations that
already pass -- cheap specifically because it's bounded to the passing
subset and capped mutants/function, not because mutation testing is cheap
in general; re-evaluate the cap before scaling past smoke-sample size.

Usage: PYTHONPATH=src uv run python -m agentic_patterns_lab.evaluation.score \\
    experiments/p00_lfm3-1.7b_smoke.jsonl
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from agentic_patterns_lab.domains.unit_test_generation.dataset import load_tasks
from agentic_patterns_lab.evaluation.mutation import run_mutation_analysis
from agentic_patterns_lab.evaluation.oracle_taxonomy import best_oracle_class, classify_oracles
from agentic_patterns_lab.evaluation.sandbox import extract_code_block, run_generated_test
from agentic_patterns_lab.evaluation.test_smells import SMELL_NAMES, analyze_test_code

DATASET_PATH = Path(
    "/Users/cbarkinozer/Documents/GitHub/slm_test_generation/TestEval/data/"
    "realworld-py-v2-tier-B.jsonl"
)
EXCLUDED_TASKS_PATH = (
    Path(__file__).resolve().parent.parent
    / "domains" / "unit_test_generation" / "excluded_tasks.json"
)


def load_excluded_task_ids() -> set[str]:
    return set(json.loads(EXCLUDED_TASKS_PATH.read_text())["tasks"])


def score_file(generations_path: Path, verdicts_path: Path | None = None) -> None:
    tasks = {t.id: t for t in load_tasks(DATASET_PATH)}
    rows = [json.loads(line) for line in generations_path.open() if line.strip()]

    verdicts_out = verdicts_path.open("w") if verdicts_path else None
    passed_count = 0
    by_tier: dict[str, Counter] = defaultdict(Counter)
    by_level: dict[str, Counter] = defaultdict(Counter)
    reason_counts: Counter = Counter()
    oracle_class_counts: Counter = Counter()  # among passing tests only
    nontrivial_passed_count = 0  # passed AND best oracle class in {WEAK, STRONG}
    smell_counts: Counter = Counter()
    analyzable_count = 0  # rows where a code block existed and parsed
    total_focal_covered = 0
    total_focal_lines = 0
    coverage_measured_count = 0
    total_mutants = 0
    total_mutants_killed = 0
    mutation_measured_count = 0  # rows where mutation testing actually ran (not skipped)
    excluded_ids = load_excluded_task_ids()
    excluded_rows = 0
    excluded_passed = 0
    sum_tests_passed = 0  # secondary per-test metric (micro-averaged)
    sum_tests_total = 0
    module_test_rates: list[float] = []  # macro: per-module fraction of tests passing

    for row in rows:
        task = tasks[row["task_id"]]
        result = run_generated_test(
            row["text"], task.reference_module, task.func_name, require_focal_execution=True
        )

        passed_count += int(result.passed)
        by_tier[row["tier"]]["total"] += 1
        by_tier[row["tier"]]["passed"] += int(result.passed)
        by_level[task.dependency_level]["total"] += 1
        by_level[task.dependency_level]["passed"] += int(result.passed)
        reason_counts[result.reason] += 1
        if row["task_id"] in excluded_ids:
            excluded_rows += 1
            excluded_passed += int(result.passed)
        if result.tests_total:
            sum_tests_passed += result.tests_passed
            sum_tests_total += result.tests_total
            module_test_rates.append(result.tests_passed / result.tests_total)

        if result.focal_lines_total:
            total_focal_covered += result.focal_lines_covered
            total_focal_lines += result.focal_lines_total
            coverage_measured_count += 1

        mutation = run_mutation_analysis(result, row["text"], task.reference_module, task.func_name)
        if mutation.skipped_reason is None:
            total_mutants += mutation.mutants_total
            total_mutants_killed += mutation.mutants_killed
            mutation_measured_count += 1

        oracle_class = None
        smells: dict[str, bool] = {}
        code_block = extract_code_block(row["text"])
        if code_block is not None:
            smells, _details, parseable = analyze_test_code(code_block, task.func_name)
            if parseable:
                analyzable_count += 1
                for name in SMELL_NAMES:
                    smell_counts[name] += int(smells.get(name, False))
                try:
                    sites = classify_oracles(code_block, {task.func_name})
                except SyntaxError:
                    sites = []
                best = best_oracle_class(sites)
                oracle_class = best.value if best else "NONE"
                if result.passed:
                    oracle_class_counts[oracle_class] += 1
                    if best is not None and best.value in {"WEAK", "STRONG"}:
                        nontrivial_passed_count += 1

        if verdicts_out:
            verdicts_out.write(json.dumps({
                "task_id": row["task_id"],
                "tier": row["tier"],
                "dependency_level": task.dependency_level,
                "passed": result.passed,
                "reason": result.reason,
                "finish_reason": row["finish_reason"],
                "oracle_class": oracle_class,
                "smells": [name for name in SMELL_NAMES if smells.get(name)],
                "focal_lines_covered": result.focal_lines_covered,
                "focal_lines_total": result.focal_lines_total,
                "tests_passed": result.tests_passed,
                "tests_total": result.tests_total,
                "excluded_task": row["task_id"] in excluded_ids,
                "mutants_total": mutation.mutants_total,
                "mutants_killed": mutation.mutants_killed,
                "mutation_score": mutation.mutation_score,
                # Efficiency, carried through from the raw generation so the
                # cross-run comparison can show quality-vs-cost without
                # re-reading the generation files. wall_clock_seconds is the
                # per-task total (summed across every node for multi-step
                # patterns), so it captures a pattern's call-count cost, not
                # just raw decode speed; generation_tps is raw decode speed.
                "generation_tokens": row.get("generation_tokens"),
                "generation_tps": row.get("generation_tps"),
                "wall_clock_seconds": row.get("wall_clock_seconds"),
            }) + "\n")

    if verdicts_out:
        verdicts_out.close()

    total = len(rows)
    print(f"\n=== {generations_path.name}: {total} generations scored ===")
    print(f"Execution Pass@1 (overall): {passed_count}/{total} = {passed_count/total:.1%}")
    kept = total - excluded_rows
    if excluded_rows and kept:
        print(f"Execution Pass@1 (excluding {excluded_rows} rows of known-broken tasks): "
              f"{passed_count - excluded_passed}/{kept} = {(passed_count - excluded_passed)/kept:.1%}")
    if sum_tests_total:
        print(f"Per-test pass rate (secondary; strict focal/no-real-pass rules not applied "
              f"per test): {sum_tests_passed}/{sum_tests_total} tests = "
              f"{sum_tests_passed/sum_tests_total:.1%}; mean per module = "
              f"{sum(module_test_rates)/len(module_test_rates):.1%} over {len(module_test_rates)} modules")
    print()

    print("By tier:")
    for tier in sorted(by_tier):
        c = by_tier[tier]
        print(f"  {tier}: {c['passed']}/{c['total']} = {c['passed']/c['total']:.1%}")

    print("By dependency level:")
    for level in sorted(by_level):
        c = by_level[level]
        print(f"  {level}: {c['passed']}/{c['total']} = {c['passed']/c['total']:.1%}")

    print("Failure reasons (incl. 'pass' for successes):")
    for reason, count in reason_counts.most_common():
        print(f"  {reason}: {count}")

    print(f"\nNon-trivial Pass@1 (passed AND oracle class is WEAK/STRONG, static, no "
          f"mutation testing): {nontrivial_passed_count}/{total} = {nontrivial_passed_count/total:.1%}")
    print("Oracle class among passing tests (paper's taxonomy, static approximation):")
    for cls in ("STRONG", "WEAK", "TRIVIAL", "UNKNOWN", "NONE"):
        if oracle_class_counts[cls]:
            print(f"  {cls}: {oracle_class_counts[cls]}/{passed_count}")

    print(f"\nTest smell prevalence (of {analyzable_count} parseable generations):")
    for name in SMELL_NAMES:
        if analyzable_count:
            print(f"  {name}: {smell_counts[name]}/{analyzable_count} = {smell_counts[name]/analyzable_count:.1%}")

    if coverage_measured_count:
        print(f"\nFocal-function line coverage (mean over {coverage_measured_count} generations "
              f"with measurable coverage, both passing and failing):")
        print(f"  {total_focal_covered}/{total_focal_lines} lines = "
              f"{total_focal_covered/total_focal_lines:.1%}")

    if mutation_measured_count:
        print(f"\nMutation score (from-scratch, bounded to {mutation_measured_count} passing "
              f"generations with mutable sites, max {total_mutants/mutation_measured_count:.1f} "
              f"mutants/generation avg):")
        print(f"  {total_mutants_killed}/{total_mutants} mutants killed = "
              f"{total_mutants_killed/total_mutants:.1%}")
    skipped_baseline = passed_count - mutation_measured_count
    if skipped_baseline or (passed_count and not mutation_measured_count):
        print(f"  ({passed_count - mutation_measured_count} passing generations had no mutable "
              f"sites or were otherwise skipped -- not counted above)")


def main() -> None:
    generations_path = Path(sys.argv[1])
    verdicts_path = generations_path.with_suffix(".verdicts.jsonl")
    score_file(generations_path, verdicts_path)
    print(f"\nPer-row verdicts written to {verdicts_path}")


if __name__ == "__main__":
    sys.exit(main())
