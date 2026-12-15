"""P02 (prompt chaining) raw generation runner.

Runs each (task, tier) through the two-node LangGraph in graph.py and
compares against P00 on the same model + sample, one variable (the pattern
itself) changed at a time.

Resumable: same (task_id, tier) skip-on-restart behavior as P00's runner.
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
    load_done,
)
from agentic_patterns_lab.patterns.prompt_chaining.graph import build_prompt_chaining_graph
from agentic_patterns_lab.providers.mlx_provider import MLXProvider


def main() -> None:
    model_name = os.environ.get("APL_MODEL", "qwen3.5-4b")
    sample_name = os.environ.get("APL_SAMPLE", "full")
    profile = MODEL_PROFILES[model_name]
    ids_path = SAMPLES[sample_name]
    langfuse_callbacks = build_langfuse_callbacks()

    output_path = Path(f"experiments/p02_{model_name}_{sample_name}.jsonl")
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
          f"{len(TIERS)} tiers = {total} generations; {len(done)} already done",
          flush=True)

    checkpoint = profile["checkpoint"]
    provider = MLXProvider(checkpoint)
    config = ModelConfig(
        checkpoint=checkpoint, backend="mlx", precision="bf16", **profile["kwargs"]
    )
    graph = build_prompt_chaining_graph(provider)

    completed_this_run = 0
    with output_path.open("a") as out:
        for task in tasks:
            for tier in TIERS:
                if (task.id, tier) in done:
                    continue

                context = task.context_for_tier(tier)
                start = time.perf_counter()
                try:
                    final_state = graph.invoke(
                        {
                            "context": context, "config": config,
                            "plan_result": None, "test_result": None,
                        },
                        config={
                            "callbacks": langfuse_callbacks,
                            "metadata": {
                                "task_id": task.id, "tier": tier,
                                "model": model_name, "sample": sample_name,
                            },
                            "run_name": f"P02:{model_name}:{task.id}:{tier}",
                        },
                    )
                    plan_result = final_state["plan_result"]
                    result = final_state["test_result"]
                except Exception as exc:  # noqa: BLE001
                    print(f"[ERROR] {task.id} tier={tier}: {exc}", flush=True)
                    continue
                elapsed = time.perf_counter() - start

                record = {
                    "task_id": task.id,
                    "tier": tier,
                    "pattern": "P02",
                    "func_name": task.func_name,
                    "dependency_level": task.dependency_level,
                    "text": result.text,
                    "reasoning_text": result.reasoning_text,
                    "plan_text": plan_result.text,
                    "plan_tokens": plan_result.generation_tokens,
                    "plan_tps": plan_result.generation_tps,
                    "prompt_tokens": result.prompt_tokens,
                    "generation_tokens": result.generation_tokens,
                    "prompt_tps": result.prompt_tps,
                    "generation_tps": result.generation_tps,
                    "wall_clock_seconds": elapsed,
                    "finish_reason": result.finish_reason,
                }
                out.write(json.dumps(record) + "\n")
                out.flush()

                completed_this_run += 1
                total_done = len(done) + completed_this_run
                print(
                    f"[{total_done}/{total}] {task.id} tier={tier} "
                    f"plan_tokens={plan_result.generation_tokens} "
                    f"tokens={result.generation_tokens} tps={result.generation_tps:.1f} "
                    f"wall={elapsed:.1f}s finish={result.finish_reason}",
                    flush=True,
                )


if __name__ == "__main__":
    sys.exit(main())
