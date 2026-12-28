"""Spec IL v0: a small, language-neutral behaviour spec for one function or method.

The IL is the middle layer of the spec-first pipeline:

    controlled-English template  ->  IL (this)  ->  tests/contracts (deterministic compiler)  ->  code

A model (or a human) writes the IL; everything after it is ordinary code. The IL
says WHAT must hold, never HOW to compute it, so it can be compiled to tests in
any language. v0 ships one backend: pytest (+ unittest.mock, Hypothesis).

Document shape (YAML or JSON):

    spec_version: 0
    unit:
      name: apply_discount          # function or method name
      kind: function                # function | method
      owner: Cart                   # class name, methods only
      construct: {currency: EUR}    # methods only, optional: run __init__ with these
                                    # keyword arguments (default: bypass __init__)
      async: false
    state:                          # methods only: instance attributes before the call
      items: []
    dependencies:                   # names the unit uses, replaced in every case:
      - {name: requests.get, returns: {$mock: {status_code: 200}}}   # by a callable fake
      - {name: MAX_RETRIES, value: 3}                                 # or by a plain value
    cases:
      - name: twenty percent
        call: {price: 200, pct: 20}             # keyword arguments
        expect: {returns: 160}                  # or raises / satisfies / returns_approx
        dependencies: [...]                     # optional, per case (override by name)
        state: {items: [3]}                     # optional, per case (methods; merged over state)
        calls: [{name: requests.get, called: true, with: {args: ["u"]}}]
        state_after: {items: [1]}               # methods only
    properties:
      - name: never above price
        forall: {price: {int: [0, 1000000]}, pct: {int: [0, 100]}}
        requires: "pct != 50"                   # optional assumption
        ensures: "0 <= result <= price"

Values are JSON values plus tagged forms: {$tuple: [...]}, {$bytes: "..."},
{$set: [...]}, {$ref: "Color.RED"} (a name from the module under test), and test
doubles (v0.1):
    {$mock: {attr: v, "m()": v}}       a mock: every other attribute exists too
    {$obj: {attr: v, "m()": v}}        a plain object with ONLY these attributes
    {$amock: {"m()": v}}               a mock whose listed methods are async (await m())
    {$mock: {"()": v}}                 calling the mock itself returns v (also {$raises: ...})
    {$var: name}                       the case's `vars:` value of that name (same object)
Cases may also have `vars: {name: value}` (built first, shared by reference, usable in
satisfies), `stdout: "exact printed text"`, and dependencies may name a `module:`
(e.g. "..polling.types") to patch a name the unit imports lazily from it. In methods,
`satisfies` may use `self`.
    {"m()": {$raises: ValueError}}     inside $mock/$obj/$instance: m() raises
    {$raises: {type: KeyError, args: ["k"]}}   ... with constructor arguments
    {$new: {type: io.BytesIO, args: [...], kwargs: {...}}}   a real object
    {$instance: Name} / {$instance: {type: Name, attrs: {...}}}   passes isinstance(x, Name)
    {$class: Name} / {$class: {name: Name, base: Exception}}      a fresh class, e.g. as a
        dependency value for a class or exception from a module that isn't installed
Names in $new/$instance/exceptions: the module under test first, then importable
modules (io.BytesIO). Dependencies may name attributes the module lacks; they are
created for the test. Expressions are a small
Python-syntax subset over the parameters, `result` and a few builtins; other
backends translate the same AST.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import Any, cast

import yaml

SPEC_VERSION = 0

ALLOWED_BUILTINS = frozenset({
    "len", "abs", "min", "max", "sum", "all", "any", "sorted", "set", "list", "tuple",
    "dict", "str", "int", "float", "bool", "isinstance", "round", "type", "None",
    "True", "False",
})
STRATEGY_KINDS = frozenset({
    "int", "float", "text", "bool", "none", "just", "one_of", "list", "dict_of", "any_of",
})
EXPECT_KINDS = ("returns", "returns_approx", "raises", "satisfies")
VALUE_TAGS = frozenset({
    "$tuple", "$bytes", "$set", "$mock", "$ref", "$obj", "$new", "$instance", "$class", "$raises",
    "$amock", "$var",
})
_ATTR_TAGS = ("$mock", "$obj", "$amock")


class SpecError(ValueError):
    """Raised with every problem found, one per line, so it can be fed back to a model."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass
class Dependency:
    name: str
    returns: Any = None
    raises: Any = None  # exception name, or {type: name, args: [...]}
    side_effect: list[Any] | None = None
    is_async: bool = False
    has_returns: bool = False
    value: Any = None
    has_value: bool = False
    module: str | None = None  # patch `name` inside this module (lazy imports; ".." = relative)


@dataclass
class CallCheck:
    name: str
    called: bool = True
    args: list[Any] | None = None
    kwargs: dict[str, Any] | None = None


@dataclass
class Case:
    name: str
    call: dict[str, Any]
    expect_kind: str
    expect_value: Any
    dependencies: list[Dependency] = field(default_factory=lambda: list[Dependency]())
    calls: list[CallCheck] = field(default_factory=lambda: list[CallCheck]())
    state_after: dict[str, Any] | None = None
    state: dict[str, Any] | None = None
    expect_match: str | None = None  # with raises: text the error message must contain
    stdout: str | None = None  # exact text the call must print
    vars: dict[str, Any] | None = None  # named values, shared by reference via {$var: name}


@dataclass
class Property:
    name: str
    forall: dict[str, Any]
    ensures: str
    requires: str | None = None


@dataclass
class Spec:
    name: str
    kind: str
    owner: str | None
    construct: dict[str, Any] | None
    is_async: bool
    state: dict[str, Any]
    dependencies: list[Dependency]
    cases: list[Case]
    properties: list[Property]


def _as_dict(value: object) -> dict[str, Any] | None:
    return cast("dict[str, Any]", value) if isinstance(value, dict) else None


def _as_list(value: object) -> list[Any] | None:
    return cast("list[Any]", value) if isinstance(value, list) else None


def _is_dotted(name: object) -> bool:
    return isinstance(name, str) and bool(name) and all(p.isidentifier() for p in name.split("."))


def _check_exception(raw: object, where: str, problems: list[str]) -> None:
    """An exception: a dotted name, or {type: name, args: [...]}."""
    d = _as_dict(raw)
    if d is None:
        if not _is_dotted(raw):
            problems.append(f"{where}: needs an exception name or {{type: Name, args: [...]}}")
        return
    if not _is_dotted(d.get("type")) or set(d) - {"type", "args"}:
        problems.append(f"{where}: needs {{type: ExceptionName, args: [...]}}")
    if "args" in d:
        args = _as_list(d["args"])
        if args is None:
            problems.append(f"{where}.args needs a list")
        for i, v in enumerate(args or []):
            _check_value(v, f"{where}.args[{i}]", problems)


def _check_attrs(attrs: object, tag: str, where: str, problems: list[str]) -> None:
    d = _as_dict(attrs)
    if d is None:
        problems.append(f"{where}: {tag} needs a mapping of attributes")
        return
    for k, v in d.items():
        key = str(k)
        if key != "()" and not key.removesuffix("()").isidentifier():
            problems.append(f"{where}: {key!r} must be an attribute name, 'method()', or '()' (calling it)")
        _check_value(v, f"{where}.{key}", problems, method_slot=key.endswith("()"))


def _check_value(
    value: object, where: str, problems: list[str], *, method_slot: bool = False,
) -> None:
    d = _as_dict(value)
    if d is not None:
        tags = [k for k in d if str(k).startswith("$")]
        if tags:
            if len(d) != 1 or tags[0] not in VALUE_TAGS:
                problems.append(f"{where}: tagged value must be exactly one of {sorted(VALUE_TAGS)}")
                return
            tag, inner = tags[0], d[tags[0]]
            if tag in ("$tuple", "$set"):
                if _as_list(inner) is None:
                    problems.append(f"{where}: {tag} needs a list")
                for i, v in enumerate(_as_list(inner) or []):
                    _check_value(v, f"{where}[{i}]", problems)
            elif tag == "$var":
                if not (isinstance(inner, str) and inner.isidentifier()):
                    problems.append(f"{where}: $var needs the name of a case var")
            elif tag in ("$bytes", "$ref"):
                if not isinstance(inner, str):
                    problems.append(f"{where}: {tag} needs a string")
            elif tag in _ATTR_TAGS:
                _check_attrs(inner, tag, where, problems)
            elif tag == "$raises":
                if not method_slot:
                    problems.append(f"{where}: $raises only goes on a 'method()' key of "
                                    "$mock/$obj/$amock/$instance (use raises: for dependencies)")
                _check_exception(inner, where, problems)
            elif tag == "$new":
                n = _as_dict(inner)
                if n is None or not _is_dotted(n.get("type")) or set(n) - {"type", "args", "kwargs"}:
                    problems.append(f"{where}: $new needs {{type: dotted.Name, args: [...], kwargs: {{...}}}}")
                else:
                    for i, v in enumerate(_as_list(n.get("args", [])) or []):
                        _check_value(v, f"{where}.args[{i}]", problems)
                    for k, v in (_as_dict(n.get("kwargs", {})) or {}).items():
                        _check_value(v, f"{where}.kwargs.{k}", problems)
            elif tag == "$instance":
                n = _as_dict(inner)
                if n is None:
                    if not _is_dotted(inner):
                        problems.append(f"{where}: $instance needs a class name or {{type: Name, attrs: {{...}}}}")
                elif not _is_dotted(n.get("type")) or set(n) - {"type", "attrs"}:
                    problems.append(f"{where}: $instance needs {{type: Name, attrs: {{...}}}}")
                elif "attrs" in n:
                    _check_attrs(n["attrs"], "$instance.attrs", where, problems)
            elif tag == "$class":
                n = _as_dict(inner)
                if n is None:
                    if not (isinstance(inner, str) and inner.isidentifier()):
                        problems.append(f"{where}: $class needs a class name or {{name: Name, base: Exception}}")
                elif not (isinstance(n.get("name"), str) and str(n["name"]).isidentifier()) or (
                    "base" in n and not _is_dotted(n["base"])) or set(n) - {"name", "base"}:
                    problems.append(f"{where}: $class needs {{name: Name, base: BaseName}}")
            return
        for k, v in d.items():
            _check_value(v, f"{where}.{k}", problems)
        return
    lst = _as_list(value)
    if lst is not None:
        for i, v in enumerate(lst):
            _check_value(v, f"{where}[{i}]", problems)


def check_expression(expr: str, names: set[str], where: str, problems: list[str]) -> None:
    """Allow a small, side-effect-free Python subset that every backend can translate."""
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        problems.append(f"{where}: not a valid expression ({exc.msg}): {expr!r}")
        return
    allowed_nodes = (
        ast.Expression, ast.BoolOp, ast.BinOp, ast.UnaryOp, ast.Compare, ast.Call,
        ast.Name, ast.Load, ast.Constant, ast.Attribute, ast.Subscript, ast.Slice,
        ast.List, ast.Tuple, ast.Set, ast.Dict, ast.IfExp,
        ast.And, ast.Or, ast.Not, ast.USub, ast.UAdd,
        ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow,
        ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn, ast.Is, ast.IsNot,
    )
    for node in ast.walk(tree):
        if not isinstance(node, allowed_nodes):
            problems.append(f"{where}: {type(node).__name__} is not allowed in expressions: {expr!r}")
            return
        if isinstance(node, ast.Name) and node.id not in names and node.id not in ALLOWED_BUILTINS:
            problems.append(f"{where}: unknown name {node.id!r} (use parameters, result, or "
                            f"{sorted(ALLOWED_BUILTINS - {'None', 'True', 'False'})})")
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            # dunders reach interpreter internals (__class__, __globals__); _private is fine
            problems.append(f"{where}: dunder attribute access {node.attr!r} is not allowed")


def _check_strategy(strategy: object, where: str, problems: list[str]) -> None:
    d = _as_dict(strategy)
    if d is None or len(d) != 1:
        problems.append(f"{where}: strategy must be a one-key mapping, one of {sorted(STRATEGY_KINDS)}")
        return
    kind, arg = next(iter(d.items()))
    if kind not in STRATEGY_KINDS:
        problems.append(f"{where}: unknown strategy {kind!r}, use one of {sorted(STRATEGY_KINDS)}")
        return
    if kind in ("int", "float"):
        lst = _as_list(arg)
        if arg is not None and (
            lst is None or len(lst) != 2 or not all(isinstance(x, (int, float)) for x in lst)
        ):
            problems.append(f"{where}: {kind} needs [low, high] or null (unbounded)")
    elif kind == "text":
        if arg is not None and _as_dict(arg) is None:
            problems.append(f"{where}: text takes null or {{max: N, alphabet: '...'}}")
    elif kind in ("one_of", "any_of"):
        lst = _as_list(arg)
        if not lst:
            problems.append(f"{where}: {kind} needs a non-empty list")
        elif kind == "any_of":
            for i, sub in enumerate(lst):
                _check_strategy(sub if _as_dict(sub) is not None else {str(sub): None},
                                f"{where}.any_of[{i}]", problems)
        else:
            for i, v in enumerate(lst):
                _check_value(v, f"{where}.one_of[{i}]", problems)
    elif kind == "list":
        a = _as_dict(arg)
        if a is None or "of" not in a:
            problems.append(f"{where}: list needs {{of: <strategy>, max: N}}")
        else:
            _check_strategy(a["of"], f"{where}.of", problems)
    elif kind == "dict_of":
        a = _as_dict(arg)
        if a is None or "keys" not in a or "values" not in a:
            problems.append(f"{where}: dict_of needs {{keys: <strategy>, values: <strategy>}}")
        else:
            _check_strategy(a["keys"], f"{where}.keys", problems)
            _check_strategy(a["values"], f"{where}.values", problems)
    elif kind == "just":
        _check_value(arg, f"{where}.just", problems)


def _parse_dependency(raw: object, where: str, problems: list[str]) -> Dependency | None:
    d = _as_dict(raw)
    if d is None or not isinstance(d.get("name"), str) or not d["name"]:
        problems.append(f"{where}: dependency needs a non-empty string 'name'")
        return None
    name = str(d["name"])
    if not all(part.isidentifier() for part in name.split(".")):
        problems.append(f"{where}: dependency name {name!r} must be a dotted identifier")
    outcomes = [k for k in ("returns", "raises", "side_effect", "value") if k in d]
    if len(outcomes) > 1:
        problems.append(f"{where}: use only one of returns / raises / side_effect / value")
    if "value" in d and d.get("async"):
        problems.append(f"{where}: a plain value can't be async")
    if "value" in d:
        _check_value(d["value"], f"{where}.value", problems)
    module = d.get("module")
    if module is not None and not (isinstance(module, str) and _is_dotted(module.lstrip("."))):
        problems.append(f"{where}.module: a dotted module name, leading dots for relative imports")
    if module is not None and not name.isidentifier():
        problems.append(f"{where}: with module, name is one attribute of that module")
    unknown = set(d) - {"name", "returns", "raises", "side_effect", "async", "value", "module"}
    if unknown:
        problems.append(f"{where}: unknown keys {sorted(unknown)}")
    if "returns" in d:
        _check_value(d["returns"], f"{where}.returns", problems)
    if "raises" in d:
        _check_exception(d["raises"], f"{where}.raises", problems)
    side = d.get("side_effect")
    if side is not None and _as_list(side) is None:
        problems.append(f"{where}: side_effect needs a list of successive return values")
    return Dependency(
        name=name, returns=d.get("returns"), raises=d.get("raises"),
        side_effect=_as_list(side), is_async=bool(d.get("async", False)),
        has_returns="returns" in d, value=d.get("value"), has_value="value" in d,
        module=module if isinstance(module, str) else None,
    )


def parse_spec(source: str | dict[str, Any]) -> Spec:
    """Parse and validate an IL document. Raises SpecError listing every problem."""
    problems: list[str] = []
    if isinstance(source, str):
        try:
            raw: Any = yaml.safe_load(source)
        except yaml.YAMLError as exc:
            raise SpecError([f"not valid YAML: {exc}"]) from exc
    else:
        raw = source
    doc = _as_dict(raw)
    if doc is None:
        raise SpecError(["the spec must be a mapping with keys unit, cases, ..."])

    unknown_top = set(doc) - {"spec_version", "unit", "state", "dependencies", "cases", "properties"}
    if unknown_top:
        problems.append(f"top level: unknown keys {sorted(unknown_top)}")
    if doc.get("spec_version", SPEC_VERSION) != SPEC_VERSION:
        problems.append(f"spec_version must be {SPEC_VERSION}")

    unit = _as_dict(doc.get("unit")) or {}
    name = unit.get("name")
    if not isinstance(name, str) or not name.isidentifier():
        problems.append("unit.name must be the function or method name")
        name = "unknown"
    kind = unit.get("kind", "function")
    if kind not in ("function", "method"):
        problems.append("unit.kind must be 'function' or 'method'")
    owner = unit.get("owner")
    if kind == "method" and not (isinstance(owner, str) and owner.isidentifier()):
        problems.append("unit.owner (the class name) is required for methods")
    if kind == "function" and owner is not None:
        problems.append("unit.owner is only for methods")
    is_async = bool(unit.get("async", False))
    unknown_unit = set(unit) - {"name", "kind", "owner", "construct", "async"}
    if unknown_unit:
        problems.append(f"unit: unknown keys {sorted(unknown_unit)}")
    construct = _as_dict(unit.get("construct")) if "construct" in unit else None
    if "construct" in unit and (construct is None or kind != "method"):
        problems.append("unit.construct must be a mapping of __init__ keyword arguments (methods only)")
    for k, v in (construct or {}).items():
        _check_value(v, f"unit.construct.{k}", problems)

    state = _as_dict(doc.get("state")) or {}
    if state and kind != "method":
        problems.append("state is only for methods")
    for k, v in state.items():
        if not str(k).isidentifier():
            problems.append(f"state: {k!r} is not an attribute name")
        _check_value(v, f"state.{k}", problems)

    deps: list[Dependency] = []
    for i, rd in enumerate(_as_list(doc.get("dependencies")) or []):
        dep = _parse_dependency(rd, f"dependencies[{i}]", problems)
        if dep:
            deps.append(dep)

    raw_cases = _as_list(doc.get("cases")) or []
    raw_props = _as_list(doc.get("properties")) or []
    if not raw_cases and not raw_props:
        problems.append("give at least one case or property")

    cases: list[Case] = []
    for i, rc in enumerate(raw_cases):
        where = f"cases[{i}]"
        c = _as_dict(rc)
        if c is None:
            problems.append(f"{where}: must be a mapping")
            continue
        unknown = set(c) - {"name", "call", "expect", "dependencies", "calls", "state_after", "state",
                            "stdout", "vars"}
        case_vars = _as_dict(c.get("vars")) if "vars" in c else None
        if "vars" in c and case_vars is None:
            problems.append(f"{where}.vars must be a mapping of name: value")
        for k, v in (case_vars or {}).items():
            if not str(k).isidentifier():
                problems.append(f"{where}.vars: {k!r} must be an identifier")
            _check_value(v, f"{where}.vars.{k}", problems)
        if "stdout" in c and not isinstance(c["stdout"], str):
            problems.append(f"{where}.stdout must be the exact printed text")
        if unknown:
            problems.append(f"{where}: unknown keys {sorted(unknown)}")
        call = _as_dict(c.get("call", {}))
        if call is None:
            problems.append(f"{where}.call: must map parameter names to values")
            call = {}
        for k, v in call.items():
            if not str(k).isidentifier():
                problems.append(f"{where}.call: {k!r} is not a parameter name")
            _check_value(v, f"{where}.call.{k}", problems)
        expect = _as_dict(c.get("expect")) or {}
        kinds = [k for k in EXPECT_KINDS if k in expect]
        if len(kinds) != 1 or set(expect) - set(EXPECT_KINDS) - {"match"}:
            problems.append(f"{where}.expect: needs exactly one of {list(EXPECT_KINDS)}")
            continue
        match = expect.get("match")
        if "match" in expect and (kinds[0] != "raises" or not isinstance(match, str)):
            problems.append(f"{where}.expect.match: a message substring, only with raises")
        ekind = kinds[0]
        evalue = expect[ekind]
        if ekind in ("returns",):
            _check_value(evalue, f"{where}.expect.returns", problems)
        elif ekind == "returns_approx" and not isinstance(evalue, (int, float)):
            problems.append(f"{where}.expect.returns_approx needs a number")
        elif ekind == "raises" and not (isinstance(evalue, str) and evalue.replace(".", "").isidentifier()):
            problems.append(f"{where}.expect.raises needs an exception name")
        elif ekind == "satisfies":
            if not isinstance(evalue, str):
                problems.append(f"{where}.expect.satisfies needs an expression string")
            else:
                names: set[str] = {str(k) for k in call} | {"result"} | {str(k) for k in (case_vars or {})}
                if kind == "method":
                    names.add("self")
                check_expression(evalue, names, f"{where}.expect.satisfies", problems)
        case_deps = [
            d for j, rd in enumerate(_as_list(c.get("dependencies")) or [])
            if (d := _parse_dependency(rd, f"{where}.dependencies[{j}]", problems))
        ]
        checks: list[CallCheck] = []
        for j, rk in enumerate(_as_list(c.get("calls")) or []):
            k = _as_dict(rk)
            if k is None or not isinstance(k.get("name"), str):
                problems.append(f"{where}.calls[{j}]: needs a 'name'")
                continue
            with_ = _as_dict(k.get("with")) or {}
            args = _as_list(with_.get("args"))
            kwargs = _as_dict(with_.get("kwargs"))
            known = {d.name for d in deps} | {d.name for d in case_deps}
            if k["name"] not in known:
                problems.append(f"{where}.calls[{j}]: {k['name']!r} is not a declared dependency")
            checks.append(CallCheck(name=str(k["name"]), called=bool(k.get("called", True)),
                                    args=args, kwargs=kwargs))
        state_after = _as_dict(c.get("state_after"))
        if state_after is not None and kind != "method":
            problems.append(f"{where}.state_after is only for methods")
        case_state = _as_dict(c.get("state")) if "state" in c else None
        if "state" in c and (case_state is None or kind != "method"):
            problems.append(f"{where}.state must be a mapping of attributes (methods only)")
        for k, v in (case_state or {}).items():
            _check_value(v, f"{where}.state.{k}", problems)
        cases.append(Case(
            name=str(c.get("name", f"case {i}")), call=call, expect_kind=ekind,
            expect_value=evalue, dependencies=case_deps, calls=checks, state_after=state_after,
            expect_match=match if isinstance(match, str) else None,
            stdout=c["stdout"] if isinstance(c.get("stdout"), str) else None,
            vars=case_vars,
            state=case_state,
        ))

    props: list[Property] = []
    for i, rp in enumerate(raw_props):
        where = f"properties[{i}]"
        p = _as_dict(rp)
        if p is None:
            problems.append(f"{where}: must be a mapping")
            continue
        forall = _as_dict(p.get("forall")) or {}
        if not forall:
            problems.append(f"{where}.forall: map each parameter to a strategy")
        for k, s in forall.items():
            _check_strategy(s, f"{where}.forall.{k}", problems)
        names = set(forall) | {"result"}
        ensures = p.get("ensures")
        if not isinstance(ensures, str):
            problems.append(f"{where}.ensures: needs an expression string")
            ensures = "True"
        else:
            check_expression(ensures, names, f"{where}.ensures", problems)
        requires = p.get("requires")
        if requires is not None:
            if not isinstance(requires, str):
                problems.append(f"{where}.requires: needs an expression string")
                requires = None
            else:
                check_expression(requires, set(forall), f"{where}.requires", problems)
        props.append(Property(name=str(p.get("name", f"property {i}")), forall=forall,
                              ensures=ensures, requires=requires))

    if problems:
        raise SpecError(problems)
    return Spec(name=name, kind=str(kind), owner=cast("str | None", owner), construct=construct,
                is_async=is_async,
                state=state, dependencies=deps, cases=cases, properties=props)
