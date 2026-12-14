from agentic_patterns_lab.core.schemas import ModelConfig
from agentic_patterns_lab.providers.mock import MockProvider


def test_mock_provider_returns_configured_response_and_records_call():
    provider = MockProvider(response_text="def test_x():\n    assert 1 == 1\n")
    config = ModelConfig(checkpoint="mock-model", backend="mock", precision="n/a")

    result = provider.generate("write a test for foo", config)

    assert result.text == "def test_x():\n    assert 1 == 1\n"
    assert result.finish_reason == "stop"
    assert len(provider.calls) == 1
    assert provider.calls[0][0] == "write a test for foo"
    assert provider.calls[0][1] is config
