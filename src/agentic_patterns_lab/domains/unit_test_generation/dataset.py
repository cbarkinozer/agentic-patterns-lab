from __future__ import annotations

import json
from pathlib import Path

from agentic_patterns_lab.core.schemas import BenchmarkTask, ContextCard, ContextTier

# The TestContextBench-Py tier files (`realworld-py-v2-tier-{A,B,C}.jsonl`) carry two
# confusingly similar fields per task:
#   - "python_solution"      -> a STUB (body replaced with `...`), identical to that
#                                file's own context_card[tier].text. This is a leftover
#                                from reusing TestEval's field naming and is NOT the
#                                reference module.
#   - "python_solution_full" -> the actual importable reference module (the System
#                                Under Test). This is what must be used for sandboxed
#                                execution, and must never be shown to the model.
#
# All three tier files contain an identical "context_card" (all tiers), identical
# "python_solution_full", and identical "target_lines" for a given task id -- only
# "tier" and the decoy "python_solution" field differ between them. It is therefore
# safe to load from any single tier file; which one you pick does not change the
# resulting BenchmarkTask.
#
# The tier-less base file (`realworld-py-v2.jsonl`) is NOT a valid substitute: its
# "python_solution" differs from the tier files' "python_solution_full" for 35/300
# tasks (it predates a later import-rewriting repair described in the paper), so
# loading from it would silently grade some tasks against a stale reference module.
_REFERENCE_MODULE_KEY = "python_solution_full"


def load_tasks(jsonl_path: Path) -> list[BenchmarkTask]:
    """Load TestContextBench-Py tasks from one tier-specific jsonl file.

    `jsonl_path` must point at a `realworld-py-v2-tier-{A,B,C}.jsonl` file (any one of
    the three), not the tier-less `realworld-py-v2.jsonl` base file.
    """
    tasks = []
    with jsonl_path.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            tasks.append(_record_to_task(json.loads(line)))
    return tasks


def _record_to_task(record: dict) -> BenchmarkTask:
    if _REFERENCE_MODULE_KEY not in record:
        raise ValueError(
            f"Task {record.get('id')!r} has no {_REFERENCE_MODULE_KEY!r}. "
            "Load from a tier-specific file (realworld-py-v2-tier-A/B/C.jsonl), "
            "not the tier-less base file."
        )

    context_cards: dict[ContextTier, ContextCard] = {
        tier: ContextCard(text=card["text"], tokens=card.get("tokens", {}))
        for tier, card in record["context_card"].items()
    }

    return BenchmarkTask(
        id=record["id"],
        task_title=record["task_title"],
        repo=record["repo"],
        license=record["license"],
        dependency_level=record["dependency_level"],
        leaked=record["leaked"],
        domain=record["domain"],
        difficulty=record["difficulty"],
        commit_date=record["commit_date"],
        source_file=record["source_file"],
        func_name=record["func_name"],
        signature=record["signature"],
        docstring=record["docstring"],
        focal_function=record["focal_function"],
        cyclomatic_complexity=record["cyclomatic_complexity"],
        loc=record["loc"],
        context_cards=context_cards,
        reference_module=record[_REFERENCE_MODULE_KEY],
        has_failtopass=record["has_failtopass"],
    )
