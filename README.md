# agentic-patterns-lab

A local lab for implementing and measuring **agentic design patterns** with LangGraph. The
primary domain is **Python unit-test generation with small language models (SLMs)**.
An isolated [real-time game-control experiment](experiments/gga_clef_hybrid/README.md)
also tests an LLM supervisor, a fast CLEF player and dynamically maintained tools.

This project follows up on the paper *"Tests that run but don't test"*. That paper showed
that SLM-generated tests often execute and pass but assert nothing meaningful. Here we ask
whether wrapping the same small models in agentic workflows (reflection, execution-feedback
repair, best-of-N, ReAct, …) produces tests that actually test. Everything runs on-device
(Mac Mini M4, MLX), so its source code stays on the machine. An exception is the optional
frontier calibration run, which sends benchmark prompts to the Anthropic API. The separate
game-control experiment runs on Kaggle GPUs and has no measured competition improvement yet.

> Working notes, decisions and the full experiment log live in
> [`AGENT_README.md`](AGENT_README.md). This file is the short human-facing overview.

## Long-term direction

Our ultimate goal is to study **complex agent swarms and emerging collective behavior**:
collective intelligence, cooperation, coordination, groupthink, emergent hierarchy, resilience
to agent failure, communication overhead, knowledge propagation, and performance scaling.
We will vary topology, communication style, agent heterogeneity, social dynamics, organization,
adaptation, and resource allocation. The current pattern experiments provide building blocks
and measurement practice for this work.

Initially, a single resident SLM will serve multiple logical agents sequentially, with each
agent's own memory and context loaded for its turn. Model weights are reused; agent memories
remain separate and knowledge travels through the chosen communication channels. Concurrent
execution comes later. Sequential experiments can study collective interactions; parallel
speedup needs separate measurement once parallel execution is available.

## Setup

| | |
|---|---|
| **Benchmark** | TestContextBench-Py (from the paper): 300 real-world Python functions from GitHub, stratified by dependency level, 75 each. **L0** built-ins only, **L1** standard library, **L2** third-party packages, **L3** same-file/same-class references (hardest). |
| **Context tiers** | Every task is posed at three context levels. **A** = signature + docstring. **B** = A + same-file dependency stubs. **C** = B + explicit mock-hint comments. |
| **Working sample** | `smoke`: 30 tasks, stratified 8/8/7/7 across L0–L3, seed 42, × 3 tiers = **90 generations** per run. A lightweight subset for finding promising directions quickly. Winners are re-validated on the full 300 later. |
| **Models** | **`lfm3-1.7b`** (bf16, MLX) is the primary model since 2026-12-21: it beat `gemma-4-e2b-it` on every pattern in paired comparisons. gemma returns later to check whether the best patterns generalize across SLMs. A frontier model (**Claude Sonnet 5.5**, API, smoke sample) serves as a calibration point. It checks whether the harness itself caps scores. |
| **Primary metric** | **Execution Pass@1**: the first generated test module runs and passes against the reference implementation in a sandbox, **and actually executes the function under test**. Since 2026-12-20, a test that passes without running the real function counts as a failure. |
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
| P05 | Builder-Verifier | Fresh-context verifier approves or requests fixes | ✅ gemma (5.6%), 🔄 lfm3 |
| P04 | Reflection | Self-critique and refine, no external signal | 🧩 coded, queued |
| P16 | Retrieval (lexical: AST/import graph + BM25) | Fetch needed code before generation | 📝 planned |
| P22 | Agentic Workflow ([superpowers](https://github.com/obra/superpowers)-style) | Fixed workflow (plan → per task: implement → review → fix → final review) where every step is a fresh-context ReAct agent with `run_test` | 🧩 coded, not run |
| … | Routing, Reflexion, multi-agent (P03/P10–P13), hybrids | | 📝 later |

## Results so far (smoke, single seed: directional, not conclusive)

> ⚠️ **Scoring corrected on 2026-12-20; all runs rescored.** Most tests that used to count as
> "passing" never called the real function. The model writes its own wrapper class holding a
> copy of the method and tests that copy, so the test passes no matter what the real code does.
> We confirmed this directly: we replaced the real function body with `raise` and re-ran the
> tests. Every such test still passed. Every test that did run the real code failed.
> A pass now also requires the real function's body to execute; otherwise the verdict is
> `focal_not_executed`. The generated tests themselves were fine to keep; only the evaluation
> changed.

**Execution Pass@1** (90 generations each). Corrected numbers come first; the old lenient
number is in brackets.

| Pattern | gemma-4-e2b-it | lfm3-1.7b |
|---|---|---|
| P00 Single-Shot | 4.4% [21.1%] | 10.0% [27.8%] |
| P02 Prompt Chaining | 1.1% [4.4%] | 5.6% [12.2%] |
| P01 ReAct | **7.8%** [32.2%] | 12.2% [43.3%] |
| P01nt (ReAct prompt, loop off) | **7.8%** [33.3%] | 14.4% [34.4%] |
| P06 Execution-Feedback Repair | 6.7% [42.2%] (cap 3) | 14.4% [50.0%] (cap 2) |
| P09 Best-of-3 | 6.7% [42.2%] | **16.7%** [46.7%] |
| P08 Evaluator-Optimizer | 2.2% [31.1%] | stopped at 14/90 (dropped) |

**Frontier calibration (Claude Sonnet 5.5, same smoke sample, strict):** P00 12.2%, P00 +
call contract 13.3%, P06 repair **31.1%** (+18/−1 vs its P00). The frontier model is barely
above the small models without execution feedback. That points to benchmark/harness limits:
11 of 30 smoke tasks are methods that need object state the prompt never shows, and every
model scores 0 on them. See `AGENT_README.md` for the diagnosis.

**Paired against single-shot** (tasks a pattern gained / lost vs P00; exact McNemar p):

| Pattern | gemma | lfm3 |
|---|---|---|
| ReAct | +3 / −0 (p 0.25) | +7 / −5 (p 0.77) |
| ReAct prompt, loop off | +3 / −0 (p 0.25) | +8 / −4 (p 0.39) |
| Repair | +2 / −0 (p 0.50) | +5 / −1 (p 0.22) |
| Best-of-3 | +2 / −0 (p 0.50) | **+6 / −0 (p 0.03)** |
| Prompt Chaining | +1 / −4 | +1 / −5 |
| Evaluator-Optimizer | +1 / −3 | running |

Real tests are good tests. Corrected passes kill **35–85% of injected bugs** depending on the
run. The 6–20% reported before was diluted by vacuous passes. Coverage (27–30%) is measured
over all generations, passing or not, so the correction leaves it unchanged.

## Key findings so far

- **Most "passing" SLM tests don't test the real code.**
  - 60–95% of old passes, depending on the run, never executed the function under test. The
    model wraps its own reimplementation in a made-up class and tests that.
  - This is the paper's "tests that run but don't test" effect, in a stronger form than weak
    assertions: the test doesn't even run the code.
  - It also explains why coverage was flat and mutation scores were low.
- **The corrected numbers are small, so most pattern differences are not significant yet.**
  - gemma writes a real test on only **7 distinct tasks** out of 90, across all 7 patterns
    combined. lfm3 does so on 20.
  - The only difference that passes p < 0.05 is lfm3 Best-of-3 vs single-shot, and only
    without multiple-comparison correction.
  - To separate the patterns we need the 100-task light sample or the full 300.
- **Directionally, what still holds:**
  - lfm3 is clearly ahead of gemma, about 2× on every pattern. The old "tie" came from gemma
    writing more self-consistent fake classes.
  - Execution-grounded patterns (Best-of-3, Repair, ReAct) help modestly on lfm3. On gemma the
    gain is +2–3 tasks.
  - Prompt Chaining (plan first) hurts both models, consistent with the paper.
  - The Evaluator-Optimizer backfired on gemma. Its "0 of 6 injected bugs caught" signal was
    correct, since the tests were vacuous, but the model didn't realize it was testing its own
    copy. "Tighten the assertions" broke tests that had been passing.
- **The bottleneck is "call the real function", not orchestration.** The models don't know how
  the function will be imported, so they invent a container for it. The obvious next
  experiments:
  - Feed back "your test never executed the real function", using coverage as the signal.
  - Make the base prompt explicit about how the function is importable. **Decided:** ready
    behind `APL_CALL_CONTRACT=1`, re-run of all patterns deferred (see Roadmap).
- lfm3 is trained to reason at length. Some of its generations hit the 16K output cap and
  produced no code, so its scores are likely slight underestimates.
- Findings from the lenient scoring (tier split between repair and resampling, oracle-strength
  comparisons) are in `AGENT_README.md`. They need re-checking under the corrected scoring
  before being trusted.

## Roadmap

0. ✅ Vacuous-pass fix applied; all runs rescored (2026-12-20).
   ✅ Harness fixes (2026-12-21): the sandbox now binds the right class method, and a test
   that imports a missing module gets an import error instead of a silent mock. Tasks that
   no test can pass went from 13 to 5. Those 5 are listed in `excluded_tasks.json`, and
   scores are reported with and without them. A per-test pass rate is reported as a
   secondary number.
1. Finish the breadth map on lfm3: P05, P04.
   - **Prompt call contract** ("call the real function, don't reimplement it") is ready
     behind `APL_CALL_CONTRACT=1` but is not used yet. All patterns will be re-run with it
     in one later batch. Until then we assume it shifts every pattern by about the same
     amount, so the current ranking holds. That re-run will test this assumption.
   - Strict scoring also rejects modules where nothing really passed (all
     `xfail`/`skip`, reason `no_real_pass`).
2. Design and test **custom patterns** from what works. First up: coverage-based "you never
   called the real function" feedback. Other candidates: a ReAct ∪ repair hybrid, routing by
   tier/model (e.g. Best-of-N on tiers A/B, repair on tier C), repair that rejects
   assertion-free tests, retrieval for L2–L3.
3. Maximize Pass@1; once it plateaus, target the other metrics one by one (coverage, mutation,
   assertion strength, smells).
4. Optimize efficiency last (tokens, wall-clock, model calls) and pick the best quality/cost
   structure.
5. Move from the 30-task smoke sample to the 100-task light sample sooner. Corrected pass
   counts are too small for the smoke sample to separate patterns. Then validate the winner
   across seeds and run it on the **full 300-task** benchmark.
6. **Frontier calibration (moved earlier, harness sanity check):** run Claude Sonnet 5.5 on the
   same smoke sample, with and without the call contract. A frontier model scoring only ~30%
   under strict scoring would point to a harness or prompt problem, not model size. A full
   per-pattern frontier sweep comes later.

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
  `APL_MAX_EVAL_ROUNDS` (P08), `APL_MAX_VERIFY_ROUNDS` (P05), `APL_MAX_REFLECT_ROUNDS` (P04),
  `APL_SDD_TASKS` / `APL_SDD_FIX_ROUNDS` / `APL_SDD_TOOL_CALLS` / `APL_SDD_REVIEW` /
  `APL_SDD_FINAL_REVIEW` (P22).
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
