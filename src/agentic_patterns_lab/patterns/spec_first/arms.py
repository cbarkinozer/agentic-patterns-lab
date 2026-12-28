"""Spec-first arms: one generation per (task, arm), no reference execution."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.patterns.spec_first.prompts import (    il_prompt,
    il_repair_prompt,
    write_tests_prompt,
)
from agentic_patterns_lab.providers.base import InferenceProvider
from agentic_patterns_lab.spec_il import SpecError, as_generation_text, compile_pytest, parse_spec
from agentic_patterns_lab.spec_il.consistency import check_consistency

ARMS = ("S0h", "S1", "S2")
SPEC_DIR = Path("experiments/spec_il_pilot/spec_writing/specs")
_YAML_FENCE = re.compile(r"```(?:yaml|yml)?\s*\n(.*?)```", re.DOTALL)


def load_spec_text(task_id: str, spec_dir: Path = SPEC_DIR) -> str | None:
    path = spec_dir / f"{task_id}.md"
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8").strip()
    fenced = re.fullmatch(r"```(?:text)?\s*\n(.*?)```", text, re.DOTALL)
    return fenced.group(1).strip() if fenced else text


def extract_yaml(text: str) -> str | None:
    blocks = _YAML_FENCE.findall(text)
    return blocks[-1] if blocks else None  # the last block is the final answer


@dataclass
class ArmOutput:
    text: str  # what the scorer reads: a fenced pytest module, or "" if none was produced
    results: list[GenerationResult] = field(default_factory=lambda: list[GenerationResult]())
    il_text: str | None = None
    il_valid: bool | None = None
    il_problems: list[str] = field(default_factory=lambda: list[str]())
    consistency_problems: list[str] = field(default_factory=lambda: list[str]())
    il_rounds: int = 0


def run_test_arm(provider: InferenceProvider, config: ModelConfig, context: str) -> ArmOutput:
    """S0h / S1: the model writes the pytest module itself."""
    result = provider.generate(write_tests_prompt(context), config)
    return ArmOutput(text=result.text, results=[result])


def run_il_arm(
    provider: InferenceProvider, config: ModelConfig, spec_text: str, max_repairs: int = 0,
) -> ArmOutput:
    """S2: the model writes Spec IL; the compiler writes the tests.

    `max_repairs` > 0 feeds validator problems back (no execution, so it stays
    within the spec-first setting). Default 0: single shot, like S1.
    """
    out = ArmOutput(text="")
    prompt = il_prompt(spec_text)
    for round_ in range(max_repairs + 1):
        result = provider.generate(prompt, config)
        out.results.append(result)
        out.il_rounds = round_ + 1
        il_text = extract_yaml(result.text)
        out.il_text = il_text
        if il_text is None:
            out.il_valid, out.il_problems = False, ["no fenced yaml block in the answer"]
        else:
            try:
                spec = parse_spec(il_text)
            except SpecError as exc:
                out.il_valid, out.il_problems = False, exc.problems
            else:
                out.il_valid, out.il_problems = True, []
                out.consistency_problems = check_consistency(spec)
                out.text = as_generation_text(compile_pytest(spec))
                return out
        prompt = il_repair_prompt(spec_text, il_text or result.text, out.il_problems)
    return out
