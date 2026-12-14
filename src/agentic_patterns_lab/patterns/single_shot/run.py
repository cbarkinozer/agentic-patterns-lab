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

from agentic_patterns_lab.core.schemas import ContextTier, ModelConfig
from agentic_patterns_lab.domains.unit_test_generation.dataset import load_tasks
from agentic_patterns_lab.patterns.single_shot.graph import build_single_shot_graph
from agentic_patterns_lab.providers.mlx_provider import MLXProvider

DATASET_PATH = Path(
    "/Users/cbarkinozer/Documents/GitHub/slm_test_generation/TestEval/data/"
    "realworld-py-v2-tier-B.jsonl"
)
TIERS: tuple[ContextTier, ...] = ("A", "B", "C")
PROMPT_PREFIX = (
    "Write a pytest test module for the following Python function. "
    "Only output the final code in a single fenced python block.\n\n"
)

# APL_MODEL selects which checkpoint + sampling profile to run (one variable at a
# time -- model and its own recommended sampling params change together, never
# silently mixed with another model's defaults).
MODEL_PROFILES = {
    "qwen3.5-4b": {
        "checkpoint": "mlx-community/Qwen3.5-4B-MLX-bf16",
        "kwargs": {},  # ModelConfig defaults already match this model's practical profile
    },
    "lfm3-1.7b": {
        "checkpoint": "LiquidAI/LFM3-1.7B-MLX-bf16",
        # LFM3 model card's "general (chat, tools, agents, coding)" profile
        "kwargs": {
            "temperature": 0.1,
            "top_k": 50,
            "top_p": 1.0,
            "repetition_penalty": 1.1,
        },
    },
    "gemma-4-e2b-it": {
        "checkpoint": "mlx-community/gemma-4-e2b-it-bf16",
        # google/gemma-4-E2B-it model card: one standardized sampling config
        # for every task, thinking on or off (same config across the Gemma 4
        # family, including the larger E4B-it).
        "kwargs": {
            "temperature": 1.0,
            "top_p": 0.95,
            "top_k": 64,
            "thinking": True,
        },
    },
}

# APL_SAMPLE selects the task subset -- a fixed id-list file under configs/, or
# "full" for the unfiltered 300-task dataset. Same output schema either way; only
# the task list and output filename differ.
SAMPLES = {
    "full": None,
    "light": Path("configs/light_sample_ids.json"),  # 100 tasks, 25/level
    "smoke": Path("configs/smoke_sample_ids.json"),  # 30 tasks, ~7-8/level
}


def _load_done(output_path: Path) -> set[tuple[str, str]]:
    done: set[tuple[str, str]] = set()
    if not output_path.exists():
        return done
    with output_path.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            done.add((record["task_id"], record["tier"]))
    return done


def _build_langfuse_callbacks() -> list:
    # Opt-in via env vars (self-hosted Langfuse, see langfuse/ dir) -- no code
    # change needed to turn tracing on/off for a given run.
    if not os.environ.get("LANGFUSE_PUBLIC_KEY"):
        return []
    from langfuse.langchain import CallbackHandler

    return [CallbackHandler()]


def main() -> None:
    model_name = os.environ.get("APL_MODEL", "qwen3.5-4b")
    sample_name = os.environ.get("APL_SAMPLE", "full")
    profile = MODEL_PROFILES[model_name]
    ids_path = SAMPLES[sample_name]
    langfuse_callbacks = _build_langfuse_callbacks()

    output_path = Path(f"experiments/p00_{model_name}_{sample_name}.jsonl")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    tasks = load_tasks(DATASET_PATH)
    if ids_path is not None:
        sample_ids = set(json.loads(ids_path.read_text()))
        tasks = [t for t in tasks if t.id in sample_ids]
        assert len(tasks) == len(sample_ids), (
            f"{ids_path} has {len(sample_ids)} ids but only {len(tasks)} matched "
            "tasks in the dataset"
        )

    done = _load_done(output_path)
    total = len(tasks) * len(TIERS)
    print(f"model={model_name} sample={sample_name}: {len(tasks)} tasks x "
          f"{len(TIERS)} tiers = {total} generations; {len(done)} already done",
          flush=True)

    checkpoint = profile["checkpoint"]
    provider = MLXProvider(checkpoint)
    config = ModelConfig(
        checkpoint=checkpoint, backend="mlx", precision="bf16", **profile["kwargs"]
    )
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
                            "run_name": f"P00:{model_name}:{task.id}:{tier}",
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
