"""Export one input file per smoke task for the spec writer (Spec IL pilot).

Writes experiments/spec_il_pilot/spec_writing/inputs/<task_id>.md with the unit's
name, kind and owner class, its tier-A card (signature + docstring), and the full
reference module the unit lives in. The inputs contain third-party code from the
benchmark, so the folder is git-ignored; rerun this script to regenerate it.

Usage: PYTHONPATH=src uv run python scripts/export_spec_inputs.py [sample]   (default smoke)
"""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

from agentic_patterns_lab.domains.unit_test_generation.dataset import load_tasks
from agentic_patterns_lab.domains.unit_test_generation.experiment_config import (
    DATASET_PATH,
    SAMPLES,
)

OUT = Path("experiments/spec_il_pilot/spec_writing/inputs")


def owner_of(source: str, name: str) -> tuple[str, bool]:
    """Return (owner class or "", is_async) for the unit called `name`."""
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == name:
                    return node.name, isinstance(item, ast.AsyncFunctionDef)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return "", isinstance(node, ast.AsyncFunctionDef)
    return "", False


def main(argv: list[str]) -> int:
    sample = argv[0] if argv else "smoke"
    ids_path = SAMPLES[sample]
    if ids_path is None:
        print("pick a sample with a task list (smoke or light)")
        return 1
    ids = json.loads(ids_path.read_text())
    tasks = {t.id: t for t in load_tasks(DATASET_PATH, unwrap_solution=True)}
    OUT.mkdir(parents=True, exist_ok=True)
    index: list[str] = []
    for task_id in ids:
        t = tasks[task_id]
        owner, is_async = owner_of(t.reference_module, t.func_name)
        kind = f"method of class `{owner}`" if owner else "module-level function"
        body = (
            f"# Task {t.id}\n\n"
            f"- Unit: `{t.func_name}`\n"
            f"- Kind: {kind}\n"
            f"- Async: {'yes' if is_async else 'no'}\n"
            f"- Dependency level: {t.dependency_level}\n\n"
            "## What a test writer would normally see (signature + docstring)\n\n"
            f"```python\n{t.context_for_tier('A').strip()}\n```\n\n"
            "## Full reference module (the code the spec must describe)\n\n"
            f"```python\n{t.reference_module.rstrip()}\n```\n"
        )
        (OUT / f"{t.id}.md").write_text(body, encoding="utf-8")
        index.append(f"{t.id}  {t.dependency_level}  {t.func_name}  ({kind})")
    (OUT / "INDEX.txt").write_text("\n".join(index) + "\n", encoding="utf-8")
    print(f"wrote {len(ids)} task inputs to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
