"""P02 (prompt chaining / "plan-then-generate") as a two-node LangGraph.

Conceptually inspired by the paper's two-step pipeline -- step 1 generates
the conditions/reasoning a test must satisfy, step 2 generates the test
code conditioned on that reasoning, both steps using the same checkpoint,
no execution feedback. Reimplemented from scratch for this project's task
framing (one full pytest module per focal function + context tier, not the
paper's per-target-line coverage conditions) -- not copied from the sibling
repo's harness.

Per-node token budgets (added 2026-12-15 after LFM3-1.7B bloated its plan
step to 3-6k tokens, starving the generation step and truncating every
output): the plan step is hard-capped small (PLAN_BUDGET_TOKENS) so it
physically cannot crowd out generation, while the generate step keeps the
full configured budget. Both steps are *also* told their budget in the
prompt -- a model can't manage output length it doesn't know it has, and
even small models increasingly follow such instructions, so the hard cap is
the safety net and the prompt note is the self-pacing signal.
"""

from __future__ import annotations

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.providers.base import InferenceProvider

PLAN_BUDGET_TOKENS = 1024

# ~0.75 words/token is a rough English heuristic -- precise enough for a
# self-pacing hint, and a concrete word count is more actionable to a model
# than a raw token number it can't directly perceive.
def _budget_note(tokens: int) -> str:
    return (
        f"You have a strict output budget of about {tokens} tokens "
        f"(~{int(tokens * 0.75)} words). Stay within it and make sure your "
        f"response is complete, not cut off."
    )


PLAN_PREFIX = (
    "Analyze the following Python function and its context. List, as concise "
    "bullet points, the distinct behaviors, edge cases, and boundary "
    "conditions a thorough pytest test suite should cover. Do not write any "
    "code yet -- text only. " + _budget_note(PLAN_BUDGET_TOKENS) + "\n\n"
)
TEST_PROMPT_TEMPLATE = (
    "Write a pytest test module for the following Python function. Use the "
    "test plan below to guide what you cover. Only output the final code in "
    "a single fenced python block. {budget_note}\n\n{context}\n\n"
    "Test plan:\n{plan}\n"
)


class PromptChainingState(TypedDict):
    context: str
    config: ModelConfig
    plan_result: GenerationResult | None
    test_result: GenerationResult | None


def build_prompt_chaining_graph(provider: InferenceProvider):
    def plan_node(state: PromptChainingState) -> dict:
        prompt = PLAN_PREFIX + state["context"]
        plan_config = state["config"].model_copy(
            update={"max_generation_tokens": PLAN_BUDGET_TOKENS}
        )
        result = provider.generate(prompt, plan_config)
        return {"plan_result": result}

    def generate_node(state: PromptChainingState) -> dict:
        prompt = TEST_PROMPT_TEMPLATE.format(
            context=state["context"],
            plan=state["plan_result"].text,
            budget_note=_budget_note(state["config"].max_generation_tokens),
        )
        result = provider.generate(prompt, state["config"])
        return {"test_result": result}

    graph = StateGraph(PromptChainingState)
    graph.add_node("plan", plan_node)
    graph.add_node("generate", generate_node)
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "generate")
    graph.add_edge("generate", END)
    return graph.compile()
