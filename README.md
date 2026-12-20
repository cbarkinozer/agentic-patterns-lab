# agentic-patterns-lab

A local lab for implementing and measuring **agentic design patterns** with LangGraph. The
current and only domain is **Python unit-test generation with small language models (SLMs)**.

This project follows up on the paper *"Tests that run but don't test"*. That paper showed
that SLM-generated tests often execute and pass but assert nothing meaningful. Here we ask
whether wrapping the same small models in agentic workflows (reflection, execution-feedback
repair, best-of-N, ReAct, …) produces tests that actually test. Everything runs on-device
(Mac Mini M4, MLX), so no source code leaves the machine.

> Working notes, decisions and the full experiment log live in
> [`AGENT_README.md`](AGENT_README.md). This file is the short human-facing overview.

## Setup

| | |
|---|---|
| **Benchmark** | TestContextBench-Py (from the paper): 300 real-world Python functions from GitHub, stratified by dependency level, 75 each. **L0** built-ins only, **L1** standard library, **L2** third-party packages, **L3** same-file/same-class references (hardest). |
| **Context tiers** | Every task is posed at three context levels. **A** = signature + docstring. **B** = A + same-file dependency stubs. **C** = B + explicit mock-hint comments. |
| **Working sample** | `smoke`: 30 tasks, stratified 8/8/7/7 across L0–L3, seed 42, × 3 tiers = **90 generations** per run. A lightweight subset for finding promising directions quickly. Winners are re-validated on the full 300 later. |
| **Models** | `gemma-4-e2b-it` and `lfm3-1.7b` (bf16, MLX). A frontier model (Claude Sonnet) is wired as an API backend for a final calibration run. |
| **Primary metric** | **Execution Pass@1**: the first generated test module runs and passes against the reference implementation in a sandbox. |
| **Quality metrics** | Focal-function line **coverage**, **mutation score** (share of injected bugs the test catches), **oracle/assertion strength** (STRONG / WEAK / NONE, from the paper's taxonomy), **test smells**. A priority-weighted **quality index** and a Pareto view vs. wall-clock are reported. Metrics are also reported on the **common subset** of tasks passed by every compared run, to control for survivorship. |
| **Fairness** | Every pattern starts from the *exact same* base prompt at round 0, so setting a pattern's loop/cap to 0 reproduces the single-shot baseline. Later-round prompts necessarily differ by architecture. Paired, per-task comparisons are used rather than raw rates alone. |

## Patterns

| ID | Pattern | What it does | Status |
|---|---|---|---|
| P00 | Single-Shot | One generation, no loop (baseline) | ✅ results |
| P01 | ReAct | Model decides when to call a `run_test` tool | ✅ results |
| P02 | Prompt Chaining | Plan first, then generate | ✅ results |
| P06 | Execution-Feedback Repair | Harness always runs the test and feeds failures back for repair (cap 2) | ✅ results |
| P09 | Best-of-N | N=3 independent draws; deterministic selector (passes > coverage) | ✅ results |
| P08 | Evaluator-Optimizer | Objective evaluator (sandbox + mutation) feeds missed bugs / coverage gaps back | ✅ gemma, 🔄 lfm3 |
| P05 | Builder-Verifier | Fresh-context verifier approves or requests fixes | 🧩 coded, queued |
| P04 | Reflection | Self-critique and refine, no external signal | 🧩 coded, queued |
| P16 | Retrieval (lexical: AST/import graph + BM25) | Fetch needed code before generation | 📝 planned |
| … | Routing, Reflexion, multi-agent (P03/P10–P13), hybrids | | 📝 later |

## Results so far (smoke, single seed: directional, not conclusive)

> ⚠️ **Validity caveat (found 2026-12-20).** Most passing tests never call the real function.
> The model invents its own wrapper class with a copy of the method and tests that copy, so the
> test passes vacuously. Every such pass kills 0 mutants; the tests that do run the real
> function kill ~53%. The second column below counts only passes that actually execute the
> function under test. Treat it as the more honest number. Counts are small, so read it as
> directional.

**Execution Pass@1** (90 generations each; in brackets: passes that actually execute the real function)

| Pattern | gemma-4-e2b-it | lfm3-1.7b |
|---|---|---|
| P00 Single-Shot | 21.1% [4.4%] | 27.8% [10.0%] |
| P02 Prompt Chaining | 4.4% [1.1%] | 12.2% [5.6%] |
| P01 ReAct | 32.2% [7.8%] | 43.3% [12.2%] |
| P01nt (ReAct prompt, loop off) | 33.3% [7.8%] | 34.4% [14.4%] |
| P06 Execution-Feedback Repair | 42.2% [6.7%] (cap 3) | **50.0%** [14.4%] (cap 2) |
| P09 Best-of-3 | **42.2%** [6.7%] | 46.7% [**16.7%**] |
| P08 Evaluator-Optimizer | 31.1% [2.2%] | running |

**Each model's best run, side by side** (P09 gemma vs P06 lfm3)

| | gemma + Best-of-3 | lfm3 + Repair |
|---|---|---|
| Pass@1 | 38/90 | **45/90** |
| Passing tests with a **STRONG** oracle | **34** | 30 |
| Passing tests with **no** assertion (NONE) | 4 | 10 |
| Mutation score on commonly-passed tasks | 12.6% | 12.1% |
| Coverage | 29.4% | 28.3% |
| Wall-clock / task | **212 s** | 765 s |
| Generated tokens / task | **~4.3K** | ~20.7K |
| Tier A / B / C passes | 15 / 15 / 8 | 14 / 14 / **17** |

## Key findings so far

- **Most "passing" tests don't test the real code (biggest finding so far).** 60–95% of passes,
  depending on run, never execute the function under test. The model wraps its own
  reimplementation in a made-up class and tests that. The earlier sandbox fix only caught
  top-level redefinitions. Counting only tests that run the real function:
  - Gains from the patterns shrink sharply: gemma goes from 4 to 6–7 real passes, lfm3 from
    9 to 13–15.
  - lfm3 is clearly ahead of gemma (gemma's mock classes are more self-consistent, so it was
    inflated more).
  - Real tests kill ~53% of mutants. The low mutation scores reported earlier were diluted by
    vacuous passes.
  - This is the paper's "tests that run but don't test" effect, in a stronger form than weak
    assertions. A sandbox fix plus a rescore is pending a decision; generations don't need
    rerunning.
- **The Evaluator-Optimizer (mutation feedback) backfired on gemma:** 31.1% vs 42.2% for
  repair and Best-of-N. Its "0 of 6 injected bugs caught" signal was correct (the tests were
  vacuous), but the model never realized it was testing its own copy. Asking it to "tighten
  assertions" broke 6 tests that had been passing.
- *The findings below were measured with raw Pass@1, so read them in light of the caveat above.*

- **Execution-grounded patterns help most.** Using real sandbox results roughly doubled
  Pass@1 on both models, with almost no regressions against single-shot. The best pattern
  differs by model:
  - gemma: **Best-of-N**. It ties repair on Pass@1, is cheaper, and produces stronger oracles.
  - lfm3: **Execution-Feedback Repair**.
- **Planning first hurt both models.** This is consistent with the paper.
- **A model-chosen tool loop (ReAct) helps only if the model actually uses the feedback.**
  - lfm3 does, and the loop adds real gains.
  - gemma almost never calls the tool; its gain came from the prompt alone.
  - Forcing the feedback beat leaving the choice to the model on both. "Agentic structure
    doesn't help SLMs" is therefore not supported as a general claim.
- **Repair vs. resampling depends on the context tier, the same way on both models.** On tiers
  A/B, Best-of-3 matches or slightly beats repair. On tier C (mock hints) repair wins every
  task where the two disagree (gemma 11 vs 8, lfm3 17 vs 11). This suggests the error message
  is useful when the model has mock hints to act on, while with less context a fresh draw works
  just as well. Overall: gemma ties (42.2% each), lfm3 repair edges ahead (50.0% vs 46.7%).
- **Pass@1 overstates quality.**
  - About a third of lfm3's passing tests have weak or no assertions ("run but don't test").
  - Counted by strong-oracle passes, gemma edges ahead (34 vs 30) at ~4× lower cost.
  - lfm3's genuine advantage is concentrated in tier C (mock hints).
- **Coverage is flat (27–29%) for every pattern and model.** Both models collapse at L2–L3
  dependency levels, so missing context, not orchestration, looks like the main remaining
  bottleneck.
- lfm3 is trained to reason at length. 8 of its repair-pattern generations hit the 16K output
  cap and produced no code, so its score is likely a slight underestimate.

## Roadmap

0. Decide on the vacuous-pass fix (score focal-exercising passes, and/or neutralize class-nested
   copies of the function) and rescore every run.
1. Finish the breadth map: P08, P05 and P04 on both models.
2. Design and test **custom patterns** from what works: a ReAct ∪ repair hybrid, routing by
   tier/model (e.g. Best-of-N on tiers A/B, repair on tier C), repair that rejects
   assertion-free tests, retrieval for L2–L3.
3. Maximize Pass@1; once it plateaus, target the other metrics one by one (coverage, mutation,
   assertion strength, smells).
4. Optimize efficiency last (tokens, wall-clock, model calls) and pick the best quality/cost
   structure.
5. Validate the winner across seeds and run it on the **full 300-task** benchmark.
6. Calibrate against a frontier LLM (Claude Sonnet) to see where SLMs stand.

## Running

Requires macOS on Apple Silicon and [uv](https://github.com/astral-sh/uv). The benchmark
JSONL path is set in `src/agentic_patterns_lab/domains/unit_test_generation/experiment_config.py`
(`DATASET_PATH`).

```bash
uv sync
uv run pytest                                   # unit tests (mock provider, no model needed)

# Run a pattern (resumable: re-running skips finished task/tier pairs)
APL_MODEL=gemma-4-e2b-it APL_SAMPLE=smoke \
  PYTHONPATH=src uv run python -m agentic_patterns_lab.patterns.best_of_n.run

# Score a run (re-executes in the sandbox, writes *.verdicts.jsonl)
PYTHONPATH=src uv run python -m agentic_patterns_lab.evaluation.score \
  experiments/p09_gemma-4-e2b-it_smoke.jsonl

# Compare runs (quality index, Pareto frontier, survivorship-controlled common subset)
PYTHONPATH=src uv run python -m agentic_patterns_lab.evaluation.compare \
  experiments/p00_gemma-4-e2b-it_smoke.verdicts.jsonl \
  experiments/p09_gemma-4-e2b-it_smoke.verdicts.jsonl
```

**Environment knobs**
- Common: `APL_MODEL`, `APL_SAMPLE` (`smoke` / `light` / `full`), `APL_SEED`, `APL_LABEL`.
- Per pattern: `APL_MAX_TOOL_CALLS` (P01), `APL_MAX_REPAIR_ROUNDS` (P06), `APL_BEST_OF_N` (P09),
  `APL_MAX_EVAL_ROUNDS` (P08), `APL_MAX_VERIFY_ROUNDS` (P05), `APL_MAX_REFLECT_ROUNDS` (P04).
- `scripts/sweep_2026-12-18.sh` is a resumable queue that runs and scores patterns
  sequentially.

`PYTHONPATH=src` is needed because of a local editable-install quirk (see `AGENT_README.md`).

## Layout

```text
src/agentic_patterns_lab/
  core/          schemas (tasks, model config, results)
  providers/     MLX (local), Anthropic (API), mock (tests)
  domains/unit_test_generation/   dataset loader, stratified sampling, model profiles
  patterns/      one folder per pattern: graph.py (LangGraph) + run.py (resumable runner)
  evaluation/    sandbox, scoring, mutation, oracle taxonomy, test smells, compare
configs/         smoke / light sample task IDs
experiments/     generations + per-row verdicts (*.jsonl)
scripts/         run queues
```
