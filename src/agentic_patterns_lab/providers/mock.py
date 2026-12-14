from __future__ import annotations

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.providers.base import InferenceProvider

_DEFAULT_RESPONSE = "def test_placeholder():\n    assert True\n"


class MockProvider(InferenceProvider):
    """Deterministic fake provider for tests and graph wiring: echoes a
    fixed or caller-supplied response instead of calling a real model, and
    records every call it received for assertions in tests.
    """

    def __init__(self, response_text: str = _DEFAULT_RESPONSE) -> None:
        self.response_text = response_text
        self.calls: list[tuple[str, ModelConfig]] = []

    def generate(self, prompt: str, config: ModelConfig) -> GenerationResult:
        self.calls.append((prompt, config))
        return GenerationResult(
            text=self.response_text,
            reasoning_text=None,
            prompt_tokens=len(prompt.split()),
            generation_tokens=len(self.response_text.split()),
            prompt_tps=None,
            generation_tps=None,
            peak_memory_bytes=None,
            wall_clock_seconds=0.0,
            finish_reason="stop",
        )
