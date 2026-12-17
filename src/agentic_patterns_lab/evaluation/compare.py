"""Cross-run comparison. Two things that are deliberately kept separate:

1. A single QUALITY index, built by rank aggregation (not a weighted sum of
   raw values -- those live on unrelated scales: coverage is a %, smells a
   count, assertion strength ordinal, so averaging them raw would smuggle in
   an arbitrary normalization). For each metric every run gets a rank (ties
   averaged, 1 = best); the index is a *priority-weighted* sum of those ranks.
   The weights are NOT fitted to any dataset (we have none to tune on) -- they
   are just the stated importance ORDER turned into the simplest descending
   integers: pass_at_1 > coverage > mutation_score > assertion_strength >
   (low) smells, weighted 5..1. So the index commits only to the order of
   importance, never to magnitudes. Lower index = better overall.

2. SPEED, held out of the index on purpose. "10x slower for 1% better" is a
   magnitude argument, and rank aggregation throws magnitudes away (10x slower
   and 1% faster are both merely "rank 2"), so folding speed into the index
   would hide exactly the trade-off worth seeing. Instead speed is reported as
   its own axis (raw decode TPS and -- the one that captures a pattern's
   call-count cost -- mean wall-clock seconds per task), and runs are flagged
   by whether they sit on the quality-vs-cost Pareto frontier.

A note on conditional metrics: coverage / mutation / assertion strength /
smells are all computed only over generations that pass (or, for coverage,
that are measurable). Each model passes a *different*, often small set of
tasks, so those numbers are meaningless without their denominator -- a great
mutation score over 2 passing tasks is not robustness. Every such metric is
therefore printed with the `n` it was computed over.

Mutation and coverage are MICRO-averaged (pool the mutants/lines across
tasks: total killed / total generated), never a mean of per-task percentages
-- otherwise a lucky 1-killed-of-1 task would count as much as a 20-of-20 one
(the survivorship/denominator distortion). Micro-averaging only cures that
*within* a run, though; across runs the conditional metrics still rest on
different passing sets, so they are ALSO re-reported on the common subset of
tasks every run passes (`common_subset_metrics`) -- the true survivorship
control. That shared set is usually small, and its size is itself a finding.

Reads already-scored *.verdicts.jsonl files (produced by score.py) -- no
sandbox re-execution needed, just aggregation.

Usage: PYTHONPATH=src uv run python -m agentic_patterns_lab.evaluation.compare \\
    experiments/p00_lfm3-1.7b_smoke.verdicts.jsonl \\
    experiments/p00_qwen3.5-4b_smoke.verdicts.jsonl \\
    experiments/p00_gemma-4-e2b-it_smoke.verdicts.jsonl
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# (metric key, higher_is_better, priority weight). The weights ARE the stated
# importance order, nothing more: descending integers, no tuning. Speed is
# intentionally absent -- see the module docstring.
_INDEX_METRICS: list[tuple[str, bool, int]] = [
    ("pass_at_1", True, 5),
    ("coverage", True, 4),
    ("mutation_score", True, 3),
    ("assertion_strength", True, 2),
    ("mean_smells", False, 1),  # lower is better
]

# A passing test's oracle class -> a strength score in [0, 1], so "assertion
# strength" is a single axis distinct from pass rate (pass rate already gates
# it). STRONG asserts exact behavior, WEAK asserts something loose, TRIVIAL/
# none asserts nothing meaningful.
_ORACLE_STRENGTH = {"STRONG": 1.0, "WEAK": 0.5, "TRIVIAL": 0.0, "UNKNOWN": 0.0, "NONE": 0.0}


def _load_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


def aggregate(rows: list[dict]) -> dict[str, float | int | None]:
    total = len(rows)
    passed_rows = [r for r in rows if r["passed"]]

    cov_rows = [r for r in rows if r.get("focal_lines_total")]
    lines_covered = sum(r["focal_lines_covered"] for r in cov_rows)
    lines_total = sum(r["focal_lines_total"] for r in cov_rows)

    mut_rows = [r for r in rows if (r.get("mutants_total") or 0) > 0]
    mutants_total = sum(r["mutants_total"] for r in mut_rows)
    mutants_killed = sum(r["mutants_killed"] for r in mut_rows)

    nontrivial_passed = sum(1 for r in passed_rows if r.get("oracle_class") in {"WEAK", "STRONG"})

    strengths = [_ORACLE_STRENGTH.get(r.get("oracle_class") or "NONE", 0.0) for r in passed_rows]

    tps = [r["generation_tps"] for r in rows if r.get("generation_tps") is not None]
    wall = [r["wall_clock_seconds"] for r in rows if r.get("wall_clock_seconds") is not None]

    return {
        "pass_at_1": len(passed_rows) / total if total else None,
        "coverage": (lines_covered / lines_total) if lines_total else None,
        "mutation_score": (mutants_killed / mutants_total) if mutants_total else None,
        "assertion_strength": (sum(strengths) / len(strengths)) if strengths else None,
        "nontrivial_pass_at_1": nontrivial_passed / total if total else None,
        "mean_smells": sum(len(r.get("smells") or []) for r in rows) / total if total else None,
        # denominators, so every conditional metric is read with its n
        "n_total": total,
        "n_passed": len(passed_rows),
        "n_coverage": len(cov_rows),
        "n_mutation_tasks": len(mut_rows),
        "n_mutants": mutants_total,
        # speed (separate axis, not in the index)
        "mean_generation_tps": (sum(tps) / len(tps)) if tps else None,
        "mean_wall_clock_seconds": (sum(wall) / len(wall)) if wall else None,
    }


def _rank(values: list[float], higher_is_better: bool) -> list[float]:
    """1-indexed rank per value, ties given the average of the tied
    positions (standard rank-aggregation tie handling)."""
    order = sorted(range(len(values)), key=lambda i: values[i], reverse=higher_is_better)
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg_rank = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg_rank
        i = j + 1
    return ranks


def _quality_index(ranks_by_metric: dict[str, list[float]], i: int) -> float:
    """Priority-weighted sum of a run's ranks. Lower = better."""
    return sum(w * ranks_by_metric[m][i] for m, _, w in _INDEX_METRICS)


def _pareto_frontier(indices: list[float], costs: list[float]) -> list[bool]:
    """A run is on the frontier unless another run is at least as good on both
    quality (lower index) and cost (lower wall-clock) and strictly better on
    one. Runs with no cost measured are treated as on the frontier (can't be
    shown dominated)."""
    n = len(indices)
    on = [True] * n
    for i in range(n):
        if costs[i] is None:
            continue
        for j in range(n):
            if i == j or costs[j] is None:
                continue
            better_eq = indices[j] <= indices[i] and costs[j] <= costs[i]
            strictly = indices[j] < indices[i] or costs[j] < costs[i]
            if better_eq and strictly:
                on[i] = False
                break
    return on


def common_subset_metrics(
    rows_by_name: dict[str, list[dict]],
) -> tuple[list[str], dict[str, dict]]:
    """Recompute the conditional metrics on the set of tasks EVERY run passes,
    so mutation / assertion / coverage are compared on the *same* functions.

    This is the survivorship control. Micro-averaging only fixes the
    small-denominator distortion *within* a run; it does nothing about the fact
    that each model passes a different, differently-hard set of tasks, so a
    stronger model gets graded on a harder passing curve (it can look worse on a
    conditional metric precisely because it passed more/harder tasks). Fixing
    that needs a shared task set, not a cleverer average. The shared set is
    often small (it shrinks as runs diverge), so the count n is the headline --
    a survivorship-controlled number over 1-2 tasks is not evidence, and the
    caller is expected to say so."""
    names = list(rows_by_name)
    passed_ids = [{r["task_id"] for r in rows_by_name[n] if r["passed"]} for n in names]
    shared = sorted(set.intersection(*passed_ids)) if passed_ids else []
    out: dict[str, dict] = {}
    for n in names:
        rows = [r for r in rows_by_name[n] if r["task_id"] in shared]
        mt = sum(r.get("mutants_total") or 0 for r in rows)
        mk = sum(r.get("mutants_killed") or 0 for r in rows)
        strengths = [_ORACLE_STRENGTH.get(r.get("oracle_class") or "NONE", 0.0) for r in rows]
        cov_rows = [r for r in rows if r.get("focal_lines_total")]
        cov_c = sum(r["focal_lines_covered"] for r in cov_rows)
        cov_t = sum(r["focal_lines_total"] for r in cov_rows)
        out[n] = {
            "mutation_score": (mk / mt) if mt else None,
            "assertion_strength": (sum(strengths) / len(strengths)) if strengths else None,
            "coverage": (cov_c / cov_t) if cov_t else None,
            "n_mutants": mt,
        }
    return shared, out


def compare(paths: list[Path]) -> None:
    names = [p.name.replace(".verdicts.jsonl", "") for p in paths]
    rows_by_name = {p.name.replace(".verdicts.jsonl", ""): _load_rows(p) for p in paths}
    aggregates = [aggregate(rows_by_name[n]) for n in names]

    ranks: dict[str, list[float]] = {}
    for metric, higher_is_better, _ in _INDEX_METRICS:
        # a run with no measurable value for a metric ranks last on it rather
        # than being silently dropped from the comparison.
        worst = float("-inf") if higher_is_better else float("inf")
        values = [a[metric] if a[metric] is not None else worst for a in aggregates]
        ranks[metric] = _rank(values, higher_is_better)

    indices = [_quality_index(ranks, i) for i in range(len(names))]
    costs = [a["mean_wall_clock_seconds"] for a in aggregates]
    frontier = _pareto_frontier(indices, costs)

    print(f"\n=== Comparing {len(paths)} runs ===")
    print("Quality index = priority-weighted rank sum (weights = importance "
          "order 5..1, not tuned); lower is better.\n")

    for i, name in enumerate(names):
        a = aggregates[i]
        print(f"{name}:")
        for metric, _, weight in _INDEX_METRICS:
            v = a[metric]
            if metric == "mean_smells":
                v_str = "n/a" if v is None else f"{v:.2f}"
            else:
                v_str = "n/a" if v is None else f"{v:.1%}"
            # attach the denominator to each conditional metric
            if metric == "pass_at_1":
                suffix = f" (n={a['n_total']})"
            elif metric == "coverage":
                suffix = f" (n={a['n_coverage']} measurable)"
            elif metric == "mutation_score":
                suffix = f" (n={a['n_mutation_tasks']} tasks, {a['n_mutants']} mutants)"
            elif metric == "assertion_strength":
                suffix = f" (n={a['n_passed']} passing)"
            else:
                suffix = ""
            print(f"    {metric:<20} w{weight}  {v_str:>7}{suffix}  rank {ranks[metric][i]:.1f}")
        tps = a["mean_generation_tps"]
        wall = a["mean_wall_clock_seconds"]
        tps_str = "n/a" if tps is None else f"{tps:.1f} tok/s"
        wall_str = "n/a" if wall is None else f"{wall:.1f}s/task"
        print(f"    speed (not indexed)   decode {tps_str}, wall {wall_str}")
        print(f"  => quality_index={indices[i]:.1f}"
              f"{'  [Pareto frontier]' if frontier[i] else '  [dominated]'}\n")

    print("Ranked best to worst by quality index:")
    order = sorted(range(len(names)), key=lambda i: indices[i])
    for place, i in enumerate(order, start=1):
        wall = aggregates[i]["mean_wall_clock_seconds"]
        wall_str = "" if wall is None else f", {wall:.1f}s/task"
        flag = "" if frontier[i] else "  (dominated on quality-vs-cost)"
        print(f"  {place}. {names[i]} (quality_index={indices[i]:.1f}{wall_str}){flag}")

    # Survivorship control: the per-run conditional metrics above each rest on a
    # different passing set. Re-report them on the set EVERY run passes, so they
    # sit on identical functions. The shared n is the headline -- it is usually
    # small, and that smallness is itself the finding (the runs barely overlap).
    shared, csm = common_subset_metrics(rows_by_name)
    print(f"\nCommon-subset (survivorship-controlled): {len(shared)} task(s) passed by ALL runs")
    if len(shared) < 5:
        print("  !! n is small -- these numbers are directional only, not evidence. "
              "They say more about how little the runs overlap than about quality.")
    if shared:
        for name in names:
            c = csm[name]
            def _p(v):
                return "n/a" if v is None else f"{v:.1%}"
            print(f"  {name}: coverage {_p(c['coverage'])}  mutation {_p(c['mutation_score'])} "
                  f"({c['n_mutants']} mutants)  assertion {_p(c['assertion_strength'])}")


def main() -> None:
    paths = [Path(p) for p in sys.argv[1:]]
    compare(paths)


if __name__ == "__main__":
    sys.exit(main())
