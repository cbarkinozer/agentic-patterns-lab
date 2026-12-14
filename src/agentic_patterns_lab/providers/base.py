from __future__ import annotations

from abc import ABC, abstractmethod

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig


class InferenceProvider(ABC):
    """Backend-agnostic interface. Every concrete provider (MLX, llama.cpp,
    mock) takes a prompt and a ModelConfig and returns a GenerationResult
    carrying the same efficiency metrics, so patterns and the evaluation
    harness never need to know which backend produced a generation.
    """

    @abstractmethod
    def generate(self, prompt: str, config: ModelConfig) -> GenerationResult: ...
