"""P00 (single-step / "direct shot") as a one-node LangGraph.

Deliberately minimal: one node that calls the provider once and returns its
result. This is the same computation `run.py` was already doing directly --
wrapping it as a graph doesn't change what gets generated, it makes this the
reusable, traceable (once LangSmith is configured) baseline that later
patterns (two-step, reflection, etc.) are compared against one change at a
time.
"""

from __future__ import annotations

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.providers.base import InferenceProvider


class SingleShotState(TypedDict):
    prompt: str
    config: ModelConfig
    result: GenerationResult | None


def build_single_shot_graph(provider: InferenceProvider):
    def generate_node(state: SingleShotState) -> dict:
        result = provider.generate(state["prompt"], state["config"])
        return {"result": result}

    graph = StateGraph(SingleShotState)
    graph.add_node("generate", generate_node)
    graph.add_edge(START, "generate")
    graph.add_edge("generate", END)
    return graph.compile()
