"""P09 (Best-of-N with a DETERMINISTIC selector) as a LangGraph.

Generate N independent candidate test modules from the exact same P00 prompt,
then pick ONE using the sandbox -- not the model's own judgment. This is the
deterministic-signal shape the project prefers for a weak SLM: the only added
machinery over P00 is "sample N and let the sandbox choose," and the choice is
reproducible, not a self-evaluation (the SLM's weakest faculty).

Diversity without losing reproducibility: candidate i is generated at
seed = base_seed + i, so the N draws differ yet the whole run reproduces
exactly. (Temperature is already > 0 for both standing models, so the draws
would differ anyway; seeding per candidate makes it deterministic.)

Selector (strictly deterministic, no model call):
  1. prefer candidates whose test PASSES in the sandbox;
  2. among those, highest focal-line coverage ratio;
  3. tie-break by lowest candidate index (earliest seed) so the pick is stable.
If none pass, fall back to the highest-coverage candidate (same tie-break) so
the recorded output is still the "best available", never an arbitrary one.

Selection = passes + coverage only (NOT mutation/assertion): those are
downstream *quality* axes we must not optimize into here, or Best-of-N would
start gaming the very oracle-quality metric it's later judged on. Keeping the
selector to pass+coverage leaves the quality metrics as an honest readout.
"""

from __future__ import annotations

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.evaluation.sandbox import run_generated_test
from agentic_patterns_lab.providers.base import InferenceProvider

BEST_OF_N = 3


class Candidate(TypedDict):
    index: int
    result: GenerationResult
    passed: bool
    coverage_ratio: float  # focal lines covered / total; 0.0 when unmeasurable


class BestOfNState(TypedDict):
    prompt: str
    config: ModelConfig
    func_name: str
    reference_module: str
    n: int
    candidates: list[Candidate]
    selected_index: int
    final_result: GenerationResult | None
    num_passed: int
    cumulative_prompt_tokens: int
    cumulative_generation_tokens: int
    cumulative_wall_clock_seconds: float


def build_best_of_n_graph(provider: InferenceProvider, n: int = BEST_OF_N):
    # n is a harness knob, not part of the pattern. n=1 degenerates to P00 at
    # the base seed (one draw, trivially "selected") -- a built-in control.
    def generate_candidates_node(state: BestOfNState) -> dict:
        base_seed = state["config"].seed
        candidates: list[Candidate] = []
        tot_prompt = tot_gen = 0
        tot_wall = 0.0
        for i in range(state["n"]):
            # Distinct but reproducible draw per candidate. seed can be None if a
            # run ever disables seeding; only offset when it's actually set.
            cfg = state["config"]
            if base_seed is not None:
                cfg = cfg.model_copy(update={"seed": base_seed + i})
            result = provider.generate(state["prompt"], cfg)
            sandbox = run_generated_test(
                result.text, state["reference_module"], state["func_name"]
            )
            if sandbox.focal_lines_total:
                coverage_ratio = sandbox.focal_lines_covered / sandbox.focal_lines_total
            else:
                coverage_ratio = 0.0
            candidates.append({
                "index": i, "result": result,
                "passed": sandbox.passed, "coverage_ratio": coverage_ratio,
            })
            tot_prompt += result.prompt_tokens
            tot_gen += result.generation_tokens
            tot_wall += result.wall_clock_seconds
        return {
            "candidates": candidates,
            "num_passed": sum(c["passed"] for c in candidates),
            "cumulative_prompt_tokens": tot_prompt,
            "cumulative_generation_tokens": tot_gen,
            "cumulative_wall_clock_seconds": tot_wall,
        }

    def select_node(state: BestOfNState) -> dict:
        # Sort key: passed first (True before False), then higher coverage, then
        # lower index. max() with a key that encodes exactly that precedence.
        best = max(
            state["candidates"],
            key=lambda c: (c["passed"], c["coverage_ratio"], -c["index"]),
        )
        return {"selected_index": best["index"], "final_result": best["result"]}

    graph = StateGraph(BestOfNState)
    graph.add_node("generate_candidates", generate_candidates_node)
    graph.add_node("select", select_node)
    graph.add_edge(START, "generate_candidates")
    graph.add_edge("generate_candidates", "select")
    graph.add_edge("select", END)
    return graph.compile()
