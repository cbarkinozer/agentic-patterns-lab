"""P05 (Builder-Verifier) raw generation runner.

Round 0 = exact P00 prompt, so APL_MAX_VERIFY_ROUNDS=0 reproduces P00 at the
base seed. The verifier gets the tier context alone (fresh context). Resumable.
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
from agentic_patterns_lab.patterns.builder_verifier.graph import build_builder_verifier_graph
from agentic_patterns_lab.patterns.single_shot.run import PROMPT_PREFIX


def main() -> None:
    model_name = os.environ.get("APL_MODEL", "qwen3.5-4b")
    sample_name = os.environ.get("APL_SAMPLE", "full")
    profile = MODEL_PROFILES[model_name]
    ids_path = SAMPLES[sample_name]
    langfuse_callbacks = build_langfuse_callbacks()

    label = os.environ.get("APL_LABEL", "p05")
    max_verify_rounds = int(os.environ.get("APL_MAX_VERIFY_ROUNDS", "2"))

    output_path = Path(f"experiments/{label}_{model_name}_{sample_name}.jsonl")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    tasks = load_tasks(DATASET_PATH)
    if ids_path is not None:
        sample_ids = set(json.loads(ids_path.read_text()))
        tasks = [t for t in tasks if t.id in sample_ids]
        assert len(tasks) == len(sample_ids), (
            f"{ids_path} has {len(sample_ids)} ids but only {len(tasks)} matched tasks"
        )

    done = load_done(output_path)
    total = len(tasks) * len(TIERS)
    print(f"model={model_name} sample={sample_name}: {len(tasks)} tasks x {len(TIERS)} "
          f"tiers = {total} generations; {len(done)} already done "
          f"(verify rounds={max_verify_rounds})", flush=True)

    provider = build_provider(profile)
    config = ModelConfig(
        checkpoint=profile["checkpoint"], backend=profile["backend"],
        precision=profile["precision"], **profile["kwargs"]
    )
    if "APL_SEED" in os.environ:
        config = config.model_copy(update={"seed": int(os.environ["APL_SEED"])})
    graph = build_builder_verifier_graph(provider, max_verify_rounds=max_verify_rounds)

    completed_this_run = 0
    with output_path.open("a") as out:
        for task in tasks:
            for tier in TIERS:
                if (task.id, tier) in done:
                    continue
                context = task.context_for_tier(tier)
                base_prompt = PROMPT_PREFIX + context
                start = time.perf_counter()
                try:
                    final_state = graph.invoke(
                        {
                            "base_prompt": base_prompt, "context": context, "config": config,
                            "func_name": task.func_name,
                            "reference_module": task.reference_module,
                            "verify_rounds": 0, "approved": False,
                            "last_code_text": "", "pending_feedback": "",
                            "final_result": None, "transcript": "",
                            "cumulative_prompt_tokens": 0,
                            "cumulative_generation_tokens": 0,
                            "cumulative_wall_clock_seconds": 0.0,
                        },
                        config={
                            "callbacks": langfuse_callbacks,
                            "metadata": {"task_id": task.id, "tier": tier,
                                         "model": model_name, "sample": sample_name},
                            "run_name": f"{label}:{model_name}:{task.id}:{tier}",
                            "recursion_limit": 25,
                        },
                    )
                    result = final_state["final_result"]
                except Exception as exc:  # noqa: BLE001
                    print(f"[ERROR] {task.id} tier={tier}: {exc}", flush=True)
                    continue
                elapsed = time.perf_counter() - start

                record = {
                    "task_id": task.id, "tier": tier, "pattern": "P05",
                    "func_name": task.func_name, "dependency_level": task.dependency_level,
                    "text": result.text, "reasoning_text": result.reasoning_text,
                    "transcript": final_state["transcript"],
                    "verify_rounds": final_state["verify_rounds"],
                    "approved": final_state["approved"],
                    "prompt_tokens": final_state["cumulative_prompt_tokens"],
                    "generation_tokens": final_state["cumulative_generation_tokens"],
                    "prompt_tps": result.prompt_tps, "generation_tps": result.generation_tps,
                    "wall_clock_seconds": final_state["cumulative_wall_clock_seconds"],
                    "finish_reason": result.finish_reason,
                }
                out.write(json.dumps(record) + "\n")
                out.flush()
                completed_this_run += 1
                total_done = len(done) + completed_this_run
                print(f"[{total_done}/{total}] {task.id} tier={tier} "
                      f"verify_rounds={final_state['verify_rounds']} "
                      f"approved={final_state['approved']} "
                      f"tokens={final_state['cumulative_generation_tokens']} "
                      f"wall={elapsed:.1f}s finish={result.finish_reason}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
