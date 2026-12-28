"""Run each fix-loop row's own tests (model-written for C1, IL-compiled for C3/C3k) on the REFERENCE.

If the reference fails them, the loop was fixing code against wrong tests. Writes
loop_tests_vs_reference.csv. Run from repo root with PYTHONPATH=src.
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agentic_patterns_lab.domains.unit_test_generation.dataset import load_tasks
from agentic_patterns_lab.domains.unit_test_generation.experiment_config import DATASET_PATH
from agentic_patterns_lab.evaluation.sandbox import run_generated_test

D = Path("experiments/vast_2026-12-28")


def main() -> None:
    tasks = {t.id: t for t in load_tasks(DATASET_PATH)}
    jobs = []
    for p in sorted(D.glob("code*fix*_lfm3-1.7b-oai_smoke.jsonl")):
        run = p.name.split("_")[0].removeprefix("code")
        for line in p.open():
            r = json.loads(line)
            if r.get("loop_tests"):
                jobs.append((run, r["tier"], r["task_id"], r["loop_tests"], r.get("il_valid")))

    def one(job: tuple[str, str, str, str, bool | None]) -> dict[str, object]:
        run, arm, tid, tests, ilv = job
        t = tasks[tid]
        res = run_generated_test(tests, t.reference_module, t.func_name, require_focal_execution=False)
        return {"run": run, "arm": arm, "task_id": tid, "il_valid": ilv, "ref_passes": int(res.passed),
                "reason": res.reason, "tests_passed": res.tests_passed, "tests_total": res.tests_total}

    with ThreadPoolExecutor(8) as ex:
        out = list(ex.map(one, jobs))
    with (D / "loop_tests_vs_reference.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    by: dict[str, Counter[str]] = {}
    for o in out:
        c = by.setdefault(str(o["arm"]), Counter())
        c["n"] += 1
        c["ref_ok"] += int(o["ref_passes"] == 1)
    for arm, c in sorted(by.items()):
        print(f"{arm}: rows with loop tests {c['n']}, reference passes them {c['ref_ok']} ({c['ref_ok'] / c['n']:.0%})")


if __name__ == "__main__":
    main()
