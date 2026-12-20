from types import SimpleNamespace

from agentic_patterns_lab.core.schemas import ModelConfig
from agentic_patterns_lab.providers.anthropic_provider import API_MAX_TOKENS, AnthropicProvider


class _FakeStream:
    def __init__(self, response):
        self._response = response

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        return self._response


class _FakeMessages:
    def __init__(self, response, captured_kwargs):
        self._response = response
        self._captured_kwargs = captured_kwargs

    def stream(self, **kwargs):
        self._captured_kwargs.update(kwargs)
        return _FakeStream(self._response)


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


def _config(**kw):
    return ModelConfig(checkpoint="claude-opus-5-5", backend="api", precision="api", **kw)


def test_sends_no_sampling_params_and_adaptive_thinking():
    captured = {}
    provider = AnthropicProvider("claude-opus-5-5", client=_FakeClient(_fake_response(thinking_text="hmm"), captured))

    result = provider.generate("write a test", _config(effort="high"))

    for banned in ("temperature", "top_p", "top_k"):
        assert banned not in captured
    assert captured["thinking"]["type"] == "adaptive"
    assert "budget_tokens" not in captured["thinking"]
    assert captured["output_config"] == {"effort": "high"}
    assert captured["max_tokens"] == API_MAX_TOKENS
    assert result.text == "def test_x():\n    assert True\n"
    assert result.reasoning_text == "hmm"
    assert result.prompt_tokens == 42
    assert result.generation_tokens == 7
    assert result.finish_reason == "stop"


def test_no_effort_means_no_output_config():
    captured = {}
    AnthropicProvider("m", client=_FakeClient(_fake_response(), captured)).generate("x", _config())
    assert "output_config" not in captured


def test_finish_reasons_map():
    for stop, expected in (("max_tokens", "length"), ("refusal", "refusal")):
        provider = AnthropicProvider("m", client=_FakeClient(_fake_response(stop_reason=stop), {}))
        assert provider.generate("x", _config()).finish_reason == expected


def test_wrong_backend_raises():
    provider = AnthropicProvider("m", client=_FakeClient(_fake_response(), {}))
    config = ModelConfig(checkpoint="x", backend="mlx", precision="bf16")
    try:
        provider.generate("x", config)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_budget_guard_stops_calls_after_limit(monkeypatch):
    from agentic_patterns_lab.providers.anthropic_provider import BudgetExceeded

    monkeypatch.setenv("APL_API_BUDGET_USD", "0.0001")
    calls = {}
    provider = AnthropicProvider("claude-opus-5-5", client=_FakeClient(_fake_response(), calls))
    provider.generate("x", _config())  # 42 in + 7 out tokens -> ~$0.0003, crosses the cap
    try:
        provider.generate("x", _config())
        assert False, "expected BudgetExceeded"
    except BudgetExceeded:
        pass
