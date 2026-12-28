"""Grade every code arm file here with the hidden tests; write per_task.csv and summary.txt.

Run from repo root: PYTHONPATH=src uv run python experiments/vast_2026-12-28/grade_all.py

These rows were generated on the TestEval `class Solution` modules. The hidden tests were
migrated to the unwrapped modules afterwards (scripts/remove_solution_wrapper.py), so to
regrade these rows check out the hidden tests as of commit 9c5b015 first.
"""

from __future__ import annotations

import contextlib
import csv
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, "scripts")
from score_codegen import (  # noqa: E402  # pyright: ignore[reportMissingImports]
    DATASET_PATH, HIDDEN, as_generation_text, compile_pytest, grade, load_tasks, owner_of,
    parse_spec, run_generated_test, splice,
)

D = Path("experiments/vast_2026-12-28")


def main() -> None:
    tasks = {t.id: t for t in load_tasks(DATASET_PATH)}
    hidden = {f.stem: as_generation_text(compile_pytest(parse_spec(f.read_text(encoding="utf-8"))))
              for f in sorted(HIDDEN.glob("*.yaml"))}
    out_rows = []
    summary = io.StringIO()
    for p in sorted(D.glob("codec*_lfm3-1.7b-oai_smoke.jsonl")):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            grade(p, tasks, hidden)
        summary.write(buf.getvalue())
        label = p.name.split("_")[0].removeprefix("code")
        for line in p.open():
            row = json.loads(line)
            t = tasks[row["task_id"]]
            sp = splice(t.reference_module, owner_of(t.reference_module, t.func_name), t.func_name, row["text"])
            if sp is None:
                ok, reason, frac = False, "no_method", 0.0
            else:
                r = run_generated_test(hidden[t.id], sp, t.func_name, require_focal_execution=True)
                ok, reason = r.passed, r.reason
                frac = (r.tests_passed or 0) / r.tests_total if r.tests_total else 0.0
            out_rows.append({
                "run": label, "arm": row["tier"], "task_id": t.id, "func": t.func_name,
                "level": t.dependency_level, "solved": int(ok), "reason": reason,
                "hidden_frac": round(frac, 3), "il_valid": row.get("il_valid"),
                "rounds": row.get("rounds"), "calls": row.get("calls"),
                "gen_tokens": row.get("generation_tokens"), "finish": str(row.get("finish_reason")),
                "wall_s": row.get("wall_clock_seconds"),
            })
    with (D / "per_task.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0]))
        w.writeheader()
        w.writerows(out_rows)
    (D / "summary.txt").write_text(summary.getvalue())
    print(summary.getvalue())


if __name__ == "__main__":
    main()
