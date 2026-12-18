"""P05 (Builder-Verifier) as a LangGraph.

A builder writes the test; a separate VERIFIER with FRESH CONTEXT -- it never
sees the builder's prompt framing or reasoning, only the function spec and the
candidate test -- judges it and either approves or returns concrete problems;
the builder then revises. Bounded by MAX_VERIFY_ROUNDS, with early termination
the moment the verifier approves.

Contrast with P04 Reflection: same generate/critique loop shape, but the critic
is an INDEPENDENT reviewer (no inherited chain-of-thought) rather than the model
grading its own reasoning. The hypothesis this isolates: does stripping the
builder's own context out of the critique reduce the self-confirmation bias that
makes SLM self-reflection weak? Still a model judgment (not a deterministic
signal like P06), so expected to be a confirming baseline, but a cleaner one
than P04.

Round 0 uses the exact P00 prompt, so MAX_VERIFY_ROUNDS=0 reproduces P00 at the
same seed with no extra call (built-in control).
"""

from __future__ import annotations

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.evaluation.sandbox import extract_code_block
from agentic_patterns_lab.providers.base import InferenceProvider

MAX_VERIFY_ROUNDS = 2
APPROVAL_TOKEN = "APPROVED"

VERIFY_PROMPT = (
    "You are an independent code reviewer. You have NOT seen how the following "
    "test was written or any reasoning behind it. Below is a Python function and "
    "a candidate pytest test module for it.\n\n"
    "Function under test:\n{context}\n\n"
    "Candidate test module:\n```python\n{test_code}\n```\n\n"
    "Judge whether the test is correct and thorough. If it has real problems "
    "(won't run, wrong expected values, trivial/weak assertions, untested "
    "branches), list them concretely and briefly. If the test is genuinely good, "
    f"reply with exactly the single word {APPROVAL_TOKEN} and nothing else.\n"
)
REBUILD_PROMPT = (
    "{base_prompt}"
    "Here is your candidate test module:\n\n```python\n{previous_code}\n```\n\n"
    "An independent reviewer raised these issues:\n{feedback}\n\n"
    "Revise the test module to address them without weakening it. Output only the "
    "full corrected test module in a single fenced python block.\n\n"
)


class BuilderVerifierState(TypedDict):
    base_prompt: str
    context: str  # the function spec alone, for the fresh-context verifier
    config: ModelConfig
    func_name: str
    reference_module: str  # unused in loop (no execution); kept for record parity
    verify_rounds: int
    approved: bool
    last_code_text: str
    pending_feedback: str
    final_result: GenerationResult | None
    transcript: str
    cumulative_prompt_tokens: int
    cumulative_generation_tokens: int
    cumulative_wall_clock_seconds: float


def build_builder_verifier_graph(
    provider: InferenceProvider, max_verify_rounds: int = MAX_VERIFY_ROUNDS
):
    def _accumulate(state: BuilderVerifierState, result: GenerationResult) -> dict:
        return {
            "cumulative_prompt_tokens": state["cumulative_prompt_tokens"] + result.prompt_tokens,
            "cumulative_generation_tokens": (
                state["cumulative_generation_tokens"] + result.generation_tokens
            ),
            "cumulative_wall_clock_seconds": (
                state["cumulative_wall_clock_seconds"] + result.wall_clock_seconds
            ),
        }

    def build_node(state: BuilderVerifierState) -> dict:
        if not state["pending_feedback"]:
            prompt = state["base_prompt"]  # round 0: initial build
        else:
            previous_code = extract_code_block(state["last_code_text"]) or state["last_code_text"]
            prompt = REBUILD_PROMPT.format(
                base_prompt=state["base_prompt"], previous_code=previous_code,
                feedback=state["pending_feedback"],
            )
        result = provider.generate(prompt, state["config"])
        upd = _accumulate(state, result)
        upd.update({
            "last_code_text": result.text, "final_result": result,
            "transcript": state["transcript"] + "\n[build]\n" + result.text,
        })
        return upd

    def verify_node(state: BuilderVerifierState) -> dict:
        previous_code = extract_code_block(state["last_code_text"]) or state["last_code_text"]
        prompt = VERIFY_PROMPT.format(context=state["context"], test_code=previous_code)
        result = provider.generate(prompt, state["config"])
        # Approved only if the token is present and the reviewer isn't also
        # listing problems (a long reply that merely mentions the word).
        stripped = result.text.strip()
        approved = APPROVAL_TOKEN in stripped and len(stripped) <= len(APPROVAL_TOKEN) + 15
        upd = _accumulate(state, result)
        upd.update({
            "verify_rounds": state["verify_rounds"] + 1,
            "approved": approved,
            "pending_feedback": result.text,
            "transcript": state["transcript"] + "\n[verify]\n" + result.text,
        })
        return upd

    # Two routers so an approval can terminate AT the verify node, without paying
    # for one more (wasted) rebuild first. After a build we only decide whether
    # any verify budget remains; after a verify we stop iff it approved (a
    # non-approving verify always goes back to build for another revision).
    def route_after_build(state: BuilderVerifierState) -> str:
        return "end" if state["verify_rounds"] >= max_verify_rounds else "verify"

    def route_after_verify(state: BuilderVerifierState) -> str:
        return "end" if state["approved"] else "build"

    graph = StateGraph(BuilderVerifierState)
    graph.add_node("build", build_node)
    graph.add_node("verify", verify_node)
    graph.add_edge(START, "build")
    graph.add_conditional_edges("build", route_after_build, {"verify": "verify", "end": END})
    graph.add_conditional_edges("verify", route_after_verify, {"build": "build", "end": END})
    return graph.compile()
