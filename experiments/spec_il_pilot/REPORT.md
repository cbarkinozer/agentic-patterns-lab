# Spec IL pilot — report (2026-12-28)

One place for the hypotheses, setup, results, observations and conclusions of the spec-first pilot,
so the work can be picked up later. Raw rows, logs and graders are under
`experiments/vast_2026-12-28/`; the inputs are under `experiments/spec_il_pilot/`.

## Research goal (user)

Make Python vibe coding with small language models (SLMs) more reliable and accurate. If something
works with an SLM, it is then pushed down to the smallest model that keeps it. Later the approach
should carry over to .NET, Java and C++. **Only large effects count: 20-30 points, not 3-5.**

## Hypotheses

| id | Hypothesis | Arms that test it |
|---|---|---|
| H1 | A controlled-English **template** spec gives better code than a free **paragraph** with the same facts. | C2 vs C0 |
| H2 | Asking for **pre:/post: contracts** in the docstring (PEP 316 style) makes the model write more correct code, even without IL or tests. | C0k vs C0, C2k vs C2 |
| H3 | Template → model-written **Spec IL** → deterministically compiled tests → code **fixed against those tests** beats a single shot. | C3 vs C2, C3k vs C2k |
| H4 | The model writing its **own tests** from the paragraph and fixing against them (plain TDD) beats a single shot. | C1 vs C0 |
| H5 (Q1) | For **test generation**, model writes IL → compiler makes pytest (S2) beats the model writing pytest directly from the spec (S1) or from the task card (S0h). | S2 vs S1 vs S0h |

## Setup

- **Tasks:** the lab's smoke sample, 30 real-world Python methods (tier B dataset,
  `realworld-py-v2-tier-B.jsonl`), levels L0-L3 (8/8/7/7).
- **Inputs, same facts in every arm:** template specs in `spec_writing/specs/` (written by the user's
  Sonnet agent, checked against the reference); paragraphs in `codegen_inputs/paragraphs/`
  (`scripts/render_paragraphs.py`, deterministic template → prose). Every code arm also gets the
  same module skeleton (focal body replaced by `...`).
- **Arms** (`src/agentic_patterns_lab/patterns/spec_first/codegen.py`):
  - C0 paragraph → code, single shot. C0k = C0 + `CONTRACT_LINE`.
  - C2 template → code, single shot. C2k = C2 + `CONTRACT_LINE`.
  - C1 paragraph → model's own tests → code → up to 2 fix rounds against those tests.
  - C3 template → IL (1 validator repair round) → compiled tests → code → up to 2 fix rounds.
    Invalid IL falls back to a C2-style single shot (`il_valid=False`).
  - C3k = C3 + `CONTRACT_LINE`.
  - The k arms differ from their base only by that one line (test
    `test_c0k_c2k_are_c0_c2_plus_only_the_contract_line`).
- **Grading:** `scripts/score_codegen.py` splices the generated method into the real module and runs
  **hidden** Spec IL tests (`codegen_inputs/hidden/`, 30 files written from the reference code with
  other values than the spec examples, all pass on the reference). Solved = every hidden test passes
  and the focal method actually ran. Paired sign test between arms on the same tasks.
- **Model / backend:** LFM3-1.7B (`LiquidAI/LFM3-1.7B`, bf16) on vLLM 0.36.0, torch 2.14 cu130,
  rented Vast.ai RTX 4090 24 GB (`--max-model-len 32768 --max-num-seqs 32 --seed 0`), 30 workers,
  16384 max tokens per call. The model emits reasoning before the answer. Scripts and server log:
  `experiments/vast_2026-12-28/remote/`. **Not comparable with the lab's Mac MLX runs** (different
  backend and sampling).
- **Seeds:** "default" = no `APL_SEED` (request seed from the default config); s1, s2 = `APL_SEED=1/2`.

## Results

### Single-shot arms (valid)

Hidden tests solved, out of 30 per seed:

| Arm | default | s1 | s2 | pooled /90 |
|---|---|---|---|---|
| C0 paragraph | 12 | 10 | 10 | 32 (36%) |
| C0k paragraph + contract | 13 | 12 | 10 | 35 (39%) |
| C2 template | 12 | 14 | 10 | 36 (40%) |
| C2k template + contract | 11 | 10 | 11 | 32 (36%) |

Paired over 90 task attempts (same seed, same task):
- **C0k vs C0:** +7 / −4, net +3%, p=0.55.
- **C2k vs C2:** +9 / −13, net −4%, p=0.52.
- **C2 vs C0:** +13 / −9, net +4%, p=0.52.
- **C2k vs C0:** +8 / −8.

### Fix-loop arms, first runs (INVALID, kept as evidence)

| Arm | default | s1 | s2 |
|---|---|---|---|
| C1 | 12 | – | – |
| C3 | 11 | – | – |
| C3k | 16 | 13 | 9 |

**These runs did not test H3/H4.** On the Vast machine the sandbox started `pytest` through PATH
(`os.execvp("pytest")`). The venv was not activated, so PATH had the system `/usr/local/bin/pytest`
(no lab deps, no pytest-cov). Every in-loop test run failed with empty output: `loop_passed=True`
appears 0 times in 81 C1/C3/C3k rows, and every round reason is `test_failed` with no test counts.
So the model always got "failed" with an empty failure text and did two blind repair rounds. A row
that passes its loop tests locally (4/4) failed the same way on Vast; with the venv on PATH it passed.
Hidden-test grading ran on the Mac, so the scores are right — but the arms measured "generate + 2
blind rewrites", not "fix against tests".

**Fix:** `src/agentic_patterns_lab/evaluation/sandbox.py` now runs `sys.executable -m pytest`.
Regression test: `tests/test_sandbox.py::test_uses_this_interpreters_pytest_not_the_one_on_path`
(PATH set to `/nonexistent`; it fails without the fix). Rerun rows are labelled `code<arm>fix[sN]`.

### Fix-loop arms, rerun after the fix

Same setup, sandbox fixed, rows `code<arm>fix[sN]`, 3 seeds. Hidden tests solved /30:

| Arm | default | s1 | s2 | pooled /90 |
|---|---|---|---|---|
| C1 paragraph → own tests → fix | 12 | 11 | 12 | 35 (39%) |
| C3 template → IL → tests → fix | 12 | 11 | 10 | 33 (37%) |
| C3k = C3 + contract | 13 | 11 | 12 | 36 (40%) |

Paired over 90:
- **C1 vs C0:** +9 / −6, net +3%, p=0.61.
- **C3 vs C2:** +8 / −11, net −3%, p=0.65.
- **C3k vs C2k:** +12 / −8, net +4%, p=0.50.
- **C3k vs C0:** +11 / −7, net +4%, p=0.48.
- **C3k vs C3:** +11 / −8, net +3%.

The loops now work. They still rarely reach a pass: the last round passes its own tests in only 1-4 of
30 rows per run. IL valid: C3 13/20/21, C3k 17/15/15 of 30.

**Why the loop does not help: the model's own tests are wrong.** Each row's loop tests were run on
the reference code (`loop_tests_vs_reference.py`, `.csv`). The reference passes them in only
**6/90 C1, 4/54 C3, 3/47 C3k rows (about 7%)**, so the loop mostly pushes the code toward wrong
expectations. When the tests were right, the row was solved **12/13 (92%)**. When they were wrong, it
was solved 61/178 (34%). Part of this gap is task difficulty: easy tasks get both right tests and
right code. Still, test correctness is the bottleneck, not the loop. Valid IL does not help either:
C3 solved 19/54 with valid IL and 14/36 without it; C3k 19/47 vs 17/43.

**How the loop tests are wrong (default-seed rerun rows that fail on the reference,
`loop_test_error_types.py`).**
- **Module-level failures dominate:** zero tests pass in 71/84 C1 and 32/50 C3 wrong rows.
- **C1 (pytest written directly) fails on harness and setup**, not on expected values:
  - `NameError: Solution` in 14 of 29 rows;
  - syntax or indentation errors in 4;
  - wrong patch targets on `_reference` in 5.
- **C3/C3k (IL) splits into two kinds:**
  - about half are **oracle errors**: wrong expected values, or "DID NOT RAISE";
  - about half are **object-modelling errors**: attributes missing on the stand-in object, a `MagicMock`
    used as an exception class, or the wrong argument type.
- **So test correctness has two separate problems.** (a) Setup: how to build the object and its
  doubles. This is deterministic, and the harness/compiler can own it. (b) Oracle: the expected values.
  The template already holds expected values checked against the reference, so the model could copy
  them instead of inventing new ones.

**Confound found: the `Solution` wrapper (user, 2026-12-28: "where did Solution come from?").**
- **Where it comes from.** The lab reads the reference module from the benchmark record's
  `python_solution_full`. That field wraps every focal unit in `class Solution`:
  - 18 of the 30 smoke tasks are plain module functions, turned into `Solution` methods with an added
    `self`;
  - the other 12 are real methods whose class name was replaced by `Solution`.
- **It reached every input.** The spec inputs, the template specs and the paragraphs say "class
  `Solution`" in 30/30.
- **Effect on tests.** The harness hides `Solution` and exposes the unit by its own name. A
  model-written test that calls `Solution()` therefore crashes: 14 of the 29 wrong C1 rows above.
- **Consequence.** The "~93% wrong tests" figure mixes our format artefact and setup errors with real
  oracle errors. It does **not** yet show that the model cannot predict the oracle.
- **Not affected.** Code grading with the hidden tests (they do not use `Solution`), so the code-arm
  scores stand.

**Solution removed, measurement split (user, 2026-12-28: "remove it, we forget Solution"; "you can
split the measurement in two").**
- **The wrapper is removed.** `load_tasks(unwrap_solution=True)` (used by all spec-first runners and
  scorers) gives the real shape:
  - functions are module-level again: cut from the reference method with `self` removed, AST-identical
    to it apart from docstring and string indentation, which now match the original source;
  - methods live in their **real class**, recovered from the public repos (`original_owners.json`;
    12/12 smoke methods: body match 1.0 or found in the file history).
- **Checks after the change:**
  - hidden tests 30/30 strict on the new modules;
  - oracle IL 13/13 (mutants 55/82, unchanged);
  - splice round-trip 30/30.
  - The specs, paragraphs, hidden tests and oracle IL were migrated by
    `scripts/remove_solution_wrapper.py`: `Class: none` for functions, the real class name for methods
    (also in values that print the class name).
  - The sandbox now prefers classes defined in the module over imported ones, so `BytesIO.close` no
    longer competes with `IOHandles.close`.
- **The measurement is split** (`scripts/test_correctness.py`, sandbox `per_test=True`, junit per
  test):
  - **setup accuracy** = tests that reach their check / all tests;
  - **oracle accuracy** = tests that pass / tests that reached their check.

On the existing rows (run on the old `Solution` modules, graded with `--wrapped`;
`test_correctness_split.out`):

| Rows | setup accuracy | oracle accuracy | rows right |
|---|---|---|---|
| S0h task card → pytest | 33% | 69% (25/36) | 5/30 |
| S1 template → pytest | 31% | **90%** (36/40) | 3/30 |
| S2 template → IL → pytest | 31% | 58% (14/24) | 1/30 |
| C1 paragraph → own pytest (3 seeds) | 10-16% | **88-95%** | 1-3/30 |
| C3 template → IL (3 seeds) | 38-41% | 42-50% | 1-2/30 |
| C3k (3 seeds) | 38-41% | 34-43% | 1/30 |

**What this shows.** When a model-written pytest test runs at all, its expected value is right about
90% of the time. The model can largely predict the oracle; **setup is the bottleneck**: 60-90% of
tests crash before their check, partly from the `Solution` artefact.

IL improves setup somewhat (about 40% vs 10-16% for C1) but makes the oracle much worse (34-58%).

Caveat: few tests reach their check (15-40 per file), and they are probably the easier ones, so the
90% is an upper estimate. The next runs on the unwrapped modules give the clean numbers.

### Q1 test generation (strict Pass@1, call contract on)

| Arm | Pass@1 /30 | Notes |
|---|---|---|
| S0h (task card → pytest) | 5 | |
| S1 (template spec → pytest) | 3 | 6 rows hit the token cap |
| S2 (template spec → IL → compiled pytest) | 1 | 16/30 valid IL, 17 hit the 16384 token cap |

These arms do not use the sandbox during generation; scoring ran on the Mac, so they are valid.

## Observations

- **The 1.7B model thinks a lot.** A single-shot answer needs a median of about 8-11k generated
  tokens. 2-8 of 30 single-shot rows hit the 16384 cap per run (C0 7, C2k s1 8). IL arms need a
  median of about 43-47k tokens over about 3.7 calls.
- **IL is the weak link.** Only 11-17 of 30 IL documents are valid after one validator repair round
  (C3k s1: 11/30). For test generation, S2 hits the token cap on 17/30.
- **The contract line adds length, not correctness.** k arms generate about 1-2k more tokens per row;
  no consistent change in solved count.
- **Seed noise is about ±3-4 tasks out of 30** (C3k ranged 16 → 9; C2 14 → 10). One run of 30 cannot
  show anything below about 25 points; the first run's C3k "+13%" was such noise.
- **Solved by at least one of 3 seeds:** C0 14, C0k 15, C2 16, C2k 16, C3k(invalid) 17 of 30. About half
  the tasks are never solved by any arm or seed: a ceiling of this model, not of the prompt format.
- **Harness lesson:** never rely on PATH inside the sandbox; check `loop_passed` counts before trusting
  a fix-loop arm. A loop arm with 0 passes is a red flag.
- **Measurement lesson:** a `pgrep -f <script>` wait loop matches its own command line and never ends;
  wait on the PID or an output file instead.
- **Ops lesson:** before using the Mac GPU, check all heavy processes; the user's media pipeline was
  running. Vast instance: `/workspace` is not persistent; pull everything before destroying.

## Conclusions so far

1. **H1 (template vs paragraph): not supported** at the size that matters. +4%, p=0.52.
2. **H2 (contracts without IL): not supported.** +3% with a paragraph, −4% with a template.
3. **H5 (IL for test generation): rejected for this model.** The split measurement shows why: IL
   helps setup a little but hurts the oracle (34-58% vs about 90% for plain pytest). S2 1/30 vs S1 3/30 vs S0h 5/30; IL makes
   it worse, mainly through invalid IL and token-cap hits.
4. **H3/H4 (fix against tests): not supported.** With working loops, C1 +3% vs C0, C3 −3% vs C2,
   C3k +4% vs C2k. The tests the 1.7B model writes, directly or through IL, are wrong about 93% of the
   time: even the reference fails them.
5. For this 1.7B model, the input format and the pipeline (paragraph, template, contract, IL, fix
   loop) move correctness by a few points at most: every valid arm sits at 36-40% pooled.
6. **The working lever is correct tests.** When the loop tests are right, 12/13 rows are solved. The
   question becomes who writes correct tests or specs, not how the code is generated.

## Next ideas (not decided)

- **Upper-bound check: the fix loop with correct tests.** Use human- or oracle-written IL
  (`oracle_il/`, 13 tasks, 13/13 strict on the reference) or the hidden tests' own style as loop
  tests. If the solve rate jumps to the 20-30 point range, the pipeline is right and the work is
  "spec → correct tests": a bigger model, a human check of the IL, or IL from the spec examples only.

- Same arms with a stronger 7-8B model: if the method works there, step down in size.
- Higher token cap or a no-reasoning mode, to separate "can't" from "ran out of tokens".
- More hidden tests (beyond the 30 smoke tasks) for a bigger sample; at n=30 per run only very large
  effects show up.
- A smaller, more learnable IL (fewer tags), since IL validity is the bottleneck.

## Files

- `experiments/vast_2026-12-28/*.jsonl` — every generated row (prompt tokens, raw texts, reasoning,
  IL, loop tests, rounds). `*.verdicts.jsonl` — Q1 sandbox verdicts.
- `experiments/vast_2026-12-28/per_task.csv` — one line per (run, task): solved, reason, hidden pass
  fraction, IL validity, rounds, tokens, finish reason. `summary.txt` — per-run grader output.
- `experiments/vast_2026-12-28/grade_all.py` (writes the two files above), `pool_seeds.py` (pooled
  and paired numbers, first runs), `pool_seeds_fix.py` + `.out` (with the rerun arms),
  `loop_tests_vs_reference.py` + `.csv` (loop tests on the reference). Run both from the repo root with `PYTHONPATH=src`.
- `experiments/vast_2026-12-28/queue*.log`, `remote/` — run logs, queue scripts, vLLM log, setup.
