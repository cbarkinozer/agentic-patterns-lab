# Level 2: contracts checked by CrossHair

Two styles, both checked by CrossHair, both clean under basedpyright strict and
visible to mutmut (no decorators). The gate checks both at once
(`--analysis_kind=PEP316,asserts`).

## Default: contract comments in the docstring (PEP 316)

The contract sits where an AI (and a human) reads first, keeps the body clean,
and is machine-checked:

```python
def apply_discount(price: int, pct: int) -> int:
    """Price after a pct% discount, rounded down.

    pre: price >= 0
    pre: 0 <= pct <= 100
    post: 0 <= __return__ <= price
    intent: a 100% discount makes the item free; never pay more than the price.
    """
    return price - price * pct // 100
```

- `pre:` lines are preconditions (inputs that fail them are skipped), `post:`
  lines postconditions; `__return__` is the result, `__old__.x` the value of an
  argument before the call (for mutation of lists/objects).
- `intent:` lines are plain-language requirements that can't be written as an
  expression. CrossHair ignores them; the AI treats them as part of the spec and
  covers them with tests. They are never counted as "verified".
- Docstring contracts don't run at runtime, so pytest doesn't check them.
  Restate each `post:` as a Hypothesis property test so plain pytest/CI and
  mutmut also exercise it.

## Alternative: assert contracts in the body

Use when you also want the contract checked at runtime during every test run
(any test or Hypothesis input that breaks a postcondition fails right there,
which also helps mutmut kill mutants). Preconditions as `assert`s at the top,
postconditions right before each `return`:

```python
def apply_discount(price: int, pct: int) -> int:
    """Price after a pct% discount, rounded down."""
    assert price >= 0 and 0 <= pct <= 100          # pre
    result = price - price * pct // 100
    assert 0 <= result <= price                    # post
    return result
```

CrossHair's `asserts` mode treats leading asserts as preconditions and any
later failing assert as a bug. Add the module to ruff's S101 per-file ignore.

## Running CrossHair

```bash
uv run crosshair check --analysis_kind=PEP316,asserts src/app/pricing.py
# src/app/pricing.py:6: error: false when calling apply_discount(1, 29) (which returns -1)
```

Useful extra commands:
- `crosshair check --analysis_kind=asserts --per_condition_timeout=30 FILE` — search longer on hard functions.
- `crosshair watch src/app/pricing.py` — re-checks continuously while editing.
- `crosshair cover module.func` — generates inputs covering the function's paths (seed for example tests).
- `crosshair diffbehavior module.old_func module.new_func` — finds an input where a refactor changed behaviour. Very useful when an agent "only refactored" something.

## Writing good contracts

A contract is only worth as much as it says. Weak: `assert result is not None`.
Strong: relates output to input.

| Kind of function | Contract ideas |
|---|---|
| Money / pricing | result in [0, price]; total == sum of parts; no rounding loss beyond 1 cent |
| Permissions | denied unless an explicit rule allows; admin-only actions never allowed for others |
| State machine | only listed transitions; terminal states stay terminal |
| Sort / search | output is a permutation of input; ordered; found index really holds the key |
| Encode / parse | decode(encode(x)) == x; parse never accepts what format rejects |
| Clamp / normalise | lo <= result <= hi; idempotent: f(f(x)) == f(x) |

Pair each contract module with Hypothesis property tests stating the same
properties, so they also run in plain pytest and in CI without CrossHair, and
turn every CrossHair counterexample into a regression example test.

## Who decides what

The AI may choose which functions get contracts and draft them; that's the
cheap, useful part. Whether code *satisfies* a contract is decided by
CrossHair and the tests, never by the AI's own judgment: model self-review is
the weak link (it tends to approve its own output), a deterministic check is
not. And the human owns the contracts once written (rules below).

## Rules for agents

- A contract change is a spec change: needs explicit human approval. Show old
  vs new and the reason.
- Never "fix" a counterexample by weakening the postcondition or adding a
  precondition that just excludes the failing input — unless the human agrees
  the input really is invalid.
- Contracts are not input validation: asserts disappear under `python -O`.
  Untrusted input is validated explicitly (Pydantic / raise ValueError) before
  it reaches contract code.

## Why not deal / icontract decorators

Measured 2026-12-28: `@deal.pre(lambda ...)` contracts produce untyped-lambda
errors under basedpyright strict, and mutmut 3 skips decorated functions, so
the contract modules — the most critical code — would get no mutation testing.
Plain asserts pass basedpyright strict, are mutated by mutmut, and CrossHair
checks them. If a project already uses deal/icontract, keep it and run
`crosshair check --analysis_kind=deal` (or `icontract`); don't migrate for its
own sake.

## What CrossHair can't do

- Real I/O, threads, C extensions with no Python fallback: it can't look inside.
- It's a bounded search; a clean run within the timeout is evidence, not proof.
- Very large/slow functions time out: split them, or contract the pure core.
