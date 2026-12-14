from agentic_patterns_lab.core.schemas import ModelConfig
from agentic_patterns_lab.patterns.single_shot.graph import build_single_shot_graph
from agentic_patterns_lab.providers.mock import MockProvider


def test_single_shot_graph_invokes_provider_once_and_returns_its_result():
    provider = MockProvider(response_text="def test_x():\n    assert 1 == 1\n")
    config = ModelConfig(checkpoint="mock-model", backend="mock", precision="n/a")
    graph = build_single_shot_graph(provider)

    final_state = graph.invoke({"prompt": "write a test for foo", "config": config, "result": None})

    assert len(provider.calls) == 1
    assert provider.calls[0] == ("write a test for foo", config)
    assert final_state["result"].text == "def test_x():\n    assert 1 == 1\n"
