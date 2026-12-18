"""P09 (Best-of-N, deterministic selector) raw generation runner.

Uses the EXACT P00 prompt (imported from single_shot) for every candidate, so
the only variable vs P00 is "sample N and let the sandbox pick one" -- and with
APL_BEST_OF_N=1 it reproduces P00 at the base seed. Resumable like the other
runners.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from agentic_patterns_lab.core.schemas import ModelConfig
from agentic_patterns_lab.domains.unit_test_generation.dataset import load_tasks
from agentic_patterns_lab.domains.unit_test_generation.experiment_config import (
    DATASET_PATH,
    MODEL_PROFILES,
    SAMPLES,
    TIERS,
    build_langfuse_callbacks,
    build_provider,
    load_done,
)
from agentic_patterns_lab.patterns.best_of_n.graph import build_best_of_n_graph

# Same prompt as P00 -- imported, not re-typed, so they can't drift.
from agentic_patterns_lab.patterns.single_shot.run import PROMPT_PREFIX


def main() -> None:
    model_name = os.environ.get("APL_MODEL", "qwen3.5-4b")
    sample_name = os.environ.get("APL_SAMPLE", "full")
    profile = MODEL_PROFILES[model_name]
    ids_path = SAMPLES[sample_name]
    langfuse_callbacks = build_langfuse_callbacks()

    # Knobs (defaults reproduce the plain P09 run):
    #   APL_LABEL      -> output-file prefix (own resumable skip-set).
    #   APL_BEST_OF_N  -> candidates per task; 1 = P00 at the base seed.
    #   APL_SEED       -> base seed; candidate i uses seed+i.
    label = os.environ.get("APL_LABEL", "p09")
    n = int(os.environ.get("APL_BEST_OF_N", "3"))

    output_path = Path(f"experiments/{label}_{model_name}_{sample_name}.jsonl")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    tasks = load_tasks(DATASET_PATH)
    if ids_path is not None:
        sample_ids = set(json.loads(ids_path.read_text()))
        tasks = [t for t in tasks if t.id in sample_ids]
        assert len(tasks) == len(sample_ids), (
            f"{ids_path} has {len(sample_ids)} ids but only {len(tasks)} matched "
            "tasks in the dataset"
        )

    done = load_done(output_path)
    total = len(tasks) * len(TIERS)
    print(f"model={model_name} sample={sample_name}: {len(tasks)} tasks x "
          f"{len(TIERS)} tiers = {total} generations; {len(done)} already done "
          f"(best-of-{n})", flush=True)

    checkpoint = profile["checkpoint"]
    provider = build_provider(profile)
    config = ModelConfig(
        checkpoint=checkpoint, backend=profile["backend"], precision=profile["precision"],
        **profile["kwargs"]
    )
    if "APL_SEED" in os.environ:
        config = config.model_copy(update={"seed": int(os.environ["APL_SEED"])})
    graph = build_best_of_n_graph(provider, n=n)

    completed_this_run = 0
    with output_path.open("a") as out:
        for task in tasks:
            for tier in TIERS:
                if (task.id, tier) in done:
                    continue

                prompt = PROMPT_PREFIX + task.context_for_tier(tier)
                start = time.perf_counter()
                try:
                    final_state = graph.invoke(
                        {
                            "prompt": prompt, "config": config,
                            "func_name": task.func_name,
                            "reference_module": task.reference_module,
                            "n": n, "candidates": [], "selected_index": -1,
                            "final_result": None, "num_passed": 0,
                            "cumulative_prompt_tokens": 0,
                            "cumulative_generation_tokens": 0,
                            "cumulative_wall_clock_seconds": 0.0,
                        },
                        config={
                            "callbacks": langfuse_callbacks,
                            "metadata": {
                                "task_id": task.id, "tier": tier,
                                "model": model_name, "sample": sample_name,
                            },
                            "run_name": f"{label}:{model_name}:{task.id}:{tier}",
                        },
                    )
                    result = final_state["final_result"]
                except Exception as exc:  # noqa: BLE001
                    print(f"[ERROR] {task.id} tier={tier}: {exc}", flush=True)
                    continue
                elapsed = time.perf_counter() - start

                record = {
                    "task_id": task.id,
                    "tier": tier,
                    "pattern": "P09",
                    "func_name": task.func_name,
                    "dependency_level": task.dependency_level,
                    "text": result.text,
                    "reasoning_text": result.reasoning_text,
                    "n": n,
                    "selected_index": final_state["selected_index"],
                    "num_passed": final_state["num_passed"],
                    "prompt_tokens": final_state["cumulative_prompt_tokens"],
                    "generation_tokens": final_state["cumulative_generation_tokens"],
                    "prompt_tps": result.prompt_tps,
                    "generation_tps": result.generation_tps,
                    "wall_clock_seconds": final_state["cumulative_wall_clock_seconds"],
                    "finish_reason": result.finish_reason,
                }
                out.write(json.dumps(record) + "\n")
                out.flush()

                completed_this_run += 1
                total_done = len(done) + completed_this_run
                print(
                    f"[{total_done}/{total}] {task.id} tier={tier} "
                    f"selected={final_state['selected_index']} "
                    f"num_passed={final_state['num_passed']}/{n} "
                    f"tokens={final_state['cumulative_generation_tokens']} "
                    f"wall={elapsed:.1f}s finish={result.finish_reason}",
                    flush=True,
                )


if __name__ == "__main__":
    sys.exit(main())
