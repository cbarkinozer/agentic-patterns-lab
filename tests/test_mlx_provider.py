from pathlib import Path

import pytest

from agentic_patterns_lab.core.schemas import ModelConfig

MODEL_PATH = "mlx-community/Qwen3.5-4B-MLX-bf16"
_HF_CACHE = Path.home() / ".cache/huggingface/hub/models--mlx-community--Qwen3.5-4B-MLX-bf16"

pytestmark = pytest.mark.skipif(
    not _HF_CACHE.exists(),
    reason="Qwen3.5-4B-MLX-bf16 weights not downloaded yet",
)


@pytest.fixture(scope="module")
def provider():
    from agentic_patterns_lab.providers.mlx_provider import MLXProvider

    return MLXProvider(MODEL_PATH)


def test_mlx_provider_generates_text_with_timing_metrics(provider):
    config = ModelConfig(
        checkpoint=MODEL_PATH,
        backend="mlx",
        precision="bf16",
        thinking=False,
        max_generation_tokens=256,
    )

    result = provider.generate(
        "Write a one-line Python docstring for a function that adds two numbers.",
        config,
    )

    assert result.text
    assert result.generation_tokens > 0
    assert result.prompt_tokens > 0
    assert result.generation_tps is not None and result.generation_tps > 0
    assert result.wall_clock_seconds > 0


def test_mlx_provider_rejects_mismatched_backend(provider):
    config = ModelConfig(checkpoint=MODEL_PATH, backend="llamacpp", precision="Q8_0")
    with pytest.raises(ValueError):
        provider.generate("irrelevant", config)
