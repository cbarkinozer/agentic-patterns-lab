"""Mutation testing -- written entirely from scratch (deliberately not using
Pynguin/DynaMOSA or any existing mutation engine, per explicit instruction,
so no existing tool's bias/bugs are inherited).

Classic idea: inject a single small semantic change into the focal function
(a "mutant"), re-run the SAME generated test against the mutant, and check
whether it still passes. If it still passes, the test didn't actually verify
the behavior that changed -- it "survived" the mutant, meaning the test
wasn't exercising that logic in a way that could catch a real bug there. A
test that is high-coverage (every line runs) but asserts nothing meaningful
about the values involved can still let every mutant survive -- mutation
testing probes exactly the gap that line coverage can't see.

Bounded by design, not by accident: only run mutants against generations
that ALREADY pass against the real reference module (if it doesn't even
pass against correct code, there's nothing to learn from mutating further),
and cap mutants per function (MAX_MUTANTS_DEFAULT). This keeps the added
cost proportional to how many generations already pass, not to the full
dataset size -- "30-task smoke scale, bounded mutants" is genuinely cheap;
it would not be at full 300-task x multi-model scale without re-evaluating
the cap.

One operator = one mutant: each mutant changes exactly one AST node in the
focal function (or method), nothing else, so a killed/survived verdict is
attributable to one specific mutation, not confounded with several at once.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass

from agentic_patterns_lab.evaluation.sandbox import SandboxResult, run_generated_test

MAX_MUTANTS_DEFAULT = 10

_BINOP_MUTATIONS: dict[type[ast.operator], type[ast.operator]] = {
    ast.Add: ast.Sub,
    ast.Sub: ast.Add,
    ast.Mult: ast.FloorDiv,
    ast.Div: ast.Mult,
    ast.FloorDiv: ast.Mult,
    ast.Mod: ast.Mult,
}
_COMPARE_MUTATIONS: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Lt: ast.GtE,
    ast.LtE: ast.Gt,
    ast.Gt: ast.LtE,
    ast.GtE: ast.Lt,
}
_BOOLOP_MUTATIONS: dict[type[ast.boolop], type[ast.boolop]] = {
    ast.And: ast.Or,
    ast.Or: ast.And,
}


class _SiteCounter(ast.NodeVisitor):
    """Count mutable sites in document order, within one target subtree
    (the focal function/method), without mutating anything -- a dry run to
    know how many sites exist and to address the i-th one deterministically
    on a later, separate pass.
    """

    def __init__(self) -> None:
        self.count = 0

    def visit_BinOp(self, node: ast.BinOp) -> None:
        if type(node.op) in _BINOP_MUTATIONS:
            self.count += 1
        self.generic_visit(node)

    def visit_Compare(self, node: ast.Compare) -> None:
        for op in node.ops:
            if type(op) in _COMPARE_MUTATIONS:
                self.count += 1
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        if type(node.op) in _BOOLOP_MUTATIONS:
            self.count += 1
        self.generic_visit(node)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> None:
        if isinstance(node.op, ast.Not):
            self.count += 1
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, bool) or isinstance(node.value, (int, float)):
            self.count += 1
        self.generic_visit(node)


class _NthSiteMutator(ast.NodeTransformer):
    """Apply exactly one mutation: the `target_index`-th mutable site in
    document order (matching `_SiteCounter`'s traversal/order exactly), left
    untouched everywhere else. Sets `self.applied = True` once it mutates,
    so the caller can detect "target index was out of range" (should not
    happen if called with an index from `_SiteCounter`, but checked anyway).
    """

    def __init__(self, target_index: int) -> None:
        self.target_index = target_index
        self.current_index = -1
        self.applied = False

    def _is_target(self) -> bool:
        self.current_index += 1
        return self.current_index == self.target_index

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        self.generic_visit(node)
        if type(node.op) in _BINOP_MUTATIONS and self._is_target():
            node.op = _BINOP_MUTATIONS[type(node.op)]()
            self.applied = True
        return node

    def visit_Compare(self, node: ast.Compare) -> ast.AST:
        self.generic_visit(node)
        new_ops = []
        for op in node.ops:
            if type(op) in _COMPARE_MUTATIONS and self._is_target():
                new_ops.append(_COMPARE_MUTATIONS[type(op)]())
                self.applied = True
            else:
                new_ops.append(op)
        node.ops = new_ops
        return node

    def visit_BoolOp(self, node: ast.BoolOp) -> ast.AST:
        self.generic_visit(node)
        if type(node.op) in _BOOLOP_MUTATIONS and self._is_target():
            node.op = _BOOLOP_MUTATIONS[type(node.op)]()
            self.applied = True
        return node

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.AST:
        self.generic_visit(node)
        if isinstance(node.op, ast.Not) and self._is_target():
            self.applied = True
            return node.operand  # `not x` -> `x`
        return node

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        if (isinstance(node.value, bool) or isinstance(node.value, (int, float))) and self._is_target():
            self.applied = True
            if isinstance(node.value, bool):
                return ast.copy_location(ast.Constant(value=not node.value), node)
            return ast.copy_location(ast.Constant(value=node.value + 1), node)
        return node


def _find_focal_node(
    tree: ast.Module, func_name: str
) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return node
    return None


def generate_mutants(
    reference_module_source: str, func_name: str, max_mutants: int = MAX_MUTANTS_DEFAULT
) -> list[str]:
    """Return up to `max_mutants` mutated copies of `reference_module_source`,
    each with exactly one AST node changed inside the focal function/method.
    Deterministic: sites are addressed in AST traversal order and truncated
    to the first `max_mutants`, not randomly sampled, so a re-run reproduces
    the same mutants. Returns [] if the function can't be parsed/located or
    has no mutable sites (e.g. a pure pass-through with no operators).
    """
    try:
        tree = ast.parse(reference_module_source)
    except SyntaxError:
        return []

    focal = _find_focal_node(tree, func_name)
    if focal is None:
        return []

    counter = _SiteCounter()
    counter.visit(focal)
    n_sites = min(counter.count, max_mutants)

    mutants = []
    for i in range(n_sites):
        mutant_tree = ast.parse(reference_module_source)
        mutant_focal = _find_focal_node(mutant_tree, func_name)
        mutator = _NthSiteMutator(target_index=i)
        mutator.visit(mutant_focal)
        if mutator.applied:
            mutants.append(ast.unparse(mutant_tree))
    return mutants


@dataclass
class MutationResult:
    mutants_total: int
    mutants_killed: int
    skipped_reason: str | None = None  # "baseline_failed" | "no_mutable_sites"

    @property
    def mutation_score(self) -> float | None:
        return self.mutants_killed / self.mutants_total if self.mutants_total else None


def run_mutation_analysis(
    baseline: SandboxResult,
    raw_generation_text: str,
    reference_module_source: str,
    func_name: str,
    max_mutants: int = MAX_MUTANTS_DEFAULT,
) -> MutationResult:
    """`baseline` is the already-computed SandboxResult of this same
    generation against the real reference module (callers already have
    this from normal scoring -- never recomputed here, to avoid a
    redundant subprocess run per generation).
    """
    if not baseline.passed:
        return MutationResult(mutants_total=0, mutants_killed=0, skipped_reason="baseline_failed")

    mutants = generate_mutants(reference_module_source, func_name, max_mutants=max_mutants)
    if not mutants:
        return MutationResult(mutants_total=0, mutants_killed=0, skipped_reason="no_mutable_sites")

    killed = 0
    for mutant_source in mutants:
        mutant_result = run_generated_test(raw_generation_text, mutant_source, func_name)
        if not mutant_result.passed:
            killed += 1
    return MutationResult(mutants_total=len(mutants), mutants_killed=killed)
