"""P01 (ReAct / single agent with tools) as a LangGraph with a bounded loop.

One agent, one real tool (`run_test`: execute the candidate pytest module
against the real reference module in the sandbox and report pass/fail +
error output). The model decides each turn, via its own Thought, whether to
call the tool again or finalize -- classic ReAct (Yao et al., 2023)
interleaving of Thought/Action/Observation, not a fixed-count repair
pipeline (that's P06, a separate, later experiment).

Only one tool is implemented here (test execution): "source inspection" and
"dependency lookup" from the roadmap's P01 description aren't available yet
-- the dataset only gives each task's tier-specific context card, no
browsable repo, so there's nothing further to inspect right now. Scoped
deliberately, not hidden.

Bounded by MAX_TOOL_CALLS (harness feature, not part of the pattern itself):
after that many run_test calls, the next agent turn is forced to finalize
regardless of what it asks for, so a model that never says "Final Answer"
can't loop forever.
"""

from __future__ import annotations

import os
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.evaluation.sandbox import extract_code_block, run_generated_test
from agentic_patterns_lab.patterns.single_shot.run import CALL_CONTRACT_LINE
from agentic_patterns_lab.providers.base import InferenceProvider

MAX_TOOL_CALLS = 3

# APL_CALL_CONTRACT=1 inserts the same call-contract sentence P00 uses, at the
# same spot (right after the first sentence). Added 2026-12-25: before this the
# toggle never reached P01/P01nt (or P22's implementer), only the patterns that
# import single_shot's PROMPT_PREFIX. OFF keeps the header byte-identical.
_CALL_CONTRACT = CALL_CONTRACT_LINE if os.environ.get("APL_CALL_CONTRACT") == "1" else ""
SYSTEM_PROMPT_HEADER = (
    "Write a pytest test module for the following Python function. "
    + _CALL_CONTRACT
    + "You have "
    "access to one tool:\n\n"
    "run_test: executes your candidate pytest module against the real function "
    "and reports whether it passed, plus the error output if it failed.\n\n"
    "Respond every turn in exactly this format:\n"
    "Thought: <your reasoning>\n"
    "Action: run_test or Final Answer\n"
    "Action Input:\n```python\n<the full pytest module>\n```\n\n"
    "Use run_test to check your test actually passes before finalizing. Once "
    "you are confident it is correct, respond with Action: Final Answer.\n\n"
    "{context}\n"
)
OBSERVATION_TEMPLATE = (
    "\nObservation: {outcome}. {detail}\n\n"
    "Continue with the next Thought/Action/Action Input.\n"
)
FORCE_FINAL_NOTE = (
    "\nObservation: you have used all {max_calls} run_test attempts. Respond now "
    "with Action: Final Answer and your best candidate code -- no more run_test calls "
    "will be executed.\n\n"
)


def _parse_action(text: str) -> str | None:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("action:"):
            return stripped.split(":", 1)[1].strip().lower()
    return None


class ReActState(TypedDict):
    context: str
    config: ModelConfig
    func_name: str
    reference_module: str
    transcript: str
    last_agent_text: str
    tool_calls_used: int
    final_result: GenerationResult | None
    cumulative_prompt_tokens: int
    cumulative_generation_tokens: int
    cumulative_wall_clock_seconds: float


def build_react_graph(
    provider: InferenceProvider,
    max_tool_calls: int = MAX_TOOL_CALLS,
    system_prompt_header: str = SYSTEM_PROMPT_HEADER,
):
    # system_prompt_header must contain "{context}". The default is P01's own
    # header (P01 runs are unchanged); P22 passes other role headers (reviewer)
    # to reuse this exact loop as a sub-agent.
    # max_tool_calls is a harness knob, not part of the pattern. Set it to 0 for
    # the ablation condition "ReAct *prompt* with the tool loop disabled": the
    # agent finalizes on turn 1 (0 >= 0) and no tool is ever executed, isolating
    # the prompt's chain-of-thought / correctness-priming effect from tool use.
    def agent_node(state: ReActState) -> dict:
        force_final = state["tool_calls_used"] >= max_tool_calls
        prompt = system_prompt_header.format(context=state["context"]) + state["transcript"]
        result = provider.generate(prompt, state["config"])

        update = {
            "transcript": state["transcript"] + result.text + "\n",
            "last_agent_text": result.text,
            "cumulative_prompt_tokens": state["cumulative_prompt_tokens"] + result.prompt_tokens,
            "cumulative_generation_tokens": (
                state["cumulative_generation_tokens"] + result.generation_tokens
            ),
            "cumulative_wall_clock_seconds": (
                state["cumulative_wall_clock_seconds"] + result.wall_clock_seconds
            ),
        }

        action = _parse_action(result.text)
        if force_final or not (action and action.startswith("run_test")):
            update["final_result"] = result
        return update

    def tool_node(state: ReActState) -> dict:
        last_turn = state["last_agent_text"]
        code_block = extract_code_block(last_turn)
        if code_block is None:
            observation = OBSERVATION_TEMPLATE.format(
                outcome="error", detail="no fenced python code block found in Action Input"
            )
        else:
            sandbox_result = run_generated_test(
                last_turn, state["reference_module"], state["func_name"]
            )
            detail = sandbox_result.reason
            if not sandbox_result.passed and sandbox_result.stdout_tail:
                detail += f": {sandbox_result.stdout_tail[-800:]}"
            observation = OBSERVATION_TEMPLATE.format(
                outcome="passed" if sandbox_result.passed else "failed", detail=detail
            )

        new_tool_calls = state["tool_calls_used"] + 1
        if new_tool_calls >= max_tool_calls:
            observation = FORCE_FINAL_NOTE.format(max_calls=max_tool_calls)

        return {
            "transcript": state["transcript"] + observation,
            "tool_calls_used": new_tool_calls,
        }

    def route(state: ReActState) -> str:
        return "end" if state.get("final_result") is not None else "tool"

    graph = StateGraph(ReActState)
    graph.add_node("agent", agent_node)
    graph.add_node("tool", tool_node)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route, {"tool": "tool", "end": END})
    graph.add_edge("tool", "agent")
    return graph.compile()
