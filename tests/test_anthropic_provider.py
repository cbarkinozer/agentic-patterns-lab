from types import SimpleNamespace

from agentic_patterns_lab.core.schemas import ModelConfig
from agentic_patterns_lab.providers.anthropic_provider import THINKING_BUDGET_HIGH, AnthropicProvider


class _FakeMessages:
    def __init__(self, response, captured_kwargs):
        self._response = response
        self._captured_kwargs = captured_kwargs

    def create(self, **kwargs):
        self._captured_kwargs.update(kwargs)
        return self._response


class _FakeClient:
    def __init__(self, response, captured_kwargs):
        self.messages = _FakeMessages(response, captured_kwargs)


def _fake_response(text="def test_x():\n    assert True\n", stop_reason="end_turn", thinking_text=None):
    content = []
    if thinking_text is not None:
        content.append(SimpleNamespace(type="thinking", thinking=thinking_text))
    content.append(SimpleNamespace(type="text", text=text))
    return SimpleNamespace(
        content=content,
        usage=SimpleNamespace(input_tokens=42, output_tokens=7),
        stop_reason=stop_reason,
    )


def test_generate_without_thinking_sends_temperature_and_top_p():
    captured = {}
    client = _FakeClient(_fake_response(), captured)
    provider = AnthropicProvider("claude-sonnet-5", client=client)
    config = ModelConfig(checkpoint="claude-sonnet-5", backend="api", precision="api", thinking=False)

    result = provider.generate("write a test", config)

    assert captured["temperature"] == config.temperature
    assert captured["top_p"] == config.top_p
    assert "thinking" not in captured
    assert result.text == "def test_x():\n    assert True\n"
    assert result.prompt_tokens == 42
    assert result.generation_tokens == 7
    assert result.finish_reason == "stop"


def test_generate_with_thinking_forces_temperature_1_and_drops_top_p():
    captured = {}
    client = _FakeClient(_fake_response(thinking_text="let's see..."), captured)
    provider = AnthropicProvider("claude-sonnet-5", client=client)
    config = ModelConfig(checkpoint="claude-sonnet-5", backend="api", precision="api", thinking=True)

    result = provider.generate("write a test", config)

    assert captured["temperature"] == 1.0
    assert "top_p" not in captured
    assert captured["thinking"] == {"type": "enabled", "budget_tokens": THINKING_BUDGET_HIGH}
    assert captured["max_tokens"] == config.max_generation_tokens + THINKING_BUDGET_HIGH
    assert result.reasoning_text == "let's see..."


def test_max_tokens_finish_reason_maps_to_length():
    captured = {}
    client = _FakeClient(_fake_response(stop_reason="max_tokens"), captured)
    provider = AnthropicProvider("claude-sonnet-5", client=client)
    config = ModelConfig(checkpoint="claude-sonnet-5", backend="api", precision="api", thinking=False)

    result = provider.generate("write a test", config)

    assert result.finish_reason == "length"


def test_wrong_backend_raises():
    provider = AnthropicProvider("claude-sonnet-5", client=_FakeClient(_fake_response(), {}))
    config = ModelConfig(checkpoint="x", backend="mlx", precision="bf16")

    try:
        provider.generate("x", config)
        assert False, "expected ValueError"
    except ValueError:
        pass
