from __future__ import annotations

import ast
import json
import re
import textwrap
from functools import cache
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


def load_tasks(jsonl_path: Path, *, unwrap_solution: bool = False) -> list[BenchmarkTask]:
    """Load TestContextBench-Py tasks from one tier-specific jsonl file.

    `jsonl_path` must point at a `realworld-py-v2-tier-{A,B,C}.jsonl` file (any one of
    the three), not the tier-less `realworld-py-v2.jsonl` base file.

    `unwrap_solution=True` drops the TestEval-style `class Solution` wrapper from the
    reference module (see `unwrap_solution_module`). Off by default so the frozen
    pattern runs (P00-P22) keep being scored against the module they were run on.
    """
    tasks = []
    with jsonl_path.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            task = _record_to_task(record)
            if unwrap_solution:
                module = unwrap_solution_module(task.reference_module, task.func_name,
                                                _original_owner(task.id, task.focal_function))
                task = task.model_copy(update={"reference_module": module})
            tasks.append(task)
    return tasks


# The benchmark was built in TestEval's format, which puts every focal unit inside
# `class Solution` (functions get an extra `self`) so TestEval's harness can call
# `Solution().<name>`. The lab does not use that harness, so the spec-first work
# (user, 2026-12-28: "forget Solution") restores the real shape: a module-level
# function, or a method of its real class (`original_owners.json`; class bases and
# other members stay omitted, as before).
_OWNERS_FILE = Path(__file__).with_name("original_owners.json")


@cache
def _owners() -> dict[str, str]:
    raw: dict[str, object] = json.loads(_OWNERS_FILE.read_text(encoding="utf-8"))
    return {k: str(v["owner"]) for k, v in raw.items()  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
            if isinstance(v, dict) and "owner" in v}


def _original_owner(task_id: str, focal_function: str) -> str | None:
    """Real class of a method task, None for a function; "Solution" if not yet recovered."""
    fn = ast.parse(textwrap.dedent(focal_function)).body[0]
    if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return None
    first = fn.args.posonlyargs + fn.args.args
    if not first or first[0].arg not in ("self", "cls"):
        return None
    return _owners().get(task_id, "Solution")


def unwrap_solution_module(module_src: str, func_name: str, owner: str | None) -> str:
    """Replace `class Solution:` by `class <owner>:`, or (owner None) by the function itself.

    The function is cut from the reference's own method (so the module's import repairs
    and code stay exactly as graded), dedented, with the added `self` parameter removed.
    """
    tree = ast.parse(module_src)
    cls = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Solution"), None)
    if cls is None:
        return module_src
    lines = module_src.splitlines(keepends=True)
    start = cls.lineno - 1
    if owner:
        lines[start] = lines[start].replace("class Solution", f"class {owner}", 1)
        return "".join(lines)
    fn = next(n for n in cls.body
              if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == func_name)
    fn_start = min([fn.lineno] + [d.lineno for d in fn.decorator_list]) - 1
    body = textwrap.dedent("".join(lines[fn_start:fn.end_lineno]))
    body = re.sub(rf"(def\s+{re.escape(func_name)}\s*\(\s*)self\b\s*,?\s*", r"\1", body, count=1)
    return "".join(lines[:start]) + body + "".join(lines[cls.end_lineno or len(lines):])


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
