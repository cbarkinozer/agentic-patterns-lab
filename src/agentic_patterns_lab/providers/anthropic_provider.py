"""Calls the real Anthropic API -- a frontier-model calibration point, not
a local/offline backend like the others. Answers a validity question: is this
benchmark (realworld-py-v2 + context tiers + mocked-dependency sandbox) solvable
at a high rate by *any* model, or does the harness/prompt impose a ceiling
regardless of model size? If a frontier model also lands near the SLMs, the
harness or the prompt is the bottleneck, not model size.

Credentials: the zero-arg client resolves ANTHROPIC_API_KEY, or an
`ant auth login` profile.

Request surface (updated 2026-12-20 for Claude Opus 5.5 and other current
models): thinking is adaptive (`budget_tokens` and `{type: "disabled"}` are
rejected with a 400), depth is set by `output_config.effort`, and sampling
params (temperature/top_p/top_k) are rejected -- so none of the local sampling
knobs are sent. Not a controlled sampling comparison with the local models:
the point is a frontier reference point. Streams the response (large
max_tokens would otherwise risk HTTP timeouts).

No server-side refusal fallback on purpose: a fallback would silently swap in
a different model and contaminate the calibration point. A refusal is
recorded as finish_reason "refusal" (and scores as a failure).
"""

from __future__ import annotations

import os
import time

import anthropic

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.providers.base import InferenceProvider

# Room for adaptive thinking on top of the project's 16k answer cap.
API_MAX_TOKENS = 64000

# USD per 1M tokens (input, output); thinking is billed as output.
PRICES_PER_MTOK = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0)}


class BudgetExceeded(RuntimeError):
    """Raised before a call once the process's spend reaches APL_API_BUDGET_USD."""

_FINISH_REASON_MAP = {
    "end_turn": "stop",
    "stop_sequence": "stop",
    "max_tokens": "length",
    "refusal": "refusal",
}


class AnthropicProvider(InferenceProvider):
    def __init__(self, model: str, client: anthropic.Anthropic | None = None) -> None:
        self.model = model
        self.client = client or anthropic.Anthropic()
        # Hard spend cap for this process (2026-12-20, user budget is small):
        # APL_API_BUDGET_USD=10 stops further calls once estimated spend
        # reaches $10. One in-flight call can overshoot by its own cost.
        budget = os.environ.get("APL_API_BUDGET_USD")
        self.budget_usd = float(budget) if budget else None
        self.spent_usd = 0.0

    def generate(self, prompt: str, config: ModelConfig) -> GenerationResult:
        if config.backend != "api":
            raise ValueError(f"AnthropicProvider received a config for backend={config.backend!r}")

        kwargs: dict = {
            "model": self.model,
            "max_tokens": max(API_MAX_TOKENS, config.max_generation_tokens),
            "messages": [{"role": "user", "content": prompt}],
            "thinking": {"type": "adaptive", "display": "summarized"},
        }
        if config.effort:
            kwargs["output_config"] = {"effort": config.effort}

        if self.budget_usd is not None and self.spent_usd >= self.budget_usd:
            raise BudgetExceeded(f"API budget ${self.budget_usd:.2f} reached (spent ${self.spent_usd:.2f})")

        start = time.perf_counter()
        with self.client.messages.stream(**kwargs) as stream:
            response = stream.get_final_message()
        wall_clock_seconds = time.perf_counter() - start

        reasoning_parts = [b.thinking for b in response.content if b.type == "thinking" and b.thinking]
        text_parts = [b.text for b in response.content if b.type == "text"]

        prompt_tokens = response.usage.input_tokens
        generation_tokens = response.usage.output_tokens
        price_in, price_out = PRICES_PER_MTOK.get(self.model, (0.0, 0.0))
        self.spent_usd += (prompt_tokens * price_in + generation_tokens * price_out) / 1e6
        print(f"[api] spent so far ${self.spent_usd:.3f}", flush=True)

        return GenerationResult(
            text="".join(text_parts),
            reasoning_text="\n".join(reasoning_parts) or None,
            prompt_tokens=prompt_tokens,
            generation_tokens=generation_tokens,
            # Wall-clock-derived, includes network latency -- a rough cost
            # signal, not comparable to the local providers' decode TPS.
            prompt_tps=prompt_tokens / wall_clock_seconds if wall_clock_seconds else None,
            generation_tps=generation_tokens / wall_clock_seconds if wall_clock_seconds else None,
            peak_memory_bytes=None,
            wall_clock_seconds=wall_clock_seconds,
            finish_reason=_FINISH_REASON_MAP.get(response.stop_reason, response.stop_reason or "unknown"),
        )
