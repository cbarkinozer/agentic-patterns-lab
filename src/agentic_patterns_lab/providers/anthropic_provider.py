"""Calls the real Anthropic API -- a frontier-model calibration point, not
a local/offline backend like the others. Added specifically to answer a
validity question the paper never closed: is this project's benchmark
(realworld-py-v2 + context tiers + mocked-dependency sandbox) actually
solvable at a high rate by *any* model, or does the harness itself impose
an unfair ceiling regardless of model size?

Requires ANTHROPIC_API_KEY in the environment. top_k/min_p/repetition_penalty
/presence_penalty aren't exposed by this API and are silently ignored --
not approximated -- since the point of this provider is a frontier
reference point, not a controlled sampling-parameter comparison with the
local providers.
"""

from __future__ import annotations

import time

import anthropic

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.providers.base import InferenceProvider

# Anthropic's extended thinking takes a numeric token budget, not a named
# low/medium/high tier (unlike e.g. OpenAI's reasoning_effort) -- "high" is
# mapped to this fixed budget, matching the project's own 8192-token output
# convention used elsewhere, since there's no official tier to defer to.
THINKING_BUDGET_HIGH = 8192

_FINISH_REASON_MAP = {
    "end_turn": "stop",
    "stop_sequence": "stop",
    "max_tokens": "length",
}


class AnthropicProvider(InferenceProvider):
    def __init__(self, model: str, client: anthropic.Anthropic | None = None) -> None:
        self.model = model
        self.client = client or anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env

    def generate(self, prompt: str, config: ModelConfig) -> GenerationResult:
        if config.backend != "api":
            raise ValueError(f"AnthropicProvider received a config for backend={config.backend!r}")

        kwargs: dict = {
            "model": self.model,
            "max_tokens": config.max_generation_tokens,
            "temperature": config.temperature,
            "top_p": config.top_p,
            "messages": [{"role": "user", "content": prompt}],
        }
        if config.thinking:
            # Extended thinking requires temperature=1 and forbids top_p
            # being set alongside it; max_tokens must exceed the thinking
            # budget since it covers both thinking and the final answer.
            kwargs["temperature"] = 1.0
            del kwargs["top_p"]
            kwargs["max_tokens"] = config.max_generation_tokens + THINKING_BUDGET_HIGH
            kwargs["thinking"] = {"type": "enabled", "budget_tokens": THINKING_BUDGET_HIGH}

        start = time.perf_counter()
        response = self.client.messages.create(**kwargs)
        wall_clock_seconds = time.perf_counter() - start

        reasoning_parts = [b.thinking for b in response.content if b.type == "thinking"]
        text_parts = [b.text for b in response.content if b.type == "text"]

        prompt_tokens = response.usage.input_tokens
        generation_tokens = response.usage.output_tokens

        return GenerationResult(
            text="".join(text_parts),
            reasoning_text="\n".join(reasoning_parts) or None,
            prompt_tokens=prompt_tokens,
            generation_tokens=generation_tokens,
            # Wall-clock-derived, includes network latency -- not a true
            # decode-speed number, not directly comparable to the local
            # providers' mlx-lm-reported TPS. Kept as a rough cost signal.
            prompt_tps=prompt_tokens / wall_clock_seconds if wall_clock_seconds else None,
            generation_tps=generation_tokens / wall_clock_seconds if wall_clock_seconds else None,
            peak_memory_bytes=None,
            wall_clock_seconds=wall_clock_seconds,
            finish_reason=_FINISH_REASON_MAP.get(response.stop_reason, response.stop_reason or "unknown"),
        )
