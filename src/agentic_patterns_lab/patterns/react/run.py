"""P01 (ReAct) raw generation runner.

Runs each (task, tier) through the bounded agent/tool loop in graph.py and
compares against P00/P02 on the same model + sample, one variable (the
pattern) changed at a time.

Resumable: same (task_id, tier) skip-on-restart behavior as the other
patterns' runners.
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
from agentic_patterns_lab.patterns.react.graph import build_react_graph


def main() -> None:
    model_name = os.environ.get("APL_MODEL", "qwen3.5-4b")
    sample_name = os.environ.get("APL_SAMPLE", "full")
    profile = MODEL_PROFILES[model_name]
    ids_path = SAMPLES[sample_name]
    langfuse_callbacks = build_langfuse_callbacks()

    # Experiment knobs (all optional; defaults reproduce the plain P01 run):
    #   APL_LABEL           -> output-file prefix, so a variant writes to its own
    #                          file instead of colliding with the resumable
    #                          skip-set of the canonical p01 run (e.g. "p01nt").
    #   APL_MAX_TOOL_CALLS  -> tool-loop cap; 0 = ReAct prompt, loop disabled.
    #   APL_SEED            -> override ModelConfig.seed for multi-seed variance.
    label = os.environ.get("APL_LABEL", "p01")
    max_tool_calls = int(os.environ.get("APL_MAX_TOOL_CALLS", "3"))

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
    graph = build_react_graph(provider, max_tool_calls=max_tool_calls)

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
                            "func_name": task.func_name,
                            "reference_module": task.reference_module,
                            "transcript": "", "last_agent_text": "",
                            "tool_calls_used": 0, "final_result": None,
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
                            # ReAct's loop can run several real generations per
                            # task; LangGraph's own default (25) is plenty of
                            # headroom above MAX_TOOL_CALLS, set explicitly so a
                            # future change to the default doesn't silently
                            # affect this pattern.
                            "recursion_limit": 25,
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
                    "pattern": "P01",
                    "func_name": task.func_name,
                    "dependency_level": task.dependency_level,
                    "text": result.text,
                    "reasoning_text": result.reasoning_text,
                    "transcript": final_state["transcript"],
                    "tool_calls_used": final_state["tool_calls_used"],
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
                    f"tool_calls={final_state['tool_calls_used']} "
                    f"tokens={final_state['cumulative_generation_tokens']} "
                    f"wall={elapsed:.1f}s finish={result.finish_reason}",
                    flush=True,
                )


if __name__ == "__main__":
    sys.exit(main())
