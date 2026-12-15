from agentic_patterns_lab.core.schemas import ModelConfig
from agentic_patterns_lab.patterns.prompt_chaining.graph import (
    PLAN_BUDGET_TOKENS,
    build_prompt_chaining_graph,
)
from agentic_patterns_lab.providers.mock import MockProvider


def test_prompt_chaining_graph_calls_provider_twice_and_threads_plan_into_test_prompt():
    provider = MockProvider(response_text="- covers the empty-input case\n")
    config = ModelConfig(
        checkpoint="mock-model", backend="mock", precision="n/a", max_generation_tokens=16384
    )
    graph = build_prompt_chaining_graph(provider)

    final_state = graph.invoke(
        {"context": "def foo(x): ...", "config": config, "plan_result": None, "test_result": None}
    )

    assert len(provider.calls) == 2
    plan_prompt, plan_config = provider.calls[0]
    test_prompt, test_config = provider.calls[1]

    assert "def foo(x): ..." in plan_prompt
    # step 2's prompt must carry step 1's actual output forward, not just its structure
    assert "covers the empty-input case" in test_prompt
    assert "def foo(x): ..." in test_prompt

    assert final_state["plan_result"].text == "- covers the empty-input case\n"
    assert final_state["test_result"].text == "- covers the empty-input case\n"


def test_plan_step_is_hard_capped_small_and_generate_step_keeps_full_budget():
    provider = MockProvider(response_text="- a plan\n")
    config = ModelConfig(
        checkpoint="mock-model", backend="mock", precision="n/a", max_generation_tokens=16384
    )
    graph = build_prompt_chaining_graph(provider)

    graph.invoke(
        {"context": "def foo(x): ...", "config": config, "plan_result": None, "test_result": None}
    )

    _, plan_config = provider.calls[0]
    _, test_config = provider.calls[1]
    assert plan_config.max_generation_tokens == PLAN_BUDGET_TOKENS  # plan hard-capped
    assert test_config.max_generation_tokens == 16384  # generation keeps the full budget


def test_both_prompts_tell_the_model_its_token_budget():
    provider = MockProvider(response_text="- a plan\n")
    config = ModelConfig(
        checkpoint="mock-model", backend="mock", precision="n/a", max_generation_tokens=16384
    )
    graph = build_prompt_chaining_graph(provider)

    graph.invoke(
        {"context": "def foo(x): ...", "config": config, "plan_result": None, "test_result": None}
    )

    plan_prompt = provider.calls[0][0]
    test_prompt = provider.calls[1][0]
    assert str(PLAN_BUDGET_TOKENS) in plan_prompt  # plan told its small budget
    assert "16384" in test_prompt  # generation told the full budget
