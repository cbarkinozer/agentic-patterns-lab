from agentic_patterns_lab.core.schemas import ModelConfig
from agentic_patterns_lab.patterns.react.graph import MAX_TOOL_CALLS, build_react_graph
from agentic_patterns_lab.providers.mock import MockProvider

REFERENCE = """
def add(a, b):
    return a + b
"""

FINAL_ANSWER_TURN = (
    "Thought: this looks right.\n"
    "Action: Final Answer\n"
    "Action Input:\n```python\ndef test_add():\n    assert add(2, 3) == 5\n```\n"
)
RUN_TEST_TURN_WRONG = (
    "Thought: let me check.\n"
    "Action: run_test\n"
    "Action Input:\n```python\ndef test_add():\n    assert add(2, 3) == 999\n```\n"
)
RUN_TEST_TURN_CORRECT = (
    "Thought: fixing based on the observation.\n"
    "Action: run_test\n"
    "Action Input:\n```python\ndef test_add():\n    assert add(2, 3) == 5\n```\n"
)


def _initial_state(context="write a test for add"):
    return {
        "context": context,
        "config": ModelConfig(checkpoint="mock-model", backend="mock", precision="n/a"),
        "func_name": "add",
        "reference_module": REFERENCE,
        "transcript": "",
        "last_agent_text": "",
        "tool_calls_used": 0,
        "final_result": None,
        "cumulative_prompt_tokens": 0,
        "cumulative_generation_tokens": 0,
        "cumulative_wall_clock_seconds": 0.0,
    }


def test_finalizes_immediately_when_model_skips_the_tool():
    provider = MockProvider(responses=[FINAL_ANSWER_TURN])
    graph = build_react_graph(provider)

    final_state = graph.invoke(_initial_state())

    assert len(provider.calls) == 1
    assert final_state["tool_calls_used"] == 0
    assert "assert add(2, 3) == 5" in final_state["final_result"].text


def test_runs_tool_then_incorporates_observation_into_next_turn():
    provider = MockProvider(responses=[RUN_TEST_TURN_WRONG, FINAL_ANSWER_TURN])
    graph = build_react_graph(provider)

    final_state = graph.invoke(_initial_state())

    assert len(provider.calls) == 2
    assert final_state["tool_calls_used"] == 1
    # the second call's prompt must contain the real failure observation from
    # the first turn's (wrong) candidate, not just the original context
    second_prompt = provider.calls[1][0]
    assert "failed" in second_prompt
    assert "test_failed" in second_prompt
    assert final_state["final_result"].text == FINAL_ANSWER_TURN


def test_stops_after_max_tool_calls_even_if_model_never_says_final_answer():
    # model stubbornly keeps calling run_test with a wrong answer forever --
    # the loop must still terminate, not hang.
    provider = MockProvider(responses=[RUN_TEST_TURN_WRONG] * 10)
    graph = build_react_graph(provider)

    final_state = graph.invoke(_initial_state())

    assert final_state["tool_calls_used"] == MAX_TOOL_CALLS
    assert len(provider.calls) == MAX_TOOL_CALLS + 1
    assert final_state["final_result"] is not None


def test_running_tool_against_the_actually_correct_candidate_passes():
    provider = MockProvider(responses=[RUN_TEST_TURN_CORRECT, FINAL_ANSWER_TURN])
    graph = build_react_graph(provider)

    final_state = graph.invoke(_initial_state())

    assert "passed" in final_state["transcript"]
