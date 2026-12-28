"""Shared dataset/model/sample config for every pattern's runner -- pulled
out of single_shot/run.py once a second pattern (prompt_chaining) needed the
exact same model registry, so it's defined once instead of drifting across
copies as more patterns are added.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from agentic_patterns_lab.core.schemas import ContextTier

DATASET_PATH = Path(os.environ.get(
    "APL_DATASET_PATH",  # set on machines other than the lab Mac (e.g. Colab)
    "/Users/cbarkinozer/Documents/GitHub/slm_test_generation/TestEval/data/"
    "realworld-py-v2-tier-B.jsonl",
))
TIERS: tuple[ContextTier, ...] = ("A", "B", "C")

# APL_MODEL selects which checkpoint + sampling profile to run (one variable at a
# time -- model and its own recommended sampling params change together, never
# silently mixed with another model's defaults).
MODEL_PROFILES = {
    "qwen3.5-4b": {
        "checkpoint": "mlx-community/Qwen3.5-4B-MLX-bf16",
        "backend": "mlx",
        "precision": "bf16",
        "kwargs": {},  # ModelConfig defaults already match this model's practical profile
    },
    "lfm3-1.7b": {
        "checkpoint": "LiquidAI/LFM3-1.7B-MLX-bf16",
        "backend": "mlx",
        "precision": "bf16",
        # LFM3 model card's "general (chat, tools, agents, coding)" profile
        "kwargs": {
            "temperature": 0.1,
            "top_k": 50,
            "top_p": 1.0,
            "repetition_penalty": 1.1,
        },
    },
    # 2026-12-28: LFM3 1.7B on a CUDA/GGUF server (vLLM or llama-server), for Colab.
    # Same sampling profile as lfm3-1.7b; results are NOT comparable with the MLX runs.
    "lfm3-1.7b-oai": {
        "checkpoint": os.environ.get("APL_OAI_MODEL", "LiquidAI/LFM3-1.7B"),
        "backend": "openai",
        "precision": os.environ.get("APL_OAI_PRECISION", "fp16"),
        "kwargs": {
            "temperature": 0.1,
            "top_k": 50,
            "top_p": 1.0,
            "repetition_penalty": 1.1,
        },
    },
    "gemma-4-e2b-it": {
        "checkpoint": "mlx-community/gemma-4-e2b-it-bf16",
        "backend": "mlx",
        "precision": "bf16",
        # google/gemma-4-E2B-it model card: one standardized sampling config
        # for every task, thinking on or off (same config across the Gemma 4
        # family, including the larger E4B-it).
        "kwargs": {
            "temperature": 1.0,
            "top_p": 0.95,
            "top_k": 64,
            "thinking": True,
        },
    },
    "claude-sonnet-5-5": {
        "checkpoint": "claude-sonnet-5-5",
        "backend": "api",
        "precision": "api",
        # Frontier calibration point actually used (user, 2026-12-20: Sonnet
        # instead of Opus for budget, smoke sample only). Adaptive thinking;
        # effort "medium" pinned (model default is "high"). No sampling params.
        "kwargs": {"effort": "medium"},
    },
    "claude-opus-5-5": {
        "checkpoint": "claude-opus-5-5",
        "backend": "api",
        "precision": "api",  # not a meaningful axis for a remote-weights model
        # Frontier calibration point (2026-12-20), not part of the SLM
        # comparison proper. Adaptive thinking (always on for this model);
        # effort "medium" (= this model's default), pinned explicitly so the
        # run record is unambiguous; chosen for the user's small budget
        # ($5-20). Sampling params are not sent (the API rejects them).
        "kwargs": {"effort": "medium"},
    },
}


def build_provider(profile: dict):
    backend = profile["backend"]
    if backend == "mlx":
        # APL_BATCH > 1 (2026-12-25): continuous-batching engine shared by the
        # APL_WORKERS runner threads (see providers/mlx_batch_provider.py and
        # domains/unit_test_generation/parallel.py). Unset/1 = the original
        # sequential MLXProvider, byte for byte.
        batch = int(os.environ.get("APL_BATCH", "1"))
        if batch > 1:
            from agentic_patterns_lab.providers.mlx_batch_provider import MLXBatchProvider

            return MLXBatchProvider(profile["checkpoint"], max_batch=batch)
        from agentic_patterns_lab.providers.mlx_provider import MLXProvider

        return MLXProvider(profile["checkpoint"])
    if backend == "openai":
        from agentic_patterns_lab.providers.openai_compat_provider import OpenAICompatProvider

        return OpenAICompatProvider(profile["checkpoint"])
    if backend == "api":
        from agentic_patterns_lab.providers.anthropic_provider import AnthropicProvider

        return AnthropicProvider(profile["checkpoint"])
    raise ValueError(f"No provider wired up for backend={backend!r}")

# APL_SAMPLE selects the task subset -- a fixed id-list file under configs/, or
# "full" for the unfiltered 300-task dataset. Same output schema either way; only
# the task list and output filename differ.
SAMPLES = {
    "full": None,
    "light": Path("configs/light_sample_ids.json"),  # 100 tasks, 25/level
    "smoke": Path("configs/smoke_sample_ids.json"),  # 30 tasks, ~7-8/level
}


def load_done(output_path: Path) -> set[tuple[str, str]]:
    done: set[tuple[str, str]] = set()
    if not output_path.exists():
        return done
    with output_path.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            done.add((record["task_id"], record["tier"]))
    return done


def build_langfuse_callbacks() -> list:
    # Opt-in via env vars (self-hosted Langfuse, see langfuse/ dir) -- no code
    # change needed to turn tracing on/off for a given run.
    if not os.environ.get("LANGFUSE_PUBLIC_KEY"):
        return []
    from langfuse.langchain import CallbackHandler

    return [CallbackHandler()]
