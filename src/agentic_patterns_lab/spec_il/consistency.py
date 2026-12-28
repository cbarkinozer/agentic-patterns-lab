"""Spec self-consistency: checks a spec against itself, before any code exists.

Every example case must satisfy every property it falls under: if a case calls the
unit with values inside a property's domain and its `requires` holds, the case's
expected result must make the property's `ensures` true. A translation error that
changes one representation but not the other (a 10% rule next to an example that
shows 20%) shows up here, without running the code. Cases whose values can't be
evaluated without the real module ($mock, $ref, $obj, $new, ...) are skipped, not guessed.
"""

from __future__ import annotations

import ast
import builtins
from typing import Any, cast

from agentic_patterns_lab.spec_il.schema import ALLOWED_BUILTINS, Property, Spec

_SAFE_BUILTINS: dict[str, Any] = {
    # dynamic-ok: fixed whitelist of builtin names, read once at import
    name: getattr(builtins, name)  # dynamic-ok: whitelisted builtin
    for name in ALLOWED_BUILTINS
    if hasattr(builtins, name)  # dynamic-ok: whitelisted builtin
}


class _Opaque(Exception):
    """A value that can only be built inside the real module."""


def to_python(value: object) -> object:
    if isinstance(value, dict):
        d = cast("dict[str, Any]", value)
        if len(d) == 1 and str(next(iter(d))).startswith("$"):
            tag, inner = next(iter(d.items()))
            if tag == "$tuple":
                return tuple(to_python(v) for v in cast("list[Any]", inner))
            if tag == "$set":
                return {to_python(v) for v in cast("list[Any]", inner)}
            if tag == "$bytes":
                return str(inner).encode("utf-8")
            raise _Opaque(tag)
        return {k: to_python(v) for k, v in d.items()}
    if isinstance(value, list):
        return [to_python(v) for v in cast("list[Any]", value)]
    return value


def _in_domain(value: object, strategy: object) -> bool:
    if isinstance(strategy, str):
        strategy = {strategy: None}
    kind, arg = next(iter(cast("dict[str, Any]", strategy).items()))
    if kind == "int":
        return (isinstance(value, int) and not isinstance(value, bool)
                and (arg is None or arg[0] <= value <= arg[1]))
    if kind == "float":
        return isinstance(value, (int, float)) and (arg is None or arg[0] <= value <= arg[1])
    if kind == "text":
        return isinstance(value, str)
    if kind == "bool":
        return isinstance(value, bool)
    if kind == "none":
        return value is None
    if kind == "just":
        return value == to_python(arg)
    if kind == "one_of":
        return value in [to_python(v) for v in cast("list[Any]", arg)]
    if kind == "any_of":
        return any(_in_domain(value, s) for s in cast("list[Any]", arg))
    if kind == "list":
        return isinstance(value, list) and all(
            _in_domain(v, cast("dict[str, Any]", arg)["of"]) for v in cast("list[Any]", value))
    if kind == "dict_of":
        return isinstance(value, dict)
    return False


def _eval(expr: str, env: dict[str, object]) -> object:
    code = compile(ast.parse(expr, mode="eval"), "<spec>", "eval")  # dynamic-ok: whitelisted expression
    # whitelisted by parse_spec (no calls outside ALLOWED_BUILTINS, no private attributes)
    return eval(code, {"__builtins__": _SAFE_BUILTINS}, env)  # noqa: S307  # dynamic-ok: see above


def check_consistency(spec: Spec) -> list[str]:
    """Return one message per contradiction between an example and a property."""
    problems: list[str] = []
    for case in spec.cases:
        if case.expect_kind != "returns" or case.dependencies or spec.dependencies:
            continue  # raises/satisfies/fakes: the property may not apply as written
        try:
            args = {k: to_python(v) for k, v in case.call.items()}
            expected = to_python(case.expect_value)
        except _Opaque:
            continue
        for prop in spec.properties:
            problems += _check_one(case.name, args, expected, prop)
    return problems


def _check_one(
    case_name: str, args: dict[str, object], expected: object, prop: Property
) -> list[str]:
    if set(prop.forall) - set(args):
        return []
    if not all(_in_domain(args[p], s) for p, s in prop.forall.items()):
        return []
    env: dict[str, object] = {**args, "result": expected}
    try:
        if prop.requires and not _eval(prop.requires, env):
            return []
        if not _eval(prop.ensures, env):
            return [f"case {case_name!r} contradicts property {prop.name!r}: "
                    f"with {args} the expected result {expected!r} violates {prop.ensures!r}"]
    except Exception as exc:  # noqa: BLE001 -- report, never crash on a bad spec
        return [f"case {case_name!r} vs property {prop.name!r}: could not evaluate ({exc})"]
    return []
