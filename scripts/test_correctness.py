"""Split test correctness in two (user, 2026-12-28): setup accuracy and oracle accuracy.

Every model-written test module (test-gen rows: `text`; code-gen fix-loop rows:
`loop_tests`) is run on the REFERENCE code, per test:
- pass   : the test is right.
- oracle : it reached its check and the expected value was wrong.
- setup  : it crashed before or around the call (construction, patch, mock, import, syntax).
  A module that does not collect counts as one setup failure.

Reported per file:
- setup accuracy  = (pass + oracle) / tests   -- could the model build a runnable test?
- oracle accuracy = pass / (pass + oracle)    -- when it could, did it predict the right value?
- rows right      = modules whose every test passes on the reference.

Usage (repo root): PYTHONPATH=src uv run python scripts/test_correctness.py [--wrapped] rows.jsonl [...]
--wrapped grades against the old TestEval `class Solution` module (rows generated before
the wrapper was removed); default is the unwrapped module. Writes <rows>.correctness.csv.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agentic_patterns_lab.domains.unit_test_generation.dataset import load_tasks
from agentic_patterns_lab.domains.unit_test_generation.experiment_config import DATASET_PATH
from agentic_patterns_lab.evaluation.sandbox import run_generated_test


def tests_of(row: dict[str, object]) -> str:
    """Code-gen rows carry their tests in `loop_tests` (None for single-shot arms)."""
    if "loop_tests" in row:
        return str(row["loop_tests"] or "")
    return str(row.get("text") or "")


def main(argv: list[str]) -> int:
    wrapped = "--wrapped" in argv
    files = [Path(a) for a in argv if not a.startswith("--")]
    tasks = {t.id: t for t in load_tasks(DATASET_PATH, unwrap_solution=not wrapped)}
    print(f"reference: {'wrapped (class Solution)' if wrapped else 'unwrapped'}")
    for path in files:
        rows = [json.loads(line) for line in path.open() if line.strip()]
        jobs = [(r["task_id"], tests_of(r)) for r in rows]

        def one(job: tuple[str, str]) -> tuple[str, list[tuple[str, str]]]:
            tid, text = job
            if not text.strip():
                return tid, [("<no tests>", "setup")]
            t = tasks[tid]
            res = run_generated_test(text, t.reference_module, t.func_name, per_test=True)
            return tid, res.test_outcomes or [("<collection>", "setup")]

        with ThreadPoolExecutor(8) as ex:
            results = list(ex.map(one, jobs))
        c: Counter[str] = Counter()
        rows_right = 0
        out_rows = []
        for tid, outs in results:
            k = Counter(o for _, o in outs)
            c.update(k)
            rows_right += int(k["pass"] == len(outs) and len(outs) > 0)
            out_rows.append({"task_id": tid, "tests": len(outs), "pass": k["pass"],
                             "oracle": k["oracle"], "setup": k["setup"]})
        total = sum(c.values())
        ran = c["pass"] + c["oracle"]
        print(f"\n{path.name}: {len(rows)} rows, {total} tests")
        print(f"  setup accuracy  {ran}/{total} = {ran / max(total, 1):.0%}")
        print(f"  oracle accuracy {c['pass']}/{ran} = {c['pass'] / max(ran, 1):.0%}")
        print(f"  rows right      {rows_right}/{len(rows)}")
        out = path.with_suffix(".correctness.csv")
        with out.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(out_rows[0]))
            w.writeheader()
            w.writerows(out_rows)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
