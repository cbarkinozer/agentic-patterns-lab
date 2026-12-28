"""Code-generation runner for the spec-first pilot: APL_CODE_ARM = C0 | C0k | C1 | C2 | C2k | C3 | C3k.

Inputs: template specs in experiments/spec_il_pilot/spec_writing/specs/, paragraph
versions in experiments/spec_il_pilot/codegen_inputs/paragraphs/ (tasks missing
either are skipped). Knobs: APL_CODE_ROUNDS (fix rounds against the loop's tests,
default 2), APL_IL_REPAIRS (validator-feedback rounds for C3/C3k, default 1).
The row's `tier` is the arm, so resume works per arm file. Grade with
scripts/score_codegen.py (hidden tests).

  APL_MODEL=lfm3-1.7b-oai APL_SAMPLE=smoke APL_CODE_ARM=C3 APL_WORKERS=8 \\
    python -m agentic_patterns_lab.patterns.spec_first.run_codegen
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
from agentic_patterns_lab.patterns.spec_first.arms import load_spec_text
from agentic_patterns_lab.patterns.spec_first.codegen import CODE_ARMS, owner_of, run_code_arm

PARAGRAPH_DIR = Path("experiments/spec_il_pilot/codegen_inputs/paragraphs")


def main() -> int:
    arm = os.environ.get("APL_CODE_ARM", "C3")
    if arm not in CODE_ARMS:
        print(f"APL_CODE_ARM must be one of {CODE_ARMS}")
        return 2
    model_name = os.environ.get("APL_MODEL", "lfm3-1.7b")
    sample_name = os.environ.get("APL_SAMPLE", "smoke")
    rounds = int(os.environ.get("APL_CODE_ROUNDS", "2"))
    il_repairs = int(os.environ.get("APL_IL_REPAIRS", "1"))
    label = os.environ.get("APL_LABEL", f"code{arm.lower()}")
    profile = MODEL_PROFILES[model_name]

    tasks = load_tasks(DATASET_PATH, unwrap_solution=True)
    ids_path = SAMPLES[sample_name]
    if ids_path is not None:
        ids = set(json.loads(ids_path.read_text()))
        tasks = [t for t in tasks if t.id in ids]
    templates = {t.id: load_spec_text(t.id) for t in tasks}
    paragraphs = {t.id: load_spec_text(t.id, PARAGRAPH_DIR) for t in tasks}
    ready = [t for t in tasks if templates[t.id] and paragraphs[t.id]]
    if len(ready) < len(tasks):
        print(f"{len(tasks) - len(ready)} task(s) lack a template or paragraph and are skipped")
    tasks = ready

    output_path = Path(f"experiments/{label}_{model_name}_{sample_name}.jsonl")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    done = load_done(output_path)
    print(f"arm={arm} model={model_name} sample={sample_name} rounds={rounds} "
          f"il_repairs={il_repairs}: {len(tasks)} tasks, {len(done)} done -> {output_path}", flush=True)

    provider = build_provider(profile)
    config = ModelConfig(checkpoint=profile["checkpoint"], backend=profile["backend"],
                         precision=profile["precision"], **profile["kwargs"])
    if "APL_MAX_TOKENS" in os.environ:  # cap thinking+answer on slow machines (same for all arms!)
        config = config.model_copy(update={"max_generation_tokens": int(os.environ["APL_MAX_TOKENS"])})
    if "APL_SEED" in os.environ:
        config = config.model_copy(update={"seed": int(os.environ["APL_SEED"])})

    def work(task, tier):
        start = time.perf_counter()
        owner = owner_of(task.reference_module, task.func_name)
        out = run_code_arm(
            arm, provider, config, paragraph=paragraphs[task.id] or "",
            template=templates[task.id] or "", module_src=task.reference_module,
            owner=owner, name=task.func_name, max_rounds=rounds, il_repairs=il_repairs,
        )
        last = out.results[-1]
        record = {
            "task_id": task.id, "tier": tier, "pattern": f"code_{arm}",
            "func_name": task.func_name, "dependency_level": task.dependency_level,
            "owner": owner, "text": out.code, "loop_tests": out.tests,
            "tests_source": out.tests_source, "rounds": out.rounds,
            "il_valid": out.il_valid, "il_problems": out.il_problems,
            "raw_texts": [r.text for r in out.results], "calls": len(out.results),
            "max_generation_tokens": config.max_generation_tokens,
            "prompt_tokens": sum(r.prompt_tokens for r in out.results),
            "generation_tokens": sum(r.generation_tokens for r in out.results),
            "wall_clock_seconds": sum(r.wall_clock_seconds for r in out.results),
            "finish_reason": last.finish_reason,
        }
        loop = f" loop_passed={out.rounds[-1].get('passed')} rounds={len(out.rounds)}" if out.rounds else ""
        return record, (f"{task.id} arm={arm} calls={len(out.results)}{loop} "
                        f"il_valid={out.il_valid} wall={time.perf_counter() - start:.1f}s")

    run_generations(tasks, [arm], done, output_path, len(tasks), work)
    return 0


if __name__ == "__main__":
    sys.exit(main())
