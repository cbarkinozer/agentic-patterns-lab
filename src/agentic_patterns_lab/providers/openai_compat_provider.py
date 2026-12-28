"""OpenAI-compatible HTTP backend: vLLM (CUDA) or llama.cpp's llama-server (GGUF).

Added 2026-12-28 to run the spec-first experiments on a free Colab GPU. The server
applies the model's chat template and does the batching: run APL_WORKERS > 1
runner threads and their requests are decoded together (vLLM continuous batching,
or llama-server with `-np N` slots). Standard library only.

Env: APL_OAI_URL (default http://localhost:8000/v1), APL_OAI_FLAVOR = vllm | llamacpp
(llama.cpp names the penalty `repeat_penalty`), APL_OAI_TIMEOUT seconds (default 1800).

Results from this backend are not comparable with MLX results (different kernels,
precision and sampler): compare arms run on the same backend only.
"""

from __future__ import annotations

import json
import os
import time
import urllib.request

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.providers.base import InferenceProvider

THINK_END = "</think>"


def split_thinking(text: str, reasoning: str | None) -> tuple[str | None, str]:
    """Servers with a reasoning parser return it separately; otherwise split on </think>."""
    if reasoning:
        return reasoning, text.strip()
    if THINK_END in text:
        head, _, tail = text.partition(THINK_END)
        return head.replace("<think>", "").strip(), tail.strip()
    return None, text


class OpenAICompatProvider(InferenceProvider):
    def __init__(self, model: str, base_url: str | None = None) -> None:
        self.model = model
        self.base_url = (base_url or os.environ.get("APL_OAI_URL", "http://localhost:8000/v1")).rstrip("/")
        self.flavor = os.environ.get("APL_OAI_FLAVOR", "vllm")
        self.timeout = float(os.environ.get("APL_OAI_TIMEOUT", "1800"))
        if not self.base_url.startswith(("http://", "https://")):
            raise ValueError(f"APL_OAI_URL must be an http(s) URL, got {self.base_url!r}")

    def payload(self, prompt: str, config: ModelConfig) -> dict[str, object]:
        body: dict[str, object] = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": config.max_generation_tokens,
            "temperature": config.temperature,
            "top_p": config.top_p,
            "top_k": config.top_k,
            "min_p": config.min_p,
            "presence_penalty": config.presence_penalty,
            "chat_template_kwargs": {"enable_thinking": config.thinking},
        }
        penalty_key = "repeat_penalty" if self.flavor == "llamacpp" else "repetition_penalty"
        body[penalty_key] = config.repetition_penalty
        if config.seed is not None:
            body["seed"] = config.seed
        return body

    def generate(self, prompt: str, config: ModelConfig) -> GenerationResult:
        if config.backend != "openai":
            raise ValueError(f"OpenAICompatProvider received a config for backend={config.backend!r}")
        request = urllib.request.Request(  # noqa: S310 -- scheme checked in __init__
            f"{self.base_url}/chat/completions",
            data=json.dumps(self.payload(prompt, config)).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        start = time.perf_counter()
        with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310 -- see __init__
            data = json.loads(response.read().decode("utf-8"))
        wall = time.perf_counter() - start
        choice = data["choices"][0]
        message = choice["message"]
        reasoning, text = split_thinking(
            message.get("content") or "",
            message.get("reasoning_content") or message.get("reasoning"),
        )
        usage = data.get("usage") or {}
        gen_tokens = int(usage.get("completion_tokens", 0))
        return GenerationResult(
            text=text,
            reasoning_text=reasoning,
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            generation_tokens=gen_tokens,
            generation_tps=gen_tokens / wall if wall > 0 else None,
            wall_clock_seconds=wall,
            finish_reason=str(choice.get("finish_reason") or "unknown"),
        )
