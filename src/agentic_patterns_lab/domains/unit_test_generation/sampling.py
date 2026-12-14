"""Reproducible stratified subsampling of TestContextBench-Py.

Used to build the "light" 100-task run: a fixed, documented subset balanced
across dependency levels (25 per L0-L3, matching the full dataset's own 75-per-
level proportions) so a meaningful run fits in realistic local-hardware time
budgets without skewing the dependency-level distribution.
"""

from __future__ import annotations

import random

from agentic_patterns_lab.core.schemas import BenchmarkTask


def stratified_sample(
    tasks: list[BenchmarkTask], total: int, seed: int
) -> list[str]:
    """Return `total` task ids spread as evenly as possible across
    dependency_level (base count per level, +1 to as many levels as needed to
    reach `total` when it doesn't divide evenly -- e.g. total=30 over 4 levels
    gives two levels of 8 and two of 7).
    """
    by_level: dict[str, list[BenchmarkTask]] = {}
    for task in tasks:
        by_level.setdefault(task.dependency_level, []).append(task)

    levels = sorted(by_level)
    base, remainder = divmod(total, len(levels))
    counts = {level: base + (1 if i < remainder else 0) for i, level in enumerate(levels)}

    rng = random.Random(seed)
    sampled_ids: list[str] = []
    for level, count in counts.items():
        level_tasks = by_level[level]
        if len(level_tasks) < count:
            raise ValueError(
                f"dependency_level {level!r} has only {len(level_tasks)} tasks, "
                f"need {count}"
            )
        chosen = rng.sample(level_tasks, count)
        sampled_ids.extend(task.id for task in chosen)

    return sorted(sampled_ids)
