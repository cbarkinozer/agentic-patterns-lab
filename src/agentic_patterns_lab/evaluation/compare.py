"""Cross-run comparison via rank aggregation (Borda count), not a weighted
formula. A weighted sum of Pass@1/coverage/mutation score/smells/assertion
strength would need a held-out dataset to calibrate the weights, which we
don't have -- rank aggregation sidesteps that entirely: for each metric,
every run gets a rank (ties averaged, 1 = best), and the Composite Rank is
the mean rank across metrics (lower = better overall). Purely ordinal, so
metrics on unrelated scales (percentages, counts) compose without picking
a normalization scheme either.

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

_METRICS: list[tuple[str, bool]] = [
    ("pass_at_1", True),
    ("coverage", True),
    ("mutation_score", True),
    ("nontrivial_pass_at_1", True),
    ("mean_smells", False),  # lower is better
]


def _load_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


def aggregate(rows: list[dict]) -> dict[str, float | None]:
    total = len(rows)
    passed_rows = [r for r in rows if r["passed"]]

    lines_covered = sum(r["focal_lines_covered"] for r in rows if r.get("focal_lines_total"))
    lines_total = sum(r["focal_lines_total"] for r in rows if r.get("focal_lines_total"))

    mutants_total = sum(r.get("mutants_total") or 0 for r in rows)
    mutants_killed = sum(r.get("mutants_killed") or 0 for r in rows)

    nontrivial_passed = sum(1 for r in passed_rows if r.get("oracle_class") in {"WEAK", "STRONG"})

    return {
        "pass_at_1": len(passed_rows) / total,
        "coverage": (lines_covered / lines_total) if lines_total else None,
        "mutation_score": (mutants_killed / mutants_total) if mutants_total else None,
        "nontrivial_pass_at_1": nontrivial_passed / total,
        "mean_smells": sum(len(r.get("smells") or []) for r in rows) / total,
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


def compare(paths: list[Path]) -> None:
    names = [p.name.replace(".verdicts.jsonl", "") for p in paths]
    aggregates = [aggregate(_load_rows(p)) for p in paths]

    ranks: dict[str, list[float]] = {}
    for metric, higher_is_better in _METRICS:
        # a run with no measurable value for a metric (e.g. zero mutable
        # sites at all) ranks last on that metric rather than being dropped
        # from the comparison silently.
        worst = float("-inf") if higher_is_better else float("inf")
        values = [a[metric] if a[metric] is not None else worst for a in aggregates]
        ranks[metric] = _rank(values, higher_is_better)

    print(f"\n=== Comparing {len(paths)} runs (rank aggregation, no hand-tuned weights) ===\n")
    for i, name in enumerate(names):
        row_ranks = [ranks[m][i] for m, _ in _METRICS]
        composite = sum(row_ranks) / len(row_ranks)
        parts = []
        for metric, _ in _METRICS:
            v = aggregates[i][metric]
            v_str = "n/a" if v is None else (f"{v:.1%}" if metric != "mean_smells" else f"{v:.2f}")
            parts.append(f"{metric}={v_str} (rank {ranks[metric][i]:.1f})")
        print(f"{name}:")
        print("  " + ", ".join(parts))
        print(f"  => composite_rank={composite:.2f} (lower is better)\n")

    print("Ranked best to worst:")
    order = sorted(range(len(names)), key=lambda i: sum(ranks[m][i] for m, _ in _METRICS))
    for place, i in enumerate(order, start=1):
        composite = sum(ranks[m][i] for m, _ in _METRICS) / len(_METRICS)
        print(f"  {place}. {names[i]} (composite_rank={composite:.2f})")


def main() -> None:
    paths = [Path(p) for p in sys.argv[1:]]
    compare(paths)


if __name__ == "__main__":
    sys.exit(main())
