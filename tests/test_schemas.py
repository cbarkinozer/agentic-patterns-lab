import pytest
from pydantic import ValidationError

from agentic_patterns_lab.core.schemas import BenchmarkTask, ContextCard, ModelConfig


def _make_task(**overrides) -> BenchmarkTask:
    defaults = dict(
        id="t1",
        task_title="example::foo",
        repo="octocat/example",
        license="mit",
        dependency_level="L0",
        leaked=False,
        domain="cli",
        difficulty=1,
        commit_date="2026-06-28",
        source_file="example.py",
        func_name="foo",
        signature="def foo(x)",
        docstring="Does foo.",
        focal_function="def foo(x):\n    return x",
        cyclomatic_complexity=1,
        loc=2,
        context_cards={
            "A": ContextCard(text="def foo(x): ...", tokens={"m": 5}),
            "B": ContextCard(text="def foo(x): ...\n# stub", tokens={"m": 8}),
            "C": ContextCard(text="def foo(x): ...\n# mock hint", tokens={"m": 10}),
        },
        reference_module="def foo(x):\n    return x\n",
        has_failtopass=False,
    )
    defaults.update(overrides)
    return BenchmarkTask(**defaults)


def test_benchmark_task_context_for_tier():
    task = _make_task()
    assert task.context_for_tier("A") == "def foo(x): ..."
    assert "mock hint" in task.context_for_tier("C")


def test_benchmark_task_rejects_invalid_dependency_level():
    with pytest.raises(ValidationError):
        _make_task(dependency_level="L4")


def test_model_config_defaults_match_practical_profile():
    config = ModelConfig(checkpoint="Qwen3.5-4B", backend="mlx", precision="bf16")
    assert config.temperature == 0.6
    assert config.top_p == 0.95
    assert config.top_k == 20
    assert config.context_window == 32768
    assert config.max_generation_tokens == 16384
    # Seeded by default so runs are reproducible; guard against silently
    # reverting to None (which re-samples every run and confounds comparisons).
    assert config.seed == 0


def test_model_config_rejects_unknown_backend():
    with pytest.raises(ValidationError):
        ModelConfig(checkpoint="Qwen3.5-4B", backend="ollama", precision="bf16")
