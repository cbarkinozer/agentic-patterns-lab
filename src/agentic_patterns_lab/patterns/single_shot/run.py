"""P00 (single-step / "direct shot") raw generation runner.

Runs each (task, tier) through the one-node LangGraph in graph.py -- this is
the baseline against which future one-variable-at-a-time experiments (model
swaps, new patterns, parameter changes) are compared. LangSmith tracing can be
turned on later by setting the usual LANGSMITH_* env vars; no code change
needed here.

Resumable: each completed (task_id, tier) pair is appended as one JSON line to the
output file immediately after generation, and already-present pairs are skipped on
restart -- safe to stop (Ctrl-C) and resume at any time.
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
from agentic_patterns_lab.patterns.single_shot.graph import build_single_shot_graph

PROMPT_PREFIX = (
    "Write a pytest test module for the following Python function. "
    "Only output the final code in a single fenced python block.\n\n"
)


def main() -> None:
    model_name = os.environ.get("APL_MODEL", "qwen3.5-4b")
    sample_name = os.environ.get("APL_SAMPLE", "full")
    profile = MODEL_PROFILES[model_name]
    ids_path = SAMPLES[sample_name]
    langfuse_callbacks = build_langfuse_callbacks()

    # Optional knobs (defaults reproduce the canonical p00 run):
    #   APL_LABEL -> output-file prefix so a variant (e.g. a different seed)
    #                writes to its own file instead of being skipped by the
    #                resumable (task_id, tier) skip-set of the canonical run.
    #   APL_SEED  -> override ModelConfig.seed for multi-seed variance estimates.
    label = os.environ.get("APL_LABEL", "p00")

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
          f"{len(TIERS)} tiers = {total} generations; {len(done)} already done",
          flush=True)

    checkpoint = profile["checkpoint"]
    provider = build_provider(profile)
    config = ModelConfig(
        checkpoint=checkpoint, backend=profile["backend"], precision=profile["precision"],
        **profile["kwargs"]
    )
    if "APL_SEED" in os.environ:
        config = config.model_copy(update={"seed": int(os.environ["APL_SEED"])})
    graph = build_single_shot_graph(provider)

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
                        {"prompt": prompt, "config": config, "result": None},
                        config={
                            "callbacks": langfuse_callbacks,
                            "metadata": {
                                "task_id": task.id, "tier": tier,
                                "model": model_name, "sample": sample_name,
                            },
                            "run_name": f"{label}:{model_name}:{task.id}:{tier}",
                        },
                    )
                    result = final_state["result"]
                except Exception as exc:  # noqa: BLE001
                    print(f"[ERROR] {task.id} tier={tier}: {exc}", flush=True)
                    continue
                elapsed = time.perf_counter() - start

                record = {
                    "task_id": task.id,
                    "tier": tier,
                    "pattern": "P00",
                    "func_name": task.func_name,
                    "dependency_level": task.dependency_level,
                    "text": result.text,
                    "reasoning_text": result.reasoning_text,
                    "prompt_tokens": result.prompt_tokens,
                    "generation_tokens": result.generation_tokens,
                    "prompt_tps": result.prompt_tps,
                    "generation_tps": result.generation_tps,
                    "wall_clock_seconds": result.wall_clock_seconds,
                    "finish_reason": result.finish_reason,
                }
                out.write(json.dumps(record) + "\n")
                out.flush()

                completed_this_run += 1
                total_done = len(done) + completed_this_run
                print(
                    f"[{total_done}/{total}] {task.id} tier={tier} "
                    f"tokens={result.generation_tokens} tps={result.generation_tps:.1f} "
                    f"wall={elapsed:.1f}s finish={result.finish_reason}",
                    flush=True,
                )


if __name__ == "__main__":
    sys.exit(main())
