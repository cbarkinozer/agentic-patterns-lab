from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DependencyLevel = Literal["L0", "L1", "L2", "L3"]
ContextTier = Literal["A", "B", "C"]


class ContextCard(BaseModel):
    """One context tier's prompt-visible text for a task, plus its
    per-model token counts as precomputed by the benchmark."""

    text: str
    tokens: dict[str, int] = Field(default_factory=dict)


class BenchmarkTask(BaseModel):
    """One TestContextBench-Py task: a focal function plus everything needed
    to prompt a model and later execute/grade the generated test suite.

    `reference_module` is the ground-truth importable module used as the
    System Under Test during sandboxed execution. It must never be shown to
    the model -- only `context_cards[tier].text` (the stubbed-out version)
    is prompt-visible.
    """

    id: str
    task_title: str
    repo: str
    license: str
    dependency_level: DependencyLevel
    leaked: bool  # True = historical/high pre-training-exposure risk pool
    domain: str
    difficulty: int
    commit_date: str
    source_file: str
    func_name: str
    signature: str
    docstring: str
    focal_function: str
    cyclomatic_complexity: int
    loc: int
    context_cards: dict[ContextTier, ContextCard]
    reference_module: str
    has_failtopass: bool

    def context_for_tier(self, tier: ContextTier) -> str:
        return self.context_cards[tier].text


class ModelConfig(BaseModel):
    """Pins everything needed to reproduce a generation: checkpoint,
    backend, and precision are always recorded explicitly so that switching
    between them is a tracked experimental variable, never a silent
    difference.
    """

    model_config = ConfigDict(protected_namespaces=())

    checkpoint: str
    backend: Literal["mlx", "llamacpp", "mock", "api"]
    precision: str  # e.g. "bf16", "Q8_0"
    thinking: bool = True
    temperature: float = 0.6
    top_p: float = 0.95
    top_k: int = 20
    min_p: float = 0.0
    presence_penalty: float = 0.0
    repetition_penalty: float = 1.15
    # Generation cap raised from the paper's 8192 to 16384 (2026-12-15):
    # agentic/multi-step patterns (P01 ReAct, P02 chaining) legitimately need
    # more output room, and LFM3 in particular was hitting the 8k cap on a
    # large fraction of generations (26/90 at P00). context_window bumped to
    # 32768 so a ~16k generation plus a few-k prompt still fits comfortably
    # (all three local checkpoints support >=32k context).
    context_window: int = 32768
    max_generation_tokens: int = 16384
    seed: int | None = None


class GenerationResult(BaseModel):
    """Raw output of a single InferenceProvider.generate() call, including
    the efficiency metrics the paper tracks (TPS, timing). Reasoning text and
    final text are kept separate so patterns can decide whether to use or
    strip the reasoning trace.
    """

    text: str
    reasoning_text: str | None = None
    prompt_tokens: int
    generation_tokens: int
    prompt_tps: float | None = None
    generation_tps: float | None = None
    peak_memory_bytes: int | None = None
    wall_clock_seconds: float
    finish_reason: str
