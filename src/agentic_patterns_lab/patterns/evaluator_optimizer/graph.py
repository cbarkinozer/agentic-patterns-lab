"""P08 (Evaluator-Optimizer, OBJECTIVE evaluator) as a LangGraph.

generate -> an evaluator scores the test with a DETERMINISTIC objective (sandbox
pass/fail, focal coverage, and bounded mutation) -> that objective weakness
report is fed back -> the model optimizes (strengthens assertions / covers
branches) -> repeat, bounded by MAX_EVAL_ROUNDS.

The evaluator is NOT the model judging itself (that is P04/P05) -- it is our
sandbox + mutation engine, so the optimization target is an objective signal.
This pattern specifically attacks the paper's weak-assertion / fault-detection
gap: a test can pass yet kill few mutants, and only an objective fault signal
(not the model's opinion) reliably exposes that.

Sequencing falls out naturally: a failing test can't be mutated, so its feedback
is the execution error ("make it pass first"); once passing, the feedback
becomes surviving-mutation + coverage gaps ("make it test harder").

Round 0 uses the exact P00 prompt, so MAX_EVAL_ROUNDS=0 reproduces P00 at the
same seed with no extra work (built-in control).
"""

from __future__ import annotations

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.evaluation.mutation import run_mutation_analysis
from agentic_patterns_lab.evaluation.sandbox import extract_code_block, run_generated_test
from agentic_patterns_lab.providers.base import InferenceProvider

MAX_EVAL_ROUNDS = 2
# Fewer mutants than full scoring: this runs every round inside the loop, so keep
# the per-round cost bounded. Tune before scaling past smoke size.
EVAL_MAX_MUTANTS = 6

OPTIMIZE_PROMPT = (
    "{base_prompt}"
    "Here is a pytest test module you wrote for that function:\n\n"
    "```python\n{previous_code}\n```\n\n"
    "{objective_feedback}\n\n"
    "Output only the improved full test module in a single fenced python block.\n\n"
)


class EvaluatorOptimizerState(TypedDict):
    base_prompt: str
    config: ModelConfig
    func_name: str
    reference_module: str
    eval_rounds: int
    last_code_text: str
    pending_feedback: str
    final_result: GenerationResult | None
    transcript: str
    cumulative_prompt_tokens: int
    cumulative_generation_tokens: int
    cumulative_wall_clock_seconds: float


def build_evaluator_optimizer_graph(
    provider: InferenceProvider, max_eval_rounds: int = MAX_EVAL_ROUNDS
):
    def optimize_node(state: EvaluatorOptimizerState) -> dict:
        if not state["pending_feedback"]:
            prompt = state["base_prompt"]  # round 0: initial draft
        else:
            previous_code = extract_code_block(state["last_code_text"]) or state["last_code_text"]
            prompt = OPTIMIZE_PROMPT.format(
                base_prompt=state["base_prompt"], previous_code=previous_code,
                objective_feedback=state["pending_feedback"],
            )
        result = provider.generate(prompt, state["config"])
        return {
            "last_code_text": result.text, "final_result": result,
            "transcript": state["transcript"] + "\n[optimize]\n" + result.text,
            "cumulative_prompt_tokens": state["cumulative_prompt_tokens"] + result.prompt_tokens,
            "cumulative_generation_tokens": (
                state["cumulative_generation_tokens"] + result.generation_tokens
            ),
            "cumulative_wall_clock_seconds": (
                state["cumulative_wall_clock_seconds"] + result.wall_clock_seconds
            ),
        }

    def evaluate_node(state: EvaluatorOptimizerState) -> dict:
        sandbox = run_generated_test(
            state["last_code_text"], state["reference_module"], state["func_name"]
        )
        if not sandbox.passed:
            detail = sandbox.reason
            if sandbox.stdout_tail:
                detail += f": {sandbox.stdout_tail[-600:]}"
            feedback = (
                f"The test did NOT pass ({detail}). First fix the cause so it runs and "
                "passes against the real function; do not weaken it."
            )
        else:
            mutation = run_mutation_analysis(
                sandbox, state["last_code_text"], state["reference_module"],
                state["func_name"], max_mutants=EVAL_MAX_MUTANTS,
            )
            cov = ""
            if sandbox.focal_lines_total:
                cov = (f" It covers {sandbox.focal_lines_covered}/{sandbox.focal_lines_total} "
                       "lines of the function.")
            if mutation.mutants_total:
                survived = mutation.mutants_total - mutation.mutants_killed
                feedback = (
                    f"The test passes.{cov} It caught {mutation.mutants_killed}/"
                    f"{mutation.mutants_total} deliberately injected bugs -- {survived} code "
                    "changes went UNDETECTED, so some assertions don't pin down the behavior. "
                    "Add or tighten assertions so that a wrong return value or a changed branch "
                    "would make the test FAIL, and cover any untested lines."
                )
            else:
                feedback = (
                    f"The test passes.{cov} Make the assertions stronger and more specific "
                    "(exact expected values, edge cases, error conditions) so a buggy "
                    "implementation would fail it."
                )
        return {
            "eval_rounds": state["eval_rounds"] + 1,
            "pending_feedback": feedback,
            "transcript": state["transcript"] + "\n[evaluate]\n" + feedback,
        }

    def route(state: EvaluatorOptimizerState) -> str:
        return "evaluate" if state["eval_rounds"] < max_eval_rounds else "end"

    graph = StateGraph(EvaluatorOptimizerState)
    graph.add_node("optimize", optimize_node)
    graph.add_node("evaluate", evaluate_node)
    graph.add_edge(START, "optimize")
    graph.add_conditional_edges("optimize", route, {"evaluate": "evaluate", "end": END})
    graph.add_edge("evaluate", "optimize")
    return graph.compile()
