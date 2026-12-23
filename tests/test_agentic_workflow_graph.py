from agentic_patterns_lab.core.schemas import ModelConfig
from agentic_patterns_lab.patterns.agentic_workflow.graph import (
    FALLBACK_TASK,
    build_agentic_workflow_graph,
    initial_state,
    parse_plan,
    parse_verdict,
)
from agentic_patterns_lab.patterns.react.graph import SYSTEM_PROMPT_HEADER
from agentic_patterns_lab.providers.mock import MockProvider

REFERENCE = """
def add(a, b):
    return a + b
"""
CONFIG = ModelConfig(checkpoint="mock-model", backend="mock", precision="n/a")

PLAN = "1. adding positives\n2. adding negatives\n"
GOOD_1 = "def test_pos():\n    assert add(2, 3) == 5\n"
GOOD_2 = GOOD_1 + "\ndef test_neg():\n    assert add(-1, -1) == -2\n"
BAD_2 = GOOD_1 + "\ndef test_neg():\n    assert add(-1, -1) == 99\n"


def final(code: str) -> str:
    return f"Thought: done.\nAction: Final Answer\nAction Input:\n```python\n{code}```\n"


APPROVE = "Thought: fine.\nAction: Final Answer\nAction Input:\nVerdict: APPROVED\n"
ISSUES = "Thought: wrong value.\nAction: Final Answer\nAction Input:\nVerdict: ISSUES\n- test_neg expects 99\n"


def _run(responses, **kw):
    provider = MockProvider(responses=responses)
    graph = build_agentic_workflow_graph(provider, **kw)
    state = graph.invoke(initial_state("def add(a, b): ...", CONFIG, "add", REFERENCE))
    return provider, state


def test_parsers():
    assert parse_plan(PLAN, 5) == ["adding positives", "adding negatives"]
    assert parse_plan(PLAN, 1) == ["adding positives"]
    assert parse_plan("no list here", 3) == [FALLBACK_TASK]
    assert parse_verdict("Verdict: APPROVED")
    assert parse_verdict("**Verdict:** approved")
    assert not parse_verdict("Verdict: ISSUES\n- x")
    assert not parse_verdict("looks APPROVED to me")  # no verdict line


def test_happy_path_plan_two_tasks_each_approved_then_final_approved():
    provider, state = _run([PLAN, final(GOOD_1), APPROVE, final(GOOD_2), APPROVE, APPROVE])
    assert len(provider.calls) == 6
    assert state["tasks"] == ["adding positives", "adding negatives"]
    assert state["subagent_runs"] == 5  # 2 implement + 2 review + 1 final review
    assert state["accepted_passes"]
    assert "test_neg" in state["final_result"].text
    assert state["final_result"].text.startswith("```python")
    # Implementer for task 2 is shown the accepted module, reviewer header is distinct.
    assert "already written and accepted" in provider.calls[3][0]
    assert "independent reviewer" in provider.calls[2][0]


def test_fix_loop_repairs_a_rejected_task():
    provider, state = _run(
        [PLAN, final(GOOD_1), APPROVE, final(BAD_2), ISSUES, final(GOOD_2), APPROVE, APPROVE]
    )
    assert "test_neg expects 99" in provider.calls[5][0]  # fresh fixer sees issues
    assert state["accepted_passes"]
    assert "== -2" in state["final_result"].text


def test_gate_rejects_failing_candidate_and_keeps_passing_module():
    # Task 2's implementer and its fixer both write a failing module; the cap parks
    # the task and the gate keeps task 1's passing module.
    provider, state = _run(
        [PLAN, final(GOOD_1), APPROVE, final(BAD_2), ISSUES, final(BAD_2), ISSUES, APPROVE]
    )
    assert state["accepted_passes"]
    assert "test_neg" not in state["final_result"].text
    assert [e["accepted"] for e in state["ledger"] if "accepted" in e] == [True, False, False]


def test_control_reproduces_p01_prompt():
    # No planner, no reviews, 3 tool calls: the only call is P01's own first prompt.
    provider, state = _run([final(GOOD_1)], max_tasks=0, review=False, subagent_tool_calls=3)
    assert len(provider.calls) == 1
    assert provider.calls[0][0] == SYSTEM_PROMPT_HEADER.format(context="def add(a, b): ...")
    assert state["accepted_passes"]
