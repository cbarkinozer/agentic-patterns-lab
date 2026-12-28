"""One-off migration (2026-12-28): drop the TestEval `class Solution` wrapper from the pilot files.

User: "the Solution structure was there to use TestEval's harness; remove it, we forget
Solution". The loader does the code side (`load_tasks(unwrap_solution=True)`); this
script rewrites the pilot's text files to match:

- template specs (`spec_writing/specs/`): `Class: Solution` -> real class, or `none` for a
  module-level function;
- hidden tests and oracle IL: `unit: {... kind: method, owner: Solution ...}` -> the real
  owner, or `kind: function` without an owner;
- methods that print or store their class name (`self.__class__.__name__`) get the real
  name in their expected values too (only where the unit is a method).

Idempotent. Run from the repo root: PYTHONPATH=src uv run python scripts/remove_solution_wrapper.py
"""

from __future__ import annotations

import re
from pathlib import Path

from agentic_patterns_lab.domains.unit_test_generation.dataset import load_tasks
from agentic_patterns_lab.domains.unit_test_generation.experiment_config import DATASET_PATH
from agentic_patterns_lab.patterns.spec_first.codegen import owner_of

PILOT = Path("experiments/spec_il_pilot")
SPECS = PILOT / "spec_writing/specs"
IL_DIRS = (PILOT / "codegen_inputs/hidden", PILOT / "oracle_il")


def unit_line(line: str, owner: str) -> str:
    if owner:
        return line.replace("owner: Solution", f"owner: {owner}")
    line = line.replace("kind: method", "kind: function")
    return re.sub(r",\s*owner:\s*Solution", "", line)


def main() -> int:
    tasks = {t.id: t for t in load_tasks(DATASET_PATH, unwrap_solution=True)}
    changed = 0
    for f in sorted(SPECS.glob("*.md")):
        owner = owner_of(tasks[f.stem].reference_module, tasks[f.stem].func_name)
        text = f.read_text(encoding="utf-8")
        new = text.replace("Class: Solution\n", f"Class: {owner or 'none'}\n", 1)
        if owner:
            new = new.replace("Solution", owner)
        if new != text:
            f.write_text(new, encoding="utf-8")
            changed += 1
    for d in IL_DIRS:
        for f in sorted(d.glob("*.yaml")):
            owner = owner_of(tasks[f.stem].reference_module, tasks[f.stem].func_name)
            lines = f.read_text(encoding="utf-8").splitlines(keepends=True)
            new_lines = [unit_line(ln, owner) if ln.startswith("unit:") else
                         (ln.replace("Solution", owner) if owner else ln) for ln in lines]
            if new_lines != lines:
                f.write_text("".join(new_lines), encoding="utf-8")
                changed += 1
    left = [str(f) for d in (SPECS, *IL_DIRS) for f in d.glob("*") if f.suffix in (".md", ".yaml")
            and "Solution" in f.read_text(encoding="utf-8")]
    print(f"files changed: {changed}; files still mentioning Solution: {left or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
