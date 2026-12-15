from agentic_patterns_lab.core.schemas import ModelConfig
from agentic_patterns_lab.patterns.prompt_chaining.graph import build_prompt_chaining_graph
from agentic_patterns_lab.providers.mock import MockProvider


def test_prompt_chaining_graph_calls_provider_twice_and_threads_plan_into_test_prompt():
    provider = MockProvider(response_text="- covers the empty-input case\n")
    config = ModelConfig(checkpoint="mock-model", backend="mock", precision="n/a")
    graph = build_prompt_chaining_graph(provider)

    final_state = graph.invoke(
        {"context": "def foo(x): ...", "config": config, "plan_result": None, "test_result": None}
    )

    assert len(provider.calls) == 2
    plan_prompt, plan_config = provider.calls[0]
    test_prompt, test_config = provider.calls[1]

    assert "def foo(x): ..." in plan_prompt
    assert plan_config == config
    assert test_config == config
    # step 2's prompt must carry step 1's actual output forward, not just its structure
    assert "covers the empty-input case" in test_prompt
    assert "def foo(x): ..." in test_prompt

    assert final_state["plan_result"].text == "- covers the empty-input case\n"
    assert final_state["test_result"].text == "- covers the empty-input case\n"
