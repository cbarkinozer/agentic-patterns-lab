from __future__ import annotations

import time

import mlx.core as mx
from mlx_lm import load, stream_generate
from mlx_lm.sample_utils import make_logits_processors, make_sampler

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.providers.base import InferenceProvider


class MLXProvider(InferenceProvider):
    """Direct mlx-lm backend for Apple Silicon.

    Loads the model/tokenizer once per instance (reused across calls) and
    reports mlx-lm's own per-call timing (prompt_tps, generation_tps,
    peak_memory) instead of re-measuring it independently -- those numbers
    come straight from mlx-lm's generation loop.
    """

    def __init__(self, model_path: str) -> None:
        self.model_path = model_path
        self.model, self.tokenizer = load(model_path)

    def generate(self, prompt: str, config: ModelConfig) -> GenerationResult:
        if config.backend != "mlx":
            raise ValueError(f"MLXProvider received a config for backend={config.backend!r}")

        if config.seed is not None:
            mx.random.seed(config.seed)

        formatted_prompt = self.tokenizer.apply_chat_template(
            [{"role": "user", "content": prompt}],
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=config.thinking,
        )

        prompt_token_count = len(self.tokenizer.encode(formatted_prompt))
        if prompt_token_count >= config.context_window:
            raise ValueError(
                f"Prompt ({prompt_token_count} tokens) already exceeds the configured "
                f"context window ({config.context_window} tokens)."
            )

        sampler = make_sampler(
            temp=config.temperature,
            top_p=config.top_p,
            top_k=config.top_k,
            min_p=config.min_p,
        )
        logits_processors = make_logits_processors(
            repetition_penalty=config.repetition_penalty,
            presence_penalty=config.presence_penalty or None,
        )

        chunks: list[str] = []
        last_response = None
        start = time.perf_counter()
        for response in stream_generate(
            self.model,
            self.tokenizer,
            formatted_prompt,
            max_tokens=config.max_generation_tokens,
            sampler=sampler,
            logits_processors=logits_processors,
        ):
            chunks.append(response.text)
            last_response = response
        wall_clock_seconds = time.perf_counter() - start

        if last_response is None:
            raise RuntimeError("mlx-lm produced no generation output")

        reasoning_text, final_text = _split_thinking(
            "".join(chunks), self.tokenizer, enabled=config.thinking
        )

        return GenerationResult(
            text=final_text,
            reasoning_text=reasoning_text,
            prompt_tokens=last_response.prompt_tokens,
            generation_tokens=last_response.generation_tokens,
            prompt_tps=last_response.prompt_tps,
            generation_tps=last_response.generation_tps,
            peak_memory_bytes=int(last_response.peak_memory * 1e9),
            wall_clock_seconds=wall_clock_seconds,
            finish_reason=last_response.finish_reason or "unknown",
        )


def _split_thinking(raw_text: str, tokenizer, enabled: bool) -> tuple[str | None, str]:
    """Split a raw generation into (reasoning_text, final_text).

    `enabled` is the per-call `config.thinking` flag, not
    `tokenizer.has_thinking` (whether the model is *capable* of thinking) --
    those are different things. When thinking was off for this call, the
    model never emits a `<think>` block at all, so there is no "ran out of
    budget mid-thought" case to detect; the whole completion is the answer.

    Uses the tokenizer's own inferred think-end marker (mlx-lm detects this
    per-model) rather than hardcoding `</think>`. Only the *closing* marker
    is searched for in the completion: when `enable_thinking=True`, mlx-lm's
    chat template inserts the opening `<think>` into the prompt itself (as
    the assistant preamble), so the model never re-emits it -- requiring
    both tags in the completion would always miss the split.

    If thinking was enabled but the closing marker never appears, the model
    exhausted its token budget while still "thinking" and produced no final
    answer; the whole completion is returned as reasoning with an empty
    final text, which is itself a real signal (budget-exhausted-mid-thought),
    not an error.
    """
    if not enabled or not tokenizer.has_thinking:
        return None, raw_text

    think_end = tokenizer.think_end
    end_idx = raw_text.find(think_end)
    if end_idx == -1:
        return raw_text, ""

    think_start = tokenizer.think_start
    start_idx = raw_text.find(think_start)
    reasoning_start = start_idx + len(think_start) if start_idx != -1 else 0
    reasoning = raw_text[reasoning_start:end_idx].strip()
    final = raw_text[end_idx + len(think_end) :].strip()
    return reasoning, final
