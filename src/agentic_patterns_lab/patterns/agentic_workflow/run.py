"""P22 (Agentic Workflow: workflow of ReAct sub-agents, superpowers-style) runner.

Knobs (all optional):
  APL_LABEL             output-file prefix (default "p22")
  APL_SDD_TASKS         planner task cap (default 2; 0 = no planner, bare tier card)
  APL_SDD_FIX_ROUNDS    fix rounds per task after a reviewer raises issues (default 1)
  APL_SDD_TOOL_CALLS    run_test cap per sub-agent (default 2)
  APL_SDD_REVIEW        1/0: task reviews (default 1)
  APL_SDD_FINAL_REVIEW  1/0: final whole-module review + fix pass (default 1)
  APL_SEED              seed override
Control: APL_SDD_TASKS=0 APL_SDD_REVIEW=0 APL_SDD_TOOL_CALLS=3 reproduces P01.

Resumable: same (task_id, tier) skip-on-restart behaviour as the other runners.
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
from agentic_patterns_lab.patterns.agentic_workflow.graph import (
    build_agentic_workflow_graph,
    initial_state,
)


def main() -> None:
    model_name = os.environ.get("APL_MODEL", "lfm3-1.7b")
    sample_name = os.environ.get("APL_SAMPLE", "smoke")
    profile = MODEL_PROFILES[model_name]
    ids_path = SAMPLES[sample_name]
    langfuse_callbacks = build_langfuse_callbacks()

    label = os.environ.get("APL_LABEL", "p22")
    max_tasks = int(os.environ.get("APL_SDD_TASKS", "2"))
    max_fix_rounds = int(os.environ.get("APL_SDD_FIX_ROUNDS", "1"))
    tool_calls = int(os.environ.get("APL_SDD_TOOL_CALLS", "2"))
    review = os.environ.get("APL_SDD_REVIEW", "1") == "1"
    final_review = os.environ.get("APL_SDD_FINAL_REVIEW", "1") == "1"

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
          f"tiers = {total} generations; {len(done)} already done (tasks={max_tasks} "
          f"fix_rounds={max_fix_rounds} tool_calls={tool_calls} review={review} "
          f"final_review={final_review})", flush=True)

    provider = build_provider(profile)
    config = ModelConfig(
        checkpoint=profile["checkpoint"], backend=profile["backend"],
        precision=profile["precision"], **profile["kwargs"]
    )
    if "APL_SEED" in os.environ:
        config = config.model_copy(update={"seed": int(os.environ["APL_SEED"])})
    graph = build_agentic_workflow_graph(
        provider, max_tasks=max_tasks, max_fix_rounds=max_fix_rounds,
        subagent_tool_calls=tool_calls, review=review, final_review=final_review,
    )

    completed_this_run = 0
    with output_path.open("a") as out:
        for task in tasks:
            for tier in TIERS:
                if (task.id, tier) in done:
                    continue
                start = time.perf_counter()
                try:
                    final_state = graph.invoke(
                        initial_state(task.context_for_tier(tier), config, task.func_name,
                                      task.reference_module),
                        config={
                            "callbacks": langfuse_callbacks,
                            "metadata": {"task_id": task.id, "tier": tier,
                                         "model": model_name, "sample": sample_name},
                            "run_name": f"{label}:{model_name}:{task.id}:{tier}",
                            # Outer workflow steps only (sub-agents have their own
                            # limit): 2 tasks x (implement+review) x 2 rounds + final
                            # is ~20 steps; 60 leaves headroom for larger caps.
                            "recursion_limit": 60,
                        },
                    )
                    result = final_state["final_result"]
                except Exception as exc:  # noqa: BLE001
                    print(f"[ERROR] {task.id} tier={tier}: {exc}", flush=True)
                    continue
                elapsed = time.perf_counter() - start

                record = {
                    "task_id": task.id, "tier": tier, "pattern": "P22",
                    "func_name": task.func_name, "dependency_level": task.dependency_level,
                    "text": result.text, "reasoning_text": result.reasoning_text,
                    "transcript": final_state["transcript"],
                    "plan": final_state["tasks"],
                    "ledger": final_state["ledger"],
                    "subagent_runs": final_state["subagent_runs"],
                    "tool_calls_used": final_state["tool_calls_used"],
                    "accepted_passes_in_loop": final_state["accepted_passes"],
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
                      f"subagents={final_state['subagent_runs']} "
                      f"tool_calls={final_state['tool_calls_used']} "
                      f"pass_in_loop={final_state['accepted_passes']} "
                      f"tokens={final_state['cumulative_generation_tokens']} "
                      f"wall={elapsed:.1f}s", flush=True)


if __name__ == "__main__":
    sys.exit(main())
