"""Shared generation loop for every pattern runner (2026-12-25).

Before this each run.py had its own `for task: for tier:` loop. The loop body
(build input, invoke the graph, build the record) stays in the pattern's own
run.py as `work(task, tier) -> (record, message) | None`; this module owns the
iteration, the resumable skip-set, the jsonl append and the progress line.

APL_WORKERS (default 1) sets how many generations run at once. With 1 the loop
is the old sequential one, same order. With more, each worker thread runs one
(task, tier) graph end to end; the model calls of all workers meet in
`MLXBatchProvider`, which decodes them as one batch. Records are appended under
a lock as they finish (file order then differs from task order; every reader
keys rows by (task_id, tier)).

A `work` that raises is logged as [ERROR] and skipped, in both modes: the row
stays missing, the run is resumable, and the queue's completeness gate re-runs
it. (Before, an exception outside a runner's own try/except killed the run.)
"""

from __future__ import annotations

import json
import os
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable


def workers_from_env() -> int:
    batch = int(os.environ.get("APL_BATCH", "1"))
    default = batch + 1 if batch > 1 else 1  # +1 keeps the batch full while one worker runs the sandbox
    return max(1, int(os.environ.get("APL_WORKERS", str(default))))


def run_generations(
    tasks, tiers, done: set, output_path: Path, total: int,
    work: Callable, workers: int | None = None,
) -> int:
    workers = workers_from_env() if workers is None else workers
    items = [(t, tier) for t in tasks for tier in tiers if (t.id, tier) not in done]
    lock = threading.Lock()
    completed = 0

    with output_path.open("a") as out:

        def finish(task, tier, fn):
            nonlocal completed
            try:
                res = fn()
            except Exception as exc:  # noqa: BLE001
                print(f"[ERROR] {task.id} tier={tier}: {exc!r}\n{traceback.format_exc()}", flush=True)
                return
            if res is None:
                return
            record, message = res
            line = json.dumps(record) + "\n"
            with lock:
                out.write(line)
                out.flush()
                completed += 1
                print(f"[{len(done) + completed}/{total}] {message}", flush=True)

        if workers <= 1:
            for task, tier in items:
                finish(task, tier, lambda: work(task, tier))
        else:
            print(f"parallel: {workers} workers over {len(items)} generations", flush=True)
            with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="apl-worker") as ex:
                futs = [ex.submit(finish, task, tier, (lambda t=task, r=tier: work(t, r)))
                        for task, tier in items]
                for f in as_completed(futs):
                    f.result()
    return completed
