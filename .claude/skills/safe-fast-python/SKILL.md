---
name: safe-fast-python
description: Make a Python project safer and faster for AI-assisted ("vibe") coding: a strict, Rust-like checking gate (ruff, basedpyright strict, a dynamic-feature checker, pytest + Hypothesis, mutation testing), assert-style contracts checked by CrossHair for critical logic, and measured speedups (profiling, native libraries, mypyc, Numba, PyO3) only where profiling shows a hot path. Use this whenever the user wants to harden, type, lint, verify or speed up a Python codebase, set up guardrails or quality gates for coding agents (AGENTS.md / CLAUDE.md rules, pre-commit, CI), asks for "Rust-like safety in Python", contracts, property-based or mutation testing, CrossHair, or asks why their Python is slow — even if they don't name any of these tools.
---

# Safe, fast Python for agent-written code

The goal: get most of what people move to Rust for (bugs caught before running,
speed where it matters) without leaving Python or porting libraries. Two ideas
carry it:

1. **Deterministic gates beat good intentions.** An agent that must pass ruff,
   a strict type checker, tests and a contract checker after every change
   catches whole bug classes the way a compiler does — and the checks are fast
   enough to run on every edit.
2. **The same type hints buy safety and speed.** Strict types feed the checker
   today and mypyc tomorrow. Speed work starts from a profile, never a hunch.

What this does not give: proof that the logic matches the *requirement*. A
wrong contract passes as happily as a wrong test. That is why mutation testing
(do the tests catch injected bugs?) sits in the gate, and why changing a
contract needs a human.

## Workflow

### 1. Look before changing

Read `pyproject.toml`, the package layout, existing tests, CI and any
AGENTS.md / CLAUDE.md. Note the Python version (CrossHair and the configs here
need ≥3.11; basedpyright and mutmut need ≥3.10), whether `uv` is used, and how
big the codebase is. On a large untyped codebase, plan a gradual rollout (step 2
"Existing code") rather than turning everything on at once — a gate that fails
on 4,000 pre-existing errors gets disabled, which is worse than no gate.

### 2. Install the Level 1 gate (all code)

Tools, all free: `uv`, `ruff`, `basedpyright` (strict), `pytest`, `hypothesis`,
`mutmut`, and the bundled `scripts/check_dynamic.py`. Exact pyproject blocks,
dev-dependency command and pre-commit config are in
`references/config.md` — copy from there rather than writing from memory; a few
details are easy to get wrong (mutmut 3 renamed its config key; ruff cannot ban
`setattr`, which is why the dynamic checker exists).

What each piece is for, so you can explain trade-offs:
- **ruff**: lint + format; flags `eval`/`exec` (S307, S102).
- **basedpyright strict**: the "compiler". Catches unchecked `None`, wrong
  argument types, missing attributes, unknown/`Any` leaks. Use `match` with
  `typing.assert_never` for exhaustive handling of enums/unions.
- **check_dynamic.py**: flags `setattr/getattr/delattr` with computed names,
  `eval/exec/compile`, writes to `__dict__`/`globals()`, and monkeypatching of
  imported modules. These defeat the type checker, so they need a written
  reason (`# dynamic-ok: <why>`).
- **Pydantic** (or dataclasses + validation) at the edges where untyped data
  enters: HTTP, files, env, LLM output. Inside, plain typed code.
- **pytest + Hypothesis**: example tests plus property tests ("never above the
  price", "decode(encode(x)) == x"). Properties are easier to get right than
  exact expected values and cover many more inputs.
- **mutmut**: injects small bugs and checks the tests notice. Surviving mutants
  are untested behaviour (in our trial: `price * pct // 100` → `/ 100` survived
  because no test checked rounding). It runs only in `gate.py --full` (mutmut
  caches results, so reruns are incremental) and reports survivors as
  warnings, not failures: some mutants are equivalent and can't be killed.
  The agent adds tests for survivors in code it changed.

**Existing code:** start with ruff + basedpyright in `"standard"` mode on the
whole project and `"strict"` on new or touched modules (per-path overrides in
`references/config.md`), then ratchet: a module, once strict, stays strict.

### 3. Pick the Level 2 modules (contracts + CrossHair)

Decide per module, and say why. A module earns contracts when it is **pure
enough** (logic, not I/O — CrossHair executes the code symbolically, so
network/disk/DB calls are out) **and** a bug there is **costly or subtle**:
money and pricing, permissions and authorization, state transitions, parsers
and encoders, core algorithms, anything with large input spaces or rare edge
cases. API routes, DB access, glue code and UI stay at Level 1 — test them
instead.

List the chosen modules in `[tool.safe-python] contract_modules` so the gate
checks them. Contract style and commands: `references/contracts.md`. Default
style: **contract comments in the docstring** (`pre:` / `post:` lines, PEP 316),
which the AI reads as the spec and CrossHair checks, printing a concrete
counterexample when one breaks; plain-language `intent:` lines hold what can't
be written as an expression (covered by tests, never counted as verified).
`assert` contracts in the body are the alternative when the check should also
run during every test. Avoid decorator libraries (deal, icontract) for new
code: in our tests decorator contracts were rejected by basedpyright strict
(untyped lambdas) and hidden from mutmut (it skips decorated functions).

The AI may pick the modules and draft the contracts. Whether code satisfies
them is decided by CrossHair and the tests, not by the AI's judgment — model
self-review tends to approve its own output.

### 4. Speed, only from a profile

Follow `references/speed.md`: profile (py-spy / scalene) → fix the algorithm or
use an already-native library (NumPy, polars, orjson) → mypyc for typed
pure-Python hot modules → Numba for numeric loops → PyO3/maturin for a single
Rust function as the last step, checked against the same Python tests. Report
the measured before/after; don't claim a speedup you didn't measure.

### 5. Write the agent rules

Add the block below to the project's AGENTS.md (and CLAUDE.md if present), so
every future agent session — including other tools — follows it. Adjust the
module list.

```markdown
## Safety gate (safe-fast-python)
- After every change run `uv run python scripts/gate.py` (fast) and fix what it
  reports. Before finishing a task run `uv run python scripts/gate.py --full`
  (adds mutation testing). Do not finish with a failing gate; for surviving
  mutants in code you changed, add tests or say why the mutant is equivalent.
- Never weaken a check to make it pass: no new `# type: ignore`, `Any`,
  `# noqa`, `# dynamic-ok`, skipped tests or loosened asserts without a written
  reason in the same line, and say so in your report.
- Contracts (`pre:`/`post:`/`intent:` docstring lines and contract asserts in
  contract modules) are the spec. Never weaken or delete
  one to make code pass. Changing a contract needs explicit human approval —
  stop and ask, showing the old and new contract and why.
- When CrossHair reports a counterexample, fix the code (or ask about the
  contract); add the counterexample as a regression test.
- Validate untyped input at the edges (Pydantic); keep the inside typed.
- Optimise only with a profile; report measured before/after numbers.
```

Copy `scripts/gate.py` and `scripts/check_dynamic.py` from this skill into the
project's `scripts/` so the gate travels with the repo and runs in CI.

### 6. Prove it works, then report

Run the gate once and show the real result. A gate that was never seen to fail
proves nothing, so also show one planted failure being caught (for example a
temporary off-by-one in a contract module, reverted afterwards) when setting up
Level 2. Report: what was installed, which modules are Level 2 and why, the
gate output, remaining pre-existing errors and the ratchet plan, and any speed
numbers measured.

## Honest limits to tell the user

- Strict types and contracts catch classes of bugs; they don't prove the code
  does what the business wanted. Tests, review and mutation testing cover part
  of that gap; a human owns the spec.
- CrossHair is a bounded search, not a proof: "no counterexample found" within
  its time budget is evidence, not a guarantee. It can't explore code that does
  real I/O.
- Docstring contracts never run, and `assert`s are removed under `python -O`.
  Contracts here are checking tools, not runtime input validation — validate untrusted input explicitly.
- Untyped third-party libraries leak `Any`; strictness is only as good as the
  stubs. Prefer typed libraries; write small typed wrappers around untyped ones.
