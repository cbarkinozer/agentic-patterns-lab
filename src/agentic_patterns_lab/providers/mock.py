from __future__ import annotations

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.providers.base import InferenceProvider

_DEFAULT_RESPONSE = "def test_placeholder():\n    assert True\n"


class MockProvider(InferenceProvider):
    """Deterministic fake provider for tests and graph wiring: echoes a
    fixed or caller-supplied response instead of calling a real model, and
    records every call it received for assertions in tests. For multi-turn
    patterns (ReAct, reflection, repair loops), pass `responses` -- each
    call returns the next item in order, holding at the last one once
    exhausted, so a test can script a specific turn-by-turn conversation.
    """

    def __init__(
        self, response_text: str = _DEFAULT_RESPONSE, responses: list[str] | None = None
    ) -> None:
        self.response_text = response_text
        self.responses = responses
        self.calls: list[tuple[str, ModelConfig]] = []

    def generate(self, prompt: str, config: ModelConfig) -> GenerationResult:
        self.calls.append((prompt, config))
        if self.responses is not None:
            text = self.responses[min(len(self.calls) - 1, len(self.responses) - 1)]
        else:
            text = self.response_text
        return GenerationResult(
            text=text,
            reasoning_text=None,
            prompt_tokens=len(prompt.split()),
            generation_tokens=len(text.split()),
            prompt_tps=None,
            generation_tps=None,
            peak_memory_bytes=None,
            wall_clock_seconds=0.0,
            finish_reason="stop",
        )
