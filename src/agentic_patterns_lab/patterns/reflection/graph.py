"""P04 (Reflection / Self-Refine, Madaan et al. 2023) as a LangGraph.

generate -> the model CRITIQUES ITS OWN test -> the model REVISES using that
self-critique -> repeat, bounded by MAX_REFLECT_ROUNDS. Feedback comes entirely
from the model's own judgment -- NO sandbox, NO external signal. That is the
whole point: this isolates pure self-evaluation, which is the SLM's weakest
faculty (the paper's weak-assertion / NONE-oracle result measures exactly this).

Deliberately run as a HYPOTHESIS-CONFIRMING baseline, not a hopeful bet: the
project's organizing principle predicts self-judgment patterns do little or
hurt at this capacity, and the contrast against P06 (same loop shape but a
DETERMINISTIC sandbox signal instead of self-critique) is the measurement.

Round 0 uses the exact P00 prompt, so MAX_REFLECT_ROUNDS=0 reproduces P00 at
the same seed (built-in control).
"""

from __future__ import annotations

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.evaluation.sandbox import extract_code_block
from agentic_patterns_lab.providers.base import InferenceProvider

MAX_REFLECT_ROUNDS = 2

REFLECT_PROMPT = (
    "{base_prompt}"
    "Here is a pytest test module you wrote for that function:\n\n"
    "```python\n{previous_code}\n```\n\n"
    "Critically review YOUR OWN test. List concrete problems only: missing edge "
    "cases, weak or trivial assertions that would still pass if the function were "
    "buggy, incorrect expected values, untested branches. Be specific and brief. "
    "If it is already strong, say so.\n"
)
REFINE_PROMPT = (
    "{base_prompt}"
    "Here is a pytest test module you wrote for that function:\n\n"
    "```python\n{previous_code}\n```\n\n"
    "A review of it found these problems:\n{critique}\n\n"
    "Rewrite the test module to fix them -- strengthen the assertions and cover "
    "the missing cases; do not weaken the test. Output only the corrected full "
    "test module in a single fenced python block.\n\n"
)


class ReflectionState(TypedDict):
    base_prompt: str
    config: ModelConfig
    func_name: str
    reference_module: str  # unused in the loop (no execution); kept for record parity
    reflections_used: int
    last_code_text: str
    pending_critique: str
    final_result: GenerationResult | None
    transcript: str
    cumulative_prompt_tokens: int
    cumulative_generation_tokens: int
    cumulative_wall_clock_seconds: float


def build_reflection_graph(provider: InferenceProvider, max_reflect_rounds: int = MAX_REFLECT_ROUNDS):
    def _accumulate(state: ReflectionState, result: GenerationResult) -> dict:
        return {
            "cumulative_prompt_tokens": state["cumulative_prompt_tokens"] + result.prompt_tokens,
            "cumulative_generation_tokens": (
                state["cumulative_generation_tokens"] + result.generation_tokens
            ),
            "cumulative_wall_clock_seconds": (
                state["cumulative_wall_clock_seconds"] + result.wall_clock_seconds
            ),
        }

    def generate_node(state: ReflectionState) -> dict:
        if not state["pending_critique"]:
            prompt = state["base_prompt"]  # round 0: initial draft
        else:
            previous_code = extract_code_block(state["last_code_text"]) or state["last_code_text"]
            prompt = REFINE_PROMPT.format(
                base_prompt=state["base_prompt"], previous_code=previous_code,
                critique=state["pending_critique"],
            )
        result = provider.generate(prompt, state["config"])
        upd = _accumulate(state, result)
        upd.update({
            "last_code_text": result.text, "final_result": result,
            "transcript": state["transcript"] + "\n[generate]\n" + result.text,
        })
        return upd

    def reflect_node(state: ReflectionState) -> dict:
        previous_code = extract_code_block(state["last_code_text"]) or state["last_code_text"]
        prompt = REFLECT_PROMPT.format(base_prompt=state["base_prompt"], previous_code=previous_code)
        result = provider.generate(prompt, state["config"])
        upd = _accumulate(state, result)
        upd.update({
            "reflections_used": state["reflections_used"] + 1,
            "pending_critique": result.text,
            "transcript": state["transcript"] + "\n[reflect]\n" + result.text,
        })
        return upd

    def route(state: ReflectionState) -> str:
        return "reflect" if state["reflections_used"] < max_reflect_rounds else "end"

    graph = StateGraph(ReflectionState)
    graph.add_node("generate", generate_node)
    graph.add_node("reflect", reflect_node)
    graph.add_edge(START, "generate")
    graph.add_conditional_edges("generate", route, {"reflect": "reflect", "end": END})
    graph.add_edge("reflect", "generate")
    return graph.compile()
