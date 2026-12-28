"""Spec-first pilot runner: APL_SPEC_ARM = S0h | S1 | S2 (one row per task).

  S0h  tier-A card + harness line -> model writes tests
  S1   template spec + harness line -> model writes tests
  S2   template spec -> model writes Spec IL -> compiler writes tests
       (APL_IL_REPAIRS=N: up to N validator-feedback rounds, default 0)

The row's `tier` field holds the arm name, so the scorer's per-tier table becomes
a per-arm table and the resumable skip-set works unchanged. Tasks without a spec
file in experiments/spec_il_pilot/spec_writing/specs/ are skipped for S1/S2.
Set APL_CALL_CONTRACT=1 to match the contract-ON baselines.

  APL_MODEL=lfm3-1.7b APL_SAMPLE=smoke APL_CALL_CONTRACT=1 APL_SPEC_ARM=S2 \\
    uv run python -m agentic_patterns_lab.patterns.spec_first.run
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
    build_provider,
    load_done,
)
from agentic_patterns_lab.domains.unit_test_generation.parallel import run_generations
from agentic_patterns_lab.patterns.spec_first.arms import (
    ARMS,
    load_spec_text,
    run_il_arm,
    run_test_arm,
)


def main() -> int:
    arm = os.environ.get("APL_SPEC_ARM", "S2")
    if arm not in ARMS:
        print(f"APL_SPEC_ARM must be one of {ARMS}")
        return 2
    model_name = os.environ.get("APL_MODEL", "lfm3-1.7b")
    sample_name = os.environ.get("APL_SAMPLE", "smoke")
    repairs = int(os.environ.get("APL_IL_REPAIRS", "0"))
    contract = os.environ.get("APL_CALL_CONTRACT") == "1"
    default_label = f"spec{arm.lower()}" + ("cc" if contract else "") + (f"r{repairs}" if repairs else "")
    label = os.environ.get("APL_LABEL", default_label)
    profile = MODEL_PROFILES[model_name]

    tasks = load_tasks(DATASET_PATH, unwrap_solution=True)
    ids_path = SAMPLES[sample_name]
    if ids_path is not None:
        ids = set(json.loads(ids_path.read_text()))
        tasks = [t for t in tasks if t.id in ids]
    specs = {t.id: load_spec_text(t.id) for t in tasks}
    if arm != "S0h":
        missing = [t.id for t in tasks if specs[t.id] is None]
        if missing:
            print(f"{len(missing)} task(s) have no spec file yet and are skipped: {missing[:5]}...")
        tasks = [t for t in tasks if specs[t.id] is not None]

    output_path = Path(f"experiments/{label}_{model_name}_{sample_name}.jsonl")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    done = load_done(output_path)
    print(f"arm={arm} model={model_name} sample={sample_name} contract={contract} "
          f"repairs={repairs}: {len(tasks)} tasks, {len(done)} already done -> {output_path}",
          flush=True)

    provider = build_provider(profile)
    config = ModelConfig(checkpoint=profile["checkpoint"], backend=profile["backend"],
                         precision=profile["precision"], **profile["kwargs"])
    if "APL_SEED" in os.environ:
        config = config.model_copy(update={"seed": int(os.environ["APL_SEED"])})

    def work(task, tier):
        start = time.perf_counter()
        if arm == "S0h":
            out = run_test_arm(provider, config, task.context_for_tier("A"))
        elif arm == "S1":
            out = run_test_arm(provider, config, specs[task.id] or "")
        else:
            out = run_il_arm(provider, config, specs[task.id] or "", max_repairs=repairs)
        elapsed = time.perf_counter() - start
        last = out.results[-1]
        record = {
            "task_id": task.id, "tier": tier, "pattern": f"spec_{arm}",
            "func_name": task.func_name, "dependency_level": task.dependency_level,
            "text": out.text, "reasoning_text": last.reasoning_text,
            "raw_texts": [r.text for r in out.results],
            "il_text": out.il_text, "il_valid": out.il_valid, "il_problems": out.il_problems,
            "il_rounds": out.il_rounds, "consistency_problems": out.consistency_problems,
            "prompt_tokens": sum(r.prompt_tokens for r in out.results),
            "generation_tokens": sum(r.generation_tokens for r in out.results),
            "prompt_tps": last.prompt_tps, "generation_tps": last.generation_tps,
            "wall_clock_seconds": sum(r.wall_clock_seconds for r in out.results),
            "finish_reason": last.finish_reason,
        }
        flag = "" if out.il_valid is None else f" il_valid={out.il_valid} rounds={out.il_rounds}"
        return record, (f"{task.id} arm={arm}{flag} tokens={record['generation_tokens']} "
                        f"wall={elapsed:.1f}s finish={last.finish_reason}")

    run_generations(tasks, [arm], done, output_path, len(tasks), work)
    return 0


if __name__ == "__main__":
    sys.exit(main())
