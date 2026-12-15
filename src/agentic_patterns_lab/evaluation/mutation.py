"""Mutation testing -- written entirely from scratch (deliberately not using
cosmic-ray or any existing mutation engine, per explicit instruction, so no
existing tool's bias/bugs are inherited), but aiming to *approximate*
cosmic-ray's operator coverage.

Operators implemented (one mutation per mutant): binary-operator replacement
(arithmetic + bitwise + shift), augmented-assignment operator replacement,
comparison-operator replacement (incl. is/is-not/in/not-in), boolean-operator
replacement (and/or), unary-operator replacement (+/-/~ swaps) and logical-not
removal, numeric/boolean/string/None constant replacement, and break<->continue
swap.

Deliberately NOT covered (honest scope note, so the mutation score is read as
a lower bound, not a cosmic-ray-equivalent figure): decorator removal,
exception-handler mutation, zero-iteration-loop forcing, and slice/except-type
mutations. The focal function is also the only mutation target (cosmic-ray
mutates a whole module) -- a scoping choice, since our unit of evaluation is
one focal function per task.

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

# Operator-replacement tables, broadened to approximate cosmic-ray's operator
# coverage (arithmetic/bitwise/shift binops, the full comparison set incl.
# is/is-not/in/not-in, boolean, unary) -- see `_candidates` for the structural
# operators (not-removal, break<->continue, return-value removal) and constant
# mutations. Each operator maps to a *list* of alternatives, so one site can
# yield several distinct single-mutation mutants (still one change per mutant).
_BINOP_ALTERNATIVES: dict[type[ast.operator], list[type[ast.operator]]] = {
    ast.Add: [ast.Sub, ast.Mult],
    ast.Sub: [ast.Add, ast.Mult],
    ast.Mult: [ast.Add, ast.FloorDiv],
    ast.Div: [ast.Mult, ast.FloorDiv],
    ast.FloorDiv: [ast.Div, ast.Mult],
    ast.Mod: [ast.Mult, ast.Add],
    ast.Pow: [ast.Mult],
    ast.LShift: [ast.RShift],
    ast.RShift: [ast.LShift],
    ast.BitAnd: [ast.BitOr],
    ast.BitOr: [ast.BitAnd],
    ast.BitXor: [ast.BitAnd],
}
_COMPARE_ALTERNATIVES: dict[type[ast.cmpop], list[type[ast.cmpop]]] = {
    ast.Eq: [ast.NotEq],
    ast.NotEq: [ast.Eq],
    ast.Lt: [ast.GtE, ast.LtE],
    ast.LtE: [ast.Gt, ast.Lt],
    ast.Gt: [ast.LtE, ast.GtE],
    ast.GtE: [ast.Lt, ast.Gt],
    ast.Is: [ast.IsNot],
    ast.IsNot: [ast.Is],
    ast.In: [ast.NotIn],
    ast.NotIn: [ast.In],
}
_BOOLOP_ALTERNATIVES: dict[type[ast.boolop], list[type[ast.boolop]]] = {
    ast.And: [ast.Or],
    ast.Or: [ast.And],
}
# Non-`Not` unary operators swap among themselves; `Not` is handled
# structurally (removed) in `_candidates` since there's no sensible unary op
# to swap a logical negation to.
_UNARYOP_ALTERNATIVES: dict[type[ast.unaryop], list[type[ast.unaryop]]] = {
    ast.USub: [ast.UAdd],
    ast.UAdd: [ast.USub],
    ast.Invert: [ast.USub],
}

# A "candidate" is a callable that takes the (already child-visited) node and
# returns the node with exactly one mutation applied -- in place for operator
# swaps and constant changes, or a brand-new replacement node for structural
# mutations. Both the counting pass and each apply pass go through the same
# `_candidates`, so there is a single source of truth for what is mutable and
# in what order (the dual-visitor design this replaces had to keep two copies
# of that logic in sync by hand).
_Candidate = "callable"


def _constant_alternatives(value: object) -> list[object]:
    if isinstance(value, bool):
        return [not value]
    if isinstance(value, int):
        alts = [value + 1, value - 1, 0]
        return [a for i, a in enumerate(alts) if a != value and a not in alts[:i]]
    if isinstance(value, float):
        return [value + 1.0, 0.0] if value != 0.0 else [1.0]
    if isinstance(value, str):
        return [""] if value else ["cosmicray"]
    if value is None:
        return [0]
    return []


def _candidates(node: ast.AST) -> list:
    """All single-mutation operations applicable directly at `node`, in a
    fixed order. Empty for a non-mutable node."""
    out = []

    if isinstance(node, ast.BinOp) and type(node.op) in _BINOP_ALTERNATIVES:
        for alt in _BINOP_ALTERNATIVES[type(node.op)]:
            out.append(lambda n, alt=alt: (setattr(n, "op", alt()), n)[1])

    elif isinstance(node, ast.Compare):
        for i, op in enumerate(node.ops):
            for alt in _COMPARE_ALTERNATIVES.get(type(op), []):
                def _swap(n, i=i, alt=alt):
                    n.ops[i] = alt()
                    return n
                out.append(_swap)

    elif isinstance(node, ast.BoolOp) and type(node.op) in _BOOLOP_ALTERNATIVES:
        for alt in _BOOLOP_ALTERNATIVES[type(node.op)]:
            out.append(lambda n, alt=alt: (setattr(n, "op", alt()), n)[1])

    elif isinstance(node, ast.UnaryOp):
        if isinstance(node.op, ast.Not):
            out.append(lambda n: n.operand)  # `not x` -> `x`
        elif type(node.op) in _UNARYOP_ALTERNATIVES:
            for alt in _UNARYOP_ALTERNATIVES[type(node.op)]:
                out.append(lambda n, alt=alt: (setattr(n, "op", alt()), n)[1])

    elif isinstance(node, ast.AugAssign) and type(node.op) in _BINOP_ALTERNATIVES:
        for alt in _BINOP_ALTERNATIVES[type(node.op)]:
            out.append(lambda n, alt=alt: (setattr(n, "op", alt()), n)[1])

    elif isinstance(node, ast.Constant):
        for alt_value in _constant_alternatives(node.value):
            out.append(
                lambda n, v=alt_value: ast.copy_location(ast.Constant(value=v), n)
            )

    elif isinstance(node, ast.Break):
        out.append(lambda n: ast.copy_location(ast.Continue(), n))
    elif isinstance(node, ast.Continue):
        out.append(lambda n: ast.copy_location(ast.Break(), n))

    return out


class _Mutator(ast.NodeTransformer):
    """Single-pass engine for both counting and applying. With
    `target_index=None` it only counts candidates (via `self.count`); with an
    int it applies exactly the `target_index`-th candidate (in post-order
    traversal) and leaves everything else untouched. One class = one
    traversal order shared by counting and applying, so they can never drift
    apart.
    """

    def __init__(self, target_index: int | None) -> None:
        self.target_index = target_index
        self.seen = 0
        self.count = 0
        self.applied = False

    def visit(self, node: ast.AST) -> ast.AST:
        self.generic_visit(node)  # process children first (post-order)
        for candidate in _candidates(node):
            if self.target_index is None:
                self.count += 1
                continue
            idx = self.seen
            self.seen += 1
            if idx == self.target_index:
                self.applied = True
                return candidate(node)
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
    Deterministic: candidates are addressed in post-order traversal order and
    truncated to the first `max_mutants`, not randomly sampled, so a re-run
    reproduces the same mutants. Returns [] if the function can't be
    parsed/located or has no mutable sites (e.g. a pure pass-through).
    """
    try:
        tree = ast.parse(reference_module_source)
    except SyntaxError:
        return []

    focal = _find_focal_node(tree, func_name)
    if focal is None:
        return []

    counter = _Mutator(target_index=None)
    counter.visit(focal)
    n_sites = min(counter.count, max_mutants)

    mutants = []
    for i in range(n_sites):
        mutant_tree = ast.parse(reference_module_source)
        mutant_focal = _find_focal_node(mutant_tree, func_name)
        mutator = _Mutator(target_index=i)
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
