"""Spec-first CODE generation arms (Q3: request -> code), 2026-12-28.

The question (user): does the pipeline template English -> IL -> compiled tests ->
code in a loop make SLM-written code more correct than a plain request? Every arm
gets the same information and the same module skeleton; only form and process differ:

  C0   plain paragraph              -> code
  C1   plain paragraph -> model writes its own tests -> code, fixed against those tests (TDD)
  C2   template spec                -> code
  C3   template spec -> model writes Spec IL -> compiler writes tests -> code, fixed against them
  C3k  C3, and the code must state its contract in the docstring (pre:/post:, PEP 316)

If C3's IL stays invalid after the validator-feedback round, there are no tests and
C3 falls back to C2's single shot (recorded as il_valid=False). Final grading uses
hidden tests no arm sees (scripts/score_codegen.py), never the loop's own tests.
"""

from __future__ import annotations

import ast
import textwrap
from dataclasses import dataclass, field

from agentic_patterns_lab.core.schemas import GenerationResult, ModelConfig
from agentic_patterns_lab.evaluation.sandbox import extract_code_block, run_generated_test
from agentic_patterns_lab.patterns.spec_first.arms import run_il_arm
from agentic_patterns_lab.patterns.spec_first.prompts import write_tests_prompt
from agentic_patterns_lab.providers.base import InferenceProvider

CODE_ARMS = ("C0", "C0k", "C1", "C2", "C2k", "C3", "C3k")
FEEDBACK_CHARS = 2000

CONTRACT_LINE = (
    "In the docstring, state its contract as `pre:` lines (conditions on the "
    "inputs and state before the call) and `post:` lines (conditions on `__return__` "
    "and the state after it), PEP 316 style, and write code that keeps that contract. "
)


# --------------------------------------------------------------------------- splicing

def owner_of(module_src: str, name: str) -> str:
    """Class that defines the unit, or "" for a module-level function."""
    for node in ast.parse(module_src).body:
        if isinstance(node, ast.ClassDef) and any(
            isinstance(i, (ast.FunctionDef, ast.AsyncFunctionDef)) and i.name == name for i in node.body
        ):
            return node.name
    return ""


def _span(node: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[int, int]:
    """0-based [start, end) line span of a def, decorators included."""
    start = min([node.lineno] + [d.lineno for d in node.decorator_list]) - 1
    return start, node.end_lineno or node.lineno


def _find_unit(
    tree: ast.Module, owner: str, name: str,
) -> tuple[ast.FunctionDef | ast.AsyncFunctionDef, ast.ClassDef | None] | None:
    for node in tree.body:
        if owner and isinstance(node, ast.ClassDef) and node.name == owner:
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == name:
                    return item, node
        if not owner and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node, None
    return None


def skeleton(module_src: str, owner: str, name: str) -> str:
    """The module with the unit's body replaced by `...` (signature and docstring kept)."""
    tree = ast.parse(module_src)
    found = _find_unit(tree, owner, name)
    if found is None:
        return module_src
    fn, _ = found
    has_doc = ast.get_docstring(fn, clean=False) is not None
    rest = fn.body[1:] if has_doc else fn.body
    if not rest:  # docstring-only body: nothing to hide
        return module_src
    lines = module_src.splitlines()
    indent = " " * rest[0].col_offset
    start, end = rest[0].lineno - 1, fn.end_lineno or fn.lineno
    return "\n".join([*lines[:start], f"{indent}...", *lines[end:]]) + "\n"


def visible_tests(compiled_module: str) -> str:
    """What the model is shown of compiled tests: the test functions, not the _il_ helpers."""
    for marker in ("\ndef test_", "\n@_il_hyp"):
        i = compiled_module.find(marker)
        if i != -1:
            return "# (helper functions _il_* are defined above and omitted here)\n" + compiled_module[i + 1:]
    return compiled_module


def splice(module_src: str, owner: str, name: str, generated: str) -> str | None:
    """Put the generated unit into the module in place of the reference one.

    `generated` is a fenced answer or bare code. Accepted shapes: the method alone,
    or inside `class <owner>` (other new methods of that class are added too).
    Other top-level statements (imports, helpers, constants) go before the class.
    Returns None when the answer has no parsable definition of the unit.
    """
    code = extract_code_block(generated) if "```" in generated else generated
    if not code:
        return None
    try:
        gen = ast.parse(textwrap.dedent(code))
    except SyntaxError:
        return None
    code = textwrap.dedent(code)
    gen_lines = code.splitlines()
    unit: ast.FunctionDef | ast.AsyncFunctionDef | None = None
    extra_methods: list[str] = []
    top_level: list[str] = []
    for node in gen.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            unit = node
        elif isinstance(node, ast.ClassDef) and node.name == (owner or "\0"):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if item.name == name:
                        unit = item
                    else:
                        s, e = _span(item)
                        extra_methods.append(textwrap.dedent("\n".join(gen_lines[s:e])))
        else:
            s = node.lineno - 1
            e = node.end_lineno or node.lineno
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                s = _span(node)[0] if not isinstance(node, ast.ClassDef) else s
            top_level.append("\n".join(gen_lines[s:e]))
    if unit is None:
        return None
    s, e = _span(unit)
    unit_src = textwrap.dedent("\n".join(gen_lines[s:e]))

    tree = ast.parse(module_src)
    found = _find_unit(tree, owner, name)
    if found is None:
        return None
    ref_fn, cls = found
    lines = module_src.splitlines()
    rs, re_ = _span(ref_fn)
    indent = " " * ref_fn.col_offset
    new_unit = [indent + ln if ln.strip() else ln for ln in unit_src.splitlines()]
    for m in extra_methods:
        new_unit += [""] + [indent + ln if ln.strip() else ln for ln in m.splitlines()]
    out = lines[:rs] + new_unit + lines[re_:]
    if top_level:
        anchor = rs
        if cls is not None:
            anchor = min([cls.lineno] + [d.lineno for d in cls.decorator_list]) - 1
        out = [*out[:anchor], "# --- added by the generated answer ---", *top_level, "", *out[anchor:]]
    result = "\n".join(out) + "\n"
    try:
        ast.parse(result)
    except SyntaxError:
        return None
    return result


# --------------------------------------------------------------------------- prompts

def code_prompt(request: str, module_skeleton: str, owner: str, tests: str | None,
                contracts: bool) -> str:
    where = f"It belongs to class `{owner}` in the existing module shown below; " if owner \
        else "It is a function in the existing module shown below; "
    unit = "method" if owner else "function"
    p = (
        f"Implement the {unit} described in the request. " + where
        + "module-level names the request mentions are already imported or defined there. "
        + (CONTRACT_LINE if contracts else "")
        + f"Output the complete {unit} (its def line with the exact signature, a docstring "
        "and the body) in a single fenced python block, and nothing else.\n\n"
        f"Request:\n{request.strip()}\n\n"
        f"Existing module (the {unit}'s body is missing):\n```python\n{module_skeleton.rstrip()}\n```\n"
    )
    if tests:
        p += f"\nThe {unit} must pass these tests:\n```python\n{tests.rstrip()}\n```\n"
    return p


def repair_prompt(base: str, previous: str, failure: str) -> str:
    return (
        base
        + f"\nYour previous answer:\n```python\n{previous.rstrip()}\n```\n"
        + f"Running the tests against it failed:\n```text\n{failure[-FEEDBACK_CHARS:].rstrip()}\n```\n"
        + "Output the corrected complete definition in a single fenced python block.\n"
    )


# --------------------------------------------------------------------------- arms

@dataclass
class CodeOutput:
    code: str  # final answer text (fenced), "" if none
    results: list[GenerationResult] = field(default_factory=lambda: list[GenerationResult]())
    tests: str | None = None  # the loop's tests (model-written or compiled), None = no loop
    tests_source: str = "none"  # none | model | compiled
    rounds: list[dict[str, object]] = field(default_factory=lambda: list[dict[str, object]]())
    il_valid: bool | None = None
    il_problems: list[str] = field(default_factory=lambda: list[str]())


def _code_loop(provider: InferenceProvider, config: ModelConfig, base: str, module_src: str,
               owner: str, name: str, tests: str | None, max_rounds: int, out: CodeOutput) -> None:
    result = provider.generate(base, config)
    out.results.append(result)
    out.code = result.text
    if tests is None:
        return
    for round_ in range(max_rounds + 1):
        spliced = splice(module_src, owner, name, out.code)
        if spliced is None:
            failure = "Your answer had no complete, parsable definition of it."
            passed = False
            info: dict[str, object] = {"round": round_, "spliced": False}
        else:
            r = run_generated_test(tests, spliced, name, require_focal_execution=False)
            passed, failure = r.passed, r.stdout_tail
            info = {"round": round_, "spliced": True, "passed": r.passed, "reason": r.reason,
                    "tests_passed": r.tests_passed, "tests_total": r.tests_total}
        out.rounds.append(info)
        if passed or round_ == max_rounds:
            return
        result = provider.generate(repair_prompt(base, extract_code_block(out.code) or out.code, failure), config)
        out.results.append(result)
        out.code = result.text


def run_code_arm(
    arm: str, provider: InferenceProvider, config: ModelConfig, *, paragraph: str, template: str,
    module_src: str, owner: str, name: str, max_rounds: int = 2, il_repairs: int = 1,
) -> CodeOutput:
    out = CodeOutput(code="")
    skel = skeleton(module_src, owner, name)
    if arm in ("C0", "C0k", "C2", "C2k"):
        # single shot; the k variants add only the contract line (no IL, no tests)
        request = paragraph if arm.startswith("C0") else template
        _code_loop(provider, config, code_prompt(request, skel, owner, None, arm.endswith("k")),
                   module_src, owner, name, None, 0, out)
    elif arm == "C1":
        t = provider.generate(write_tests_prompt(paragraph), config)
        out.results.append(t)
        out.tests, out.tests_source = t.text, "model"
        tests_src = extract_code_block(t.text)
        _code_loop(provider, config, code_prompt(paragraph, skel, owner, tests_src, False),
                   module_src, owner, name, t.text if tests_src else None, max_rounds, out)
    elif arm in ("C3", "C3k"):
        il = run_il_arm(provider, config, template, max_repairs=il_repairs)
        out.results += il.results
        out.il_valid, out.il_problems = il.il_valid, il.il_problems
        tests_src = extract_code_block(il.text) if il.text else None
        out.tests, out.tests_source = (il.text, "compiled") if tests_src else (None, "none")
        shown = visible_tests(tests_src) if tests_src else None
        _code_loop(provider, config, code_prompt(template, skel, owner, shown, arm == "C3k"),
                   module_src, owner, name, il.text if tests_src else None, max_rounds, out)
    else:
        raise ValueError(f"unknown code arm {arm!r}; use one of {CODE_ARMS}")
    return out
