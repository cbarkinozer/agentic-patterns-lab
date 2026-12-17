"""P06 (Execution-Feedback Repair) as a LangGraph with a bounded, DETERMINISTIC
repair loop.

Motivated directly by the P01 ReAct finding (2026-12-17): when execution
feedback is offered as a *model-chosen* tool, gemma never calls it (70/90 zero
tool calls, loop = dead weight) and lfm3's self-directed loop degrades as it
iterates. P06 removes the choice: the sandbox is run UNCONDITIONALLY after every
generation and the pass/fail + error output is fed back automatically. The model
never decides whether to check its work -- the harness always does, and only the
*repair* (rewrite given the failure) is left to the model.

Contrast, one axis at a time:
  - vs P00 single-shot: round 0 uses the EXACT P00 prompt, so with
    MAX_REPAIR_ROUNDS=0 this pattern reproduces P00 (same prompt, same seed --
    one wasted sandbox run, identical generation). The only added variable is
    "feed execution results back and let the model repair." That makes the P06
    vs P00 delta a clean measurement of the repair loop itself.
  - vs P01 ReAct: same tool (test execution), but invoked deterministically
    every round instead of via a model-emitted `Action: run_test`, and
    terminated the moment a test passes (efficient termination) rather than when
    the model declares `Final Answer`.

Bounded by MAX_REPAIR_ROUNDS (harness feature, not the pattern itself): the
number of repair attempts after the initial generation. Total generations is at
most 1 + MAX_REPAIR_ROUNDS. The loop also stops early the first time a test
passes -- so a task solved on round 0 costs exactly one generation.
"""

from __future__ import annotations

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.evaluation.sandbox import extract_code_block, run_generated_test
from agentic_patterns_lab.providers.base import InferenceProvider

MAX_REPAIR_ROUNDS = 3

# Round 0 is deliberately identical to P00's prompt (see single_shot/run.py:
# PROMPT_PREFIX). The runner passes that same base_prompt in, so this file does
# not restate it -- keeping the baseline-equivalence guarantee in one place.
REPAIR_PROMPT = (
    "{base_prompt}"
    "Here is a candidate pytest test module you wrote for that function:\n\n"
    "```python\n{previous_code}\n```\n\n"
    "It was executed against the real function and did NOT pass. Result:\n"
    "{feedback}\n\n"
    "Rewrite the test module so it runs and passes against the real function. "
    "Fix the actual cause of the failure -- do not delete assertions or weaken "
    "the test just to make it pass. Output only the corrected full test module "
    "in a single fenced python block.\n\n"
)


class RepairState(TypedDict):
    base_prompt: str  # the exact P00-style round-0 prompt (prefix + tier context)
    config: ModelConfig
    func_name: str
    reference_module: str
    rounds_used: int  # number of (generate -> execute) cycles completed
    last_code_text: str  # full generation text of the most recent attempt
    pending_feedback: str  # sandbox outcome of the most recent attempt, for repair
    passed: bool  # did the most recent attempt pass?
    final_result: GenerationResult | None  # most recent generation (what gets scored)
    cumulative_prompt_tokens: int
    cumulative_generation_tokens: int
    cumulative_wall_clock_seconds: float
    repair_transcript: str  # per-round sandbox outcomes, for later analysis


def build_execution_feedback_graph(
    provider: InferenceProvider, max_repair_rounds: int = MAX_REPAIR_ROUNDS
):
    # max_repair_rounds is a harness knob, not part of the pattern. Set it to 0
    # for the sanity-check / ablation condition "no repair": the initial
    # generation is executed once (so the sandbox cost is paid) but no feedback
    # is ever fed back, so the scored output must match P00 at the same seed.
    def generate_node(state: RepairState) -> dict:
        if state["rounds_used"] == 0:
            prompt = state["base_prompt"]
        else:
            previous_code = extract_code_block(state["last_code_text"]) or state["last_code_text"]
            prompt = REPAIR_PROMPT.format(
                base_prompt=state["base_prompt"],
                previous_code=previous_code,
                feedback=state["pending_feedback"],
            )
        result = provider.generate(prompt, state["config"])
        return {
            "last_code_text": result.text,
            "final_result": result,
            "cumulative_prompt_tokens": state["cumulative_prompt_tokens"] + result.prompt_tokens,
            "cumulative_generation_tokens": (
                state["cumulative_generation_tokens"] + result.generation_tokens
            ),
            "cumulative_wall_clock_seconds": (
                state["cumulative_wall_clock_seconds"] + result.wall_clock_seconds
            ),
        }

    def execute_node(state: RepairState) -> dict:
        # Unconditional: always run the sandbox on the latest attempt. No model
        # choice, no tool-call parsing -- this is the whole point of P06.
        sandbox_result = run_generated_test(
            state["last_code_text"], state["reference_module"], state["func_name"]
        )
        detail = sandbox_result.reason
        if not sandbox_result.passed and sandbox_result.stdout_tail:
            detail += f": {sandbox_result.stdout_tail[-800:]}"
        feedback = f"{'passed' if sandbox_result.passed else 'failed'}. {detail}"

        rounds = state["rounds_used"] + 1
        return {
            "passed": sandbox_result.passed,
            "pending_feedback": feedback,
            "rounds_used": rounds,
            "repair_transcript": state["repair_transcript"] + f"[round {rounds}] {feedback}\n",
        }

    def route(state: RepairState) -> str:
        # Stop as soon as a test passes (efficient termination), or once the
        # repair budget is spent. rounds_used counts completed cycles, so
        # rounds_used > max_repair_rounds means the initial attempt plus
        # max_repair_rounds repairs have all run.
        if state["passed"] or state["rounds_used"] > max_repair_rounds:
            return "end"
        return "repair"

    graph = StateGraph(RepairState)
    graph.add_node("generate", generate_node)
    graph.add_node("execute", execute_node)
    graph.add_edge(START, "generate")
    graph.add_edge("generate", "execute")
    graph.add_conditional_edges("execute", route, {"repair": "generate", "end": END})
    return graph.compile()
