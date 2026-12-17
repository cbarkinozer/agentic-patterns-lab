"""P06 (Execution-Feedback Repair) raw generation runner.

Runs each (task, tier) through the deterministic repair loop in graph.py. Round
0 uses the EXACT same prompt as P00 (single_shot/run.py PROMPT_PREFIX), so a
run with APL_MAX_REPAIR_ROUNDS=0 reproduces the P00 baseline at the same seed --
the clean one-variable control for "what does unconditional execution feedback +
repair add on top of a single shot?".

Resumable: same (task_id, tier) skip-on-restart behavior as the other patterns'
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
from agentic_patterns_lab.patterns.execution_feedback.graph import (
    build_execution_feedback_graph,
)

# Identical to single_shot/run.py PROMPT_PREFIX on purpose -- round 0 of the
# repair loop must match the P00 baseline exactly so the P06-vs-P00 delta
# isolates the repair loop, not a prompt change. Imported rather than
# re-typed so the two can't silently drift.
from agentic_patterns_lab.patterns.single_shot.run import PROMPT_PREFIX


def main() -> None:
    model_name = os.environ.get("APL_MODEL", "qwen3.5-4b")
    sample_name = os.environ.get("APL_SAMPLE", "full")
    profile = MODEL_PROFILES[model_name]
    ids_path = SAMPLES[sample_name]
    langfuse_callbacks = build_langfuse_callbacks()

    # Experiment knobs (all optional; defaults reproduce the plain P06 run):
    #   APL_LABEL             -> output-file prefix (own resumable skip-set).
    #   APL_MAX_REPAIR_ROUNDS -> repair attempts after the initial generation;
    #                            0 = no repair (must reproduce P00 at same seed).
    #   APL_SEED              -> override ModelConfig.seed for multi-seed variance.
    label = os.environ.get("APL_LABEL", "p06")
    max_repair_rounds = int(os.environ.get("APL_MAX_REPAIR_ROUNDS", "3"))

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
    graph = build_execution_feedback_graph(provider, max_repair_rounds=max_repair_rounds)

    completed_this_run = 0
    with output_path.open("a") as out:
        for task in tasks:
            for tier in TIERS:
                if (task.id, tier) in done:
                    continue

                base_prompt = PROMPT_PREFIX + task.context_for_tier(tier)
                start = time.perf_counter()
                try:
                    final_state = graph.invoke(
                        {
                            "base_prompt": base_prompt, "config": config,
                            "func_name": task.func_name,
                            "reference_module": task.reference_module,
                            "rounds_used": 0, "last_code_text": "",
                            "pending_feedback": "", "passed": False,
                            "final_result": None,
                            "cumulative_prompt_tokens": 0,
                            "cumulative_generation_tokens": 0,
                            "cumulative_wall_clock_seconds": 0.0,
                            "repair_transcript": "",
                        },
                        config={
                            "callbacks": langfuse_callbacks,
                            "metadata": {
                                "task_id": task.id, "tier": tier,
                                "model": model_name, "sample": sample_name,
                            },
                            "run_name": f"{label}:{model_name}:{task.id}:{tier}",
                            # Each round is generate+execute (2 steps); the loop
                            # runs at most 1+max_repair_rounds rounds. Set
                            # explicitly (well above that) so a change to
                            # LangGraph's default can't silently affect P06.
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
                    "pattern": "P06",
                    "func_name": task.func_name,
                    "dependency_level": task.dependency_level,
                    "text": result.text,
                    "reasoning_text": result.reasoning_text,
                    "repair_transcript": final_state["repair_transcript"],
                    "rounds_used": final_state["rounds_used"],
                    "passed_in_loop": final_state["passed"],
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
                    f"rounds={final_state['rounds_used']} "
                    f"passed_in_loop={final_state['passed']} "
                    f"tokens={final_state['cumulative_generation_tokens']} "
                    f"wall={elapsed:.1f}s finish={result.finish_reason}",
                    flush=True,
                )


if __name__ == "__main__":
    sys.exit(main())
