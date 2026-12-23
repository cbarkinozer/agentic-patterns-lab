"""P22 (Agentic Workflow: a fixed workflow whose nodes are ReAct agents) as a LangGraph.

Modelled on obra/superpowers' subagent-driven-development
(https://github.com/obra/superpowers): the *control flow* is a deterministic
workflow (plan -> per task: implement -> task review -> fix loop -> final
whole-branch review), but each *work step* is not a single LLM call: it is a
full tool-using ReAct agent with a FRESH context, the way superpowers dispatches
a Claude Code / OpenCode subagent per task and per review. Here every sub-agent
is the P01 ReAct loop (same `run_test` tool, same bounded loop), reused as a
subgraph with a role-specific brief.

What sets it apart from the patterns we already have:
  - P01 ReAct: one agent, one context. Here: several agents, each fresh, each
    with a narrow brief, glued together by a fixed workflow.
  - P02 Prompt Chaining / P03 Plan-and-Execute: plan then execute, but the
    executor steps are single calls. Here each step is an agent with a tool.
  - P05 Builder-Verifier: fresh-context reviewer, but no tool and no task split.
    Here the reviewer is an agent that can run the tests itself.

Mapping superpowers -> unit-test generation (rulings, recorded in AGENT_README):
  - brainstorming (human Q&A) has no human here: dropped. writing-plans -> one
    planner call listing up to MAX_TASKS behaviours to test (bite-sized tasks).
  - implementer subagent -> P01 agent whose context is the tier card + the task
    brief + the tests already accepted (it extends the module; it does not
    rewrite it from scratch).
  - task reviewer subagent (spec + quality) -> ReAct agent with run_test that
    ends with "Verdict: APPROVED" or "Verdict: ISSUES" plus a list.
  - fix loop -> a fresh implementer gets the reviewer's issues, up to
    MAX_FIX_ROUNDS per task; at the cap the task is "parked" (superpowers'
    term) and the workflow moves on.
  - verification-before-completion -> a deterministic gate after every
    implementer: the candidate module replaces the accepted one only if it
    passes the in-loop sandbox, or if the accepted one does not pass either.
    (In-loop sandbox = same non-strict check P01/P06 feedback uses.)
  - final whole-branch review -> one reviewer agent on the whole module, then
    (if it raises issues) one fresh implementer fix pass, through the same gate.

Built-in control: max_tasks=0 skips the planner and runs one implementer with
the plain tier card, and with reviews off (review=False) that is exactly P01.
"""

from __future__ import annotations

import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.evaluation.sandbox import extract_code_block, run_generated_test
from agentic_patterns_lab.patterns.react.graph import build_react_graph
from agentic_patterns_lab.providers.base import InferenceProvider

MAX_TASKS = 2
MAX_FIX_ROUNDS = 1
SUBAGENT_TOOL_CALLS = 2

PLAN_PROMPT = (
    "You are planning a pytest test module for the Python function below. Do not "
    "write any code. Break the work into at most {max_tasks} small, independent "
    "testing tasks: each one names one behaviour to test (a normal case, an edge "
    "case, an error case, a branch). Output only a numbered list, one task per "
    "line, like:\n1. <behaviour to test>\n\n{context}\n"
)
FALLBACK_TASK = "Test the function's main documented behaviour."

TASK_BRIEF = (
    "\n\nYour task (one part of a larger plan): {task}\n"
    "Write tests for this task only."
)
ACCEPTED_TESTS = (
    "\nThese tests were already written and accepted. Keep them unchanged and add "
    "your new tests to the same module; your Action Input must be the full module "
    "(accepted tests + yours):\n```python\n{module}\n```\n"
)
FIX_BRIEF = (
    "\nA reviewer checked the candidate module below and raised these issues. Fix "
    "them without weakening the tests; your Action Input must be the full fixed "
    "module.\nIssues:\n{issues}\n\nCandidate module:\n```python\n{module}\n```\n"
)

REVIEWER_HEADER = (
    "You are an independent reviewer of a pytest test module. You did not write "
    "it and have not seen how it was written. You have access to one tool:\n\n"
    "run_test: executes a pytest module against the real function and reports "
    "whether it passed, plus the error output if it failed.\n\n"
    "Respond every turn in exactly this format:\n"
    "Thought: <your reasoning>\n"
    "Action: run_test or Final Answer\n"
    "Action Input:\n<for run_test: the module to execute in a fenced python block; "
    "for Final Answer: your verdict>\n\n"
    "Check that the tests run, that the expected values are right, that they call "
    "the real function, and that the assertions are meaningful (not trivial). Your "
    "Final Answer must start with the line 'Verdict: APPROVED' if the module is "
    "good, or 'Verdict: ISSUES' followed by a short list of concrete problems.\n\n"
    "{context}\n"
)
REVIEW_CONTEXT = (
    "Function under test:\n{card}\n\nScope of this review: {scope}\n\n"
    "Module under review:\n```python\n{module}\n```\n"
)

_PLAN_ITEM_RE = re.compile(r"^\s*(?:\d+[.)]|[-*])\s+(.+?)\s*$")
_VERDICT_RE = re.compile(r"verdict\s*:\s*\**\s*(approved|issues)", re.IGNORECASE)


def parse_plan(text: str, max_tasks: int) -> list[str]:
    tasks = [m.group(1) for line in text.splitlines() if (m := _PLAN_ITEM_RE.match(line))]
    return tasks[:max_tasks] or [FALLBACK_TASK]


def parse_verdict(text: str) -> bool:
    """True iff the reviewer approved. No verdict line counts as not approved."""
    match = _VERDICT_RE.search(text)
    return bool(match) and match.group(1).lower() == "approved"


class AgenticWorkflowState(TypedDict):
    context: str  # the tier card
    config: ModelConfig
    func_name: str
    reference_module: str
    tasks: list[str]
    task_index: int
    fix_round: int
    in_final: bool  # True once the final whole-module review has started
    accepted_module: str
    accepted_passes: bool
    candidate_module: str
    pending_issues: str
    approved: bool
    subagent_runs: int
    tool_calls_used: int
    ledger: list[dict]
    final_result: GenerationResult | None
    transcript: str
    cumulative_prompt_tokens: int
    cumulative_generation_tokens: int
    cumulative_wall_clock_seconds: float


def build_agentic_workflow_graph(
    provider: InferenceProvider,
    max_tasks: int = MAX_TASKS,
    max_fix_rounds: int = MAX_FIX_ROUNDS,
    subagent_tool_calls: int = SUBAGENT_TOOL_CALLS,
    review: bool = True,
    final_review: bool = True,
):
    implementer = build_react_graph(provider, max_tool_calls=subagent_tool_calls)
    reviewer = build_react_graph(
        provider, max_tool_calls=subagent_tool_calls, system_prompt_header=REVIEWER_HEADER
    )

    def _sum(state: AgenticWorkflowState, prompt_toks: int, gen_toks: int, secs: float) -> dict:
        return {
            "cumulative_prompt_tokens": state["cumulative_prompt_tokens"] + prompt_toks,
            "cumulative_generation_tokens": state["cumulative_generation_tokens"] + gen_toks,
            "cumulative_wall_clock_seconds": state["cumulative_wall_clock_seconds"] + secs,
        }

    def _run_subagent(state: AgenticWorkflowState, graph, context: str, tag: str) -> tuple[dict, str]:
        """Invoke one fresh-context ReAct sub-agent; returns (state update, final text)."""
        sub = graph.invoke({
            "context": context, "config": state["config"],
            "func_name": state["func_name"], "reference_module": state["reference_module"],
            "transcript": "", "last_agent_text": "", "tool_calls_used": 0,
            "final_result": None, "cumulative_prompt_tokens": 0,
            "cumulative_generation_tokens": 0, "cumulative_wall_clock_seconds": 0.0,
        })
        update = _sum(state, sub["cumulative_prompt_tokens"],
                      sub["cumulative_generation_tokens"], sub["cumulative_wall_clock_seconds"])
        update.update({
            "subagent_runs": state["subagent_runs"] + 1,
            "tool_calls_used": state["tool_calls_used"] + sub["tool_calls_used"],
            "transcript": state["transcript"] + f"\n[{tag}]\n" + sub["transcript"],
            "final_result": sub["final_result"],
        })
        return update, sub["final_result"].text

    def plan_node(state: AgenticWorkflowState) -> dict:
        if max_tasks == 0:
            # Control: no planner, one task with the bare tier card (== P01).
            return {"tasks": [""], "task_index": 0}
        result = provider.generate(
            PLAN_PROMPT.format(max_tasks=max_tasks, context=state["context"]), state["config"]
        )
        update = _sum(state, result.prompt_tokens, result.generation_tokens,
                      result.wall_clock_seconds)
        tasks = parse_plan(result.text, max_tasks)
        update.update({
            "tasks": tasks, "task_index": 0,
            "transcript": state["transcript"] + "\n[plan]\n" + result.text,
            "ledger": state["ledger"] + [{"step": "plan", "tasks": tasks}],
        })
        return update

    def implement_node(state: AgenticWorkflowState) -> dict:
        task = "" if state["in_final"] else state["tasks"][state["task_index"]]
        context = state["context"]
        if task:
            context += TASK_BRIEF.format(task=task)
        if state["pending_issues"]:
            # Fix round: a FRESH implementer gets the issues and the candidate.
            context += FIX_BRIEF.format(
                issues=state["pending_issues"],
                module=state["candidate_module"] or state["accepted_module"],
            )
        elif state["accepted_module"]:
            context += ACCEPTED_TESTS.format(module=state["accepted_module"])
        tag = "final_fix" if state["in_final"] else f"implement t{state['task_index']}"
        update, text = _run_subagent(state, implementer, context, tag)

        # Deterministic verification gate (in-loop sandbox, non-strict).
        candidate = extract_code_block(text)
        passes = bool(candidate) and run_generated_test(
            text, state["reference_module"], state["func_name"]
        ).passed
        accept = bool(candidate) and (passes or not state["accepted_passes"])
        update.update({
            "candidate_module": candidate or "",
            "pending_issues": "",
            "ledger": state["ledger"] + [{
                "step": tag, "fix_round": state["fix_round"], "candidate_passes": passes,
                "accepted": accept,
            }],
        })
        if accept:
            update.update({"accepted_module": candidate, "accepted_passes": passes})
        return update

    def review_node(state: AgenticWorkflowState) -> dict:
        if state["in_final"]:
            scope = "the whole module (final review of all tasks together)."
            module = state["accepted_module"]
        else:
            scope = f"the tests for this task: {state['tasks'][state['task_index']] or 'the whole function'}"
            module = state["candidate_module"] or state["accepted_module"]
        context = REVIEW_CONTEXT.format(card=state["context"], scope=scope, module=module)
        tag = "final_review" if state["in_final"] else f"review t{state['task_index']}"
        update, text = _run_subagent(state, reviewer, context, tag)
        approved = parse_verdict(text)
        update.update({
            "approved": approved,
            "pending_issues": "" if approved else text,
            "ledger": state["ledger"] + [{"step": tag, "approved": approved}],
        })
        return update

    def advance_node(state: AgenticWorkflowState) -> dict:
        """Close the current task (approved or parked) and move to the next."""
        return {"task_index": state["task_index"] + 1, "fix_round": 0,
                "pending_issues": "", "candidate_module": ""}

    def fix_node(state: AgenticWorkflowState) -> dict:
        return {"fix_round": state["fix_round"] + 1}

    def start_final_node(state: AgenticWorkflowState) -> dict:
        return {"in_final": True, "pending_issues": "", "candidate_module": ""}

    def finish_node(state: AgenticWorkflowState) -> dict:
        # The scorer reads `text`: emit the accepted module as one fenced block,
        # keeping the last sub-agent's metadata (finish_reason, tps).
        last = state["final_result"]
        text = f"```python\n{state['accepted_module']}\n```\n" if state["accepted_module"] else (
            last.text if last else "")
        if last is None:
            return {}
        return {"final_result": last.model_copy(update={"text": text})}

    def after_implement(state: AgenticWorkflowState) -> str:
        if state["in_final"]:
            return "finish"  # final fix pass is single-shot, through the gate
        if review and state["candidate_module"]:
            return "review"
        return "advance"

    def after_review(state: AgenticWorkflowState) -> str:
        if state["in_final"]:
            return "finish" if state["approved"] else "implement"
        if state["approved"] or state["fix_round"] >= max_fix_rounds:
            return "advance"  # approved, or parked at the cap
        return "fix"

    def after_advance(state: AgenticWorkflowState) -> str:
        if state["task_index"] < len(state["tasks"]):
            return "implement"
        return "start_final" if (final_review and review and state["accepted_module"]) else "finish"

    graph = StateGraph(AgenticWorkflowState)
    for name, fn in [("plan", plan_node), ("implement", implement_node),
                     ("review", review_node), ("advance", advance_node), ("fix", fix_node),
                     ("start_final", start_final_node), ("finish", finish_node)]:
        graph.add_node(name, fn)
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "implement")
    graph.add_conditional_edges("implement", after_implement,
                                {"review": "review", "advance": "advance", "finish": "finish"})
    graph.add_conditional_edges("review", after_review,
                                {"advance": "advance", "fix": "fix", "implement": "implement",
                                 "finish": "finish"})
    graph.add_edge("fix", "implement")
    graph.add_conditional_edges("advance", after_advance,
                                {"implement": "implement", "start_final": "start_final",
                                 "finish": "finish"})
    graph.add_edge("start_final", "review")
    graph.add_edge("finish", END)
    return graph.compile()


def initial_state(context: str, config: ModelConfig, func_name: str,
                  reference_module: str) -> AgenticWorkflowState:
    return {
        "context": context, "config": config, "func_name": func_name,
        "reference_module": reference_module, "tasks": [], "task_index": 0,
        "fix_round": 0, "in_final": False, "accepted_module": "", "accepted_passes": False,
        "candidate_module": "", "pending_issues": "", "approved": False,
        "subagent_runs": 0, "tool_calls_used": 0, "ledger": [], "final_result": None,
        "transcript": "", "cumulative_prompt_tokens": 0, "cumulative_generation_tokens": 0,
        "cumulative_wall_clock_seconds": 0.0,
    }
