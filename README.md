# agentic-patterns-lab

A laboratory for implementing and measuring agentic AI design patterns (with LangGraph).
Initial and current sole focus: **Python unit test generation with SLMs**. Other domains later.

This file is a "note to self" kept so we can pick up where we left off even if the chat
history resets. Decisions live here; rationale and details live in the chat.

## Research context (external sources, outside this repo)

- Paper: `/Users/cbarkinozer/Downloads/tests-that-run-but-do-not-test-paper.tex`
- Prior study's repo (dataset + old pipeline, **we do not reuse its harness**):
  `/Users/cbarkinozer/Documents/GitHub/slm_test_generation`
- Benchmark (TestContextBench-Py, 300 tasks, L0-L3 evenly split 75 each):
  `slm_test_generation/TestEval/data/realworld-py-v2-tier-{A,B,C}.jsonl`
  (each line: `focal_function`, `signature`, `docstring`, `context_card.{A,B,C}`,
  `python_solution` = reference module, `dependency_level`, `source_file`, etc.)
  `realworld-py-v2.jsonl` is the tier-less base record; `-tier-A/B/C.jsonl` are the
  same 300 tasks expanded with the three context levels.
- TestEval (control set, 210 LeetCode tasks): `slm_test_generation/TestEval/data/leetcode-py.jsonl`
  (not used for now, may serve as a comparison set later)

## Project framing: applied, not purely academic

We're not trying to reproduce the paper's numbers exactly -- we're using its dataset and
methodology as a credible starting point to **build and iterate fast**: pick a baseline
(model + pattern + sample), get a base score, then change **one variable at a time**
(model, pattern, sampling params, context tier, ...) and see what moves accuracy/efficiency
and why. Rough, directionally-useful results now beat precise results too slow to get.
That's why we moved to a smaller/faster model (LFM3-1.7B) and a small balanced sample
(30 tasks) instead of insisting on the paper's exact 5-model cohort and full 300-task set.

## Architectural decisions made so far

- **Agentic pattern order / numbering (2026-12-14, supersedes the old P01="two-step"
  numbering):** adopted a fuller taxonomy synthesized from Anthropic's "Building
  Effective Agents", a CS Dojo/Google orchestration talk, and our own Gemma 4 agent
  competition findings (61 experiments / 12 LoRA adapters: no architecture reliably
  beat a plain budget-aware single agent baseline there -- add complexity only when it
  addresses a measured bottleneck). P00 (Single-Shot, done) keeps its number; the old
  "P01 two-step" plan is renumbered **P02** since the new scheme reserves **P01 for
  ReAct/single-agent**. Full roadmap:
  - Phase 1 (core baselines): P00 Single-Shot (done), P01 ReAct/Single Agent, P02
    Prompt Chaining (the former "two-step" plan, next up -- Task 5).
  - Phase 2 (highest-value): P04 Reflection, P05 Builder-Verifier (fresh-context
    verifier, no inherited reasoning), P06 Execution-Feedback Repair (targets the
    paper's largest failure category directly), P09 Best-of-N (N=2-3 to start).
  - Phase 3 (behavioral quality): P08 Evaluator-Optimizer (targets the weak-assertion
    / fault-detection gap, not just execution), P14 Routing, P07 Reflexion.
  - Phase 4 (multi-agent): P03 Plan-and-Execute, P10 Parallelization, P11 Team of
    Reviewers, P12 Orchestrator-Workers.
  - Phase 5 (advanced, low priority on a local SLM budget): P13 Council of
    Models/Debate, P15 Adaptive Hybrid Agent (combine only what wins empirically --
    the eventual target, not a starting point).
  - Harness features (budget enforcement, loop/dup-call detection, structured
    outputs, checkpointing, tracing) are engineering capabilities shared across every
    architecture above, not architectures themselves -- keep that distinction clean.
  - First controlled experiment once Phase 2 patterns exist: E00 single-shot, E01
    ReAct, E02 reflection, E03 builder-verifier, E04 execution-repair, E05 best-of-3,
    same model/tasks/budget, before combining anything.
- **Context tier scope:** For the first experiment, use the full **A/B/C factorial**,
  as in the paper (300 tasks × 2 pipelines × 3 tiers = 1800 generations). We will change
  one variable at a time to isolate the effect of context enrichment across tiers.
- **Model:** Qwen3.5-4B, thinking mode on. Practical/recommended sampling parameters
  for coding/thinking tasks: `temperature=0.6, top_p=0.95, top_k=20, min_p=0.0,
  presence_penalty=0.0, repetition_penalty=1.15`. Context window / generation cap
  **started** at the paper's 16384 / 8192 but were raised to **32768 / 16384 on
  2026-12-15**: agentic/multi-step patterns (P01 ReAct, P02 chaining) legitimately
  need more output room, and LFM3 was already hitting the 8k cap at P00 (26/90 at
  finish=length). Comparability caveat: the completed **LFM3 (26/90) and Qwen (14/90)
  P00 baselines were run at the old 8k cap** and should be re-run at 16k before being
  compared one-to-one against any 16k run. The **Gemma P00 and P02 runs hit the cap
  0/90 times**, so they are unaffected and stay directly comparable across the change.
- **repetition_penalty=1.15, not 1.0 (deliberate, paper-aligned fix):** at the default
  1.0, the model burned its entire 8192-token cap narrating ("Thinking Process:...")
  without ever closing `</think>` (measured: 4618 tokens, 414s, no finished test). The
  paper hit the same symptom in pilot runs and fixed it with exactly this value: "We
  applied a repetition penalty of 1.15 to suppress the degenerate looping observed in
  pilot runs, in which several checkpoints emitted unbounded repetitions of a single
  test function until the generation cap was reached." Re-tested at 1.15 with the
  paper's original 8192 cap and **no custom prompt change** — model closed `</think>`
  and produced a complete, varied test suite in 6771 tokens (594s). Adopted as the new
  default in `ModelConfig`; no prompt-level "budget awareness" hack needed.
- **Inference backends (two, behind a backend-agnostic `InferenceProvider` interface):**
  - **llama.cpp — primary/default backend.** Matches the "runs on every device"
    philosophy (3090/4090/CPU/Mac, same binary logic). Already installed locally
    (`llama-server`, via Homebrew). Model: `bartowski/Qwen_Qwen3.5-4B-GGUF:Q8_0`
    (near-lossless vs bf16). **Q4_K_M rejected** as the production quant even though
    it's faster: lower accuracy would confound pattern-effect measurements and adds an
    extra deviation on top of the hardware mismatch already present vs. the paper's
    single-24GB-GPU bf16 setup (Q4 remains fine as an ad-hoc 15-min speed probe only).
    Always launch with `--no-mmproj --ctx-size 16384 --parallel 1` — the defaults
    otherwise auto-load an unneeded vision tower and size 4 parallel slots for the
    model's full 262144-token training context, which caused a Metal OOM crash when
    running alongside MLX during ad-hoc testing. Never run both backends loaded at once.
    `llama-server` is launched as a subprocess; TPS metrics (prompt_tps, predicted_tps)
    are read from the `/completion` endpoint's `timings` field.
  - **MLX — fast/first-run backend.** Fastest on Apple Silicon, via the `mlx-lm`
    Python API directly. Model: `mlx-community/Qwen3.5-4B-MLX-bf16` (full bf16).
    `mlx_lm.stream_generate` already returns `prompt_tps`, `generation_tps`,
    `peak_memory` — no extra instrumentation needed.
  - Backend + precision + quant are **explicitly** recorded in every experiment's
    metadata; switching backends is never a silent difference, always a tracked
    experimental variable.
  - LM Studio is **not used**: its OpenAI-compatible API doesn't expose fine-grained
    metrics like token-level TPS or reasoning-token counts.
- **Sandbox:** Not Docker — a lightweight subprocess sandbox (resource limits + timeout).
  Sufficient isolation for this lab stage; migrating to Docker later remains an option.
  Built entirely from scratch in `evaluation/sandbox.py` (`run_generated_test`) -- no
  code or logic from the paper's own harness, only the dataset's `reference_module`
  field and the Execution Pass@1 definition. Key wrinkle it has to handle: every
  task's `reference_module` wraps the focal function in `class Solution:` (confirmed
  for all 300 tasks) while the context card shown to the model always presents it as a
  free function, so models guess different import styles (seen: `from my_module import
  func_name`, and no import at all). The sandbox resolves the real function dynamically
  at import time regardless of that structure, and neutralizes whatever import line the
  model wrote. Separately, L1-L3 `reference_module` source often has relative imports to
  sibling modules from the original repo that we don't have -- a last-resort import
  finder substitutes an opaque `MagicMock` for anything genuinely unresolvable. This is
  a **best-effort approximation**: correct when the focal function never actually touches
  the missing dependency at runtime (common -- often it was only imported for a type
  annotation), but a real, flagged limitation if the function's logic genuinely depends
  on that dependency's real behavior. `evaluation/score.py` runs the sandbox over a whole
  generations file and reports Execution Pass@1 overall, by tier, and by dependency level.
- **Fatal sandbox bug found and fixed (2026-12-15) -- `_neutralize_focal_redefinitions`:**
  97.8% of generations (checked on gemma-4-e2b-it's P00 and P02 runs) also write their own
  local reimplementation of the focal function ("assume this is imported" / "mock
  implementation for testing"), which, as a later binding in the same module namespace,
  silently **shadowed** the sandbox-injected `from _reference import {func_name}` line --
  so most "passes" were grading the model's own guessed stand-in against itself, not the
  real reference code. Confirmed directly: a test redefining `add` as subtraction and
  asserting against that wrong def reported `passed: True` before the fix. Fixed by an
  AST pass that renames any top-level `def {func_name}`/`async def {func_name}` in the
  generated test module before injecting the real import, so the real reference always
  wins regardless of what the model wrote. Re-scoring (not re-generating -- the fix only
  changes how execution happens, not what was generated) materially changed every number
  reported so far:
  | Run | Execution Pass@1 (before fix) | Execution Pass@1 (after fix) |
  |---|---|---|
  | P00 LFM3-1.7B | 22.2% | 21.1% |
  | P00 Qwen3.5-4B | 15.6% | 16.7% |
  | P00 gemma-4-e2b-it | 38.9% | **26.7%** |
  | P02 gemma-4-e2b-it | 11.1% | **4.4%** |

  Ranking among the 3 P00 models is unchanged (gemma-4-e2b-it still wins), and the P02
  regression finding still holds (now even starker: 26.7% -> 4.4%) -- but the absolute
  numbers for gemma specifically were significantly inflated before the fix, since it
  tends to write especially thorough (and thus more often self-consistent) local mocks.
  Treat every Execution Pass@1 number reported in this repo as suspect unless it postdates
  this fix; all four completed runs were re-scored against the corrected sandbox.
- **Evaluation:** **Execution Pass@1** (did the generated test run and pass against the
  real reference module) plus two static-only quality signals ported from this project's
  own paper -- same author's prior work, not the paper's execution harness --
  `evaluation/oracle_taxonomy.py` and `evaluation/test_smells.py` (both single-AST-pass, no
  extra subprocess runs). Focal-function **line coverage** (via pytest-cov, single pass) and
  bounded **mutation testing** (`evaluation/mutation.py`, from scratch -- not cosmic-ray --
  bounded to already-passing generations with a per-function mutant cap) were since added;
  the one paper signal still dropped is runtime instrumentation of which oracle sites
  actually executed. `oracle_taxonomy.classify_oracles` statically classifies every
  assertion/oracle site as TRIVIAL/WEAK/STRONG/UNKNOWN; `best_oracle_class` picks the best
  per test, assuming every found site executes (exact for straight-line tests, optimistic
  for ones in untaken branches -- an accepted approximation, not hidden precision).
  `score.py` reports **Non-trivial Pass@1** (passed AND best oracle class is WEAK/STRONG)
  alongside plain Pass@1 -- this is the metric that actually answers "tests that run but
  do not test" for our own generations. `test_smells.analyze_test_code` detects the
  paper's 8 classic smells (assertion roulette, eager test, mystery guest, magic number,
  obscure test, general fixture, conditional test logic, fragile test) plus unknown_test/
  trivial_assertion/duplicated_setup, reported as prevalence over parseable generations.
- **Comparing runs (`evaluation/compare.py`):** quality and cost are kept as separate
  currencies. A single **quality index** aggregates the five quality axes by *rank*, not by
  a weighted sum of raw values (they live on unrelated scales -- %, counts, ordinal -- so
  averaging raw values would smuggle in a normalization). The ranks are combined with
  priority weights that encode only the stated *importance order* (pass@1 > coverage >
  mutation score > assertion strength > low smells, as descending integers 5..1) -- not
  fitted to any data, since there is none to tune on. Mutation and coverage are
  **micro-averaged** (pool killed/total across tasks), never a mean of per-task percentages,
  so a lucky 1-killed-of-1 task doesn't count as much as a 20-of-20 one; every
  conditional-on-pass metric prints the `n` it was computed over. **Speed is deliberately
  excluded from the index** ("10x slower for 1% better" is a magnitude argument, and ranks
  discard magnitudes) and shown as its own axis -- raw decode TPS plus mean wall-clock
  seconds per task (the per-task total across every node, so it captures a pattern's
  call-count cost) -- with runs flagged by whether they sit on the quality-vs-cost Pareto
  frontier.
- **Observability:** LangGraph is wired in now -- P00 is a one-node graph
  (`patterns/single_shot/graph.py`, `build_single_shot_graph`), deliberately minimal
  (same computation as calling the provider directly; the graph is what future patterns
  diff against). **Tracing: self-hosted Langfuse, not LangSmith** -- LangSmith only
  self-hosts as a paid Enterprise add-on (needs a license key, runs on Kubernetes); no
  free/open-source path. Langfuse is MIT-licensed and self-hosts for free via Docker
  Compose, with a native LangGraph/LangChain `CallbackHandler`, so it matches the
  project's local-first approach. Setup lives in `langfuse/` (gitignored -- the official
  `docker-compose.yml` plus a generated `.env` with real secrets and the
  `LANGFUSE_INIT_*` headless-init vars, so `docker compose up -d` creates the org/
  project/API keys automatically, no manual UI signup). Start it with `open -a Docker`
  (if the daemon isn't running) then `cd langfuse && docker compose up -d`; UI at
  http://localhost:3000. Tracing is opt-in per run via env vars (`LANGFUSE_PUBLIC_KEY`,
  `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST`) -- `run.py`'s `_build_langfuse_callbacks()`
  no-ops if they're unset, so nothing breaks when Langfuse isn't running. Verified
  end-to-end by querying ClickHouse's `events_core` table directly for an ingested trace
  (the classic `/api/public/traces` read endpoint doesn't work in this deployment's v4
  "events only" mode -- traces go in and get queried via OpenTelemetry instead).
- **Dependency management:** `uv`.
- **Methodology:** Change one variable at a time, observe, form a hypothesis. No full
  factorial design overall (except context tier — that one is full from the start, as
  in the paper).
- **Model profiles (`domains/unit_test_generation/experiment_config.py`, `MODEL_PROFILES`,
  shared by every pattern's runner):** each entry pins a
  checkpoint + that model's own recommended sampling params together, selected via
  `APL_MODEL` env var, so model and sampling profile never get silently mixed.
  - `qwen3.5-4b`: `mlx-community/Qwen3.5-4B-MLX-bf16`, one of the paper's 5 cohort models
    (see sampling defaults above). Comparable to an actual paper table row.
  - `lfm3-1.7b`: `LiquidAI/LFM3-1.7B-MLX-bf16`, **not** one of the paper's 5 models --
    chosen for applied-AI iteration speed (smaller, ~2.5x faster tok/s than Qwen3.5-4B
    on this hardware). Its model card's "general (chat/tools/agents/coding)" profile:
    `temperature=0.1, top_k=50, top_p=1.0, repetition_penalty=1.1`. Results from this
    model are a new, methodology-comparable data point, not a reproduction of an existing
    paper number. Official `mlx-lm` doesn't support LFM3's architecture yet (open PR,
    `ml-explore/mlx-lm#2016`, unmerged) -- we install from the PR author's fork branch
    directly (`uv add "mlx-lm @ git+https://github.com/techwritescode/mlx-lm@add-lfm3"`).
    Revisit pinning to the official release once that PR merges.
  - `gemma-4-e2b-it`: `mlx-community/gemma-4-e2b-it-bf16`, 5.1B params -- the paper's
    actual best-scoring cohort model (32.74% Runtime Non-trivial Pass@1 on this dataset,
    beating qwen3.5-4b's 16.73% head-to-head across every pipeline/tier). Note: the
    paper's own cohort entry is labeled `gemma-4-E4B-it`, but E4B-it is 8B raw params --
    too big for the paper's own stated "≤5B" cohort constraint (a mistake on the paper's
    side); E2B-it (5.1B) is what actually fits, so that's what we run here. Standardized
    Gemma 4 family sampling config: `temperature=1.0, top_p=0.95, top_k=64`.
- **Running all 3 models on P00 before picking a winner:** rather than assuming
  the paper's model ranking transfers to this harness/sample, we ran LFM3-1.7B,
  Qwen3.5-4B, and Gemma-4-E2B-it through the identical P00 pipeline and smoke sample,
  and will select the best performer using Execution Pass@1 as the primary signal and
  Non-trivial Pass@1 / smell prevalence as the quality gate (not pass rate alone) before
  using that model for every pattern comparison from here on.
- **Task samples (`SAMPLES` dict, selected via `APL_SAMPLE` env var):** `full` (unfiltered
  300 tasks), `light` (`configs/light_sample_ids.json`, 100 tasks, 25/dependency-level,
  seed 42), `smoke` (`configs/smoke_sample_ids.json`, 30 tasks, ~7-8/level, seed 42).
  Built via `domains/unit_test_generation/sampling.py` (`stratified_sample`) --
  deterministic and balanced, not an arbitrary cut. `smoke` is the current default
  working set for fast applied-AI iteration.
- **Known environment quirk — `agentic_patterns_lab.pth` silently not processed:** on
  this machine, the editable-install `.pth` file in `.venv/lib/.../site-packages`
  reliably fails to get added to `sys.path` at interpreter startup for direct
  `uv run python -c`/`-m` invocations (root cause not found -- a byte-identical copy
  under any other filename works fine; `uv run pytest`'s own console-script entry point
  is unaffected). Workaround, needed for any ad-hoc script or `-m` module run:
  `PYTHONPATH="$(pwd)/src" uv run python -m ...`. Already applied everywhere in this repo.

## File structure (current; items marked "(later)" don't exist yet)

```text
agentic-patterns-lab/
├── pyproject.toml                  # managed with uv
├── README.md                       # this file
├── src/agentic_patterns_lab/
│   ├── core/
│   │   ├── schemas.py               # BenchmarkTask, ModelConfig, GenerationResult
│   │   ├── budget.py                # (later) call/token/time budget
│   │   └── telemetry.py             # (later) LangSmith integration
│   ├── providers/
│   │   ├── base.py                  # InferenceProvider interface
│   │   ├── mock.py                  # deterministic fake provider, for tests
│   │   ├── mlx_provider.py          # MLXProvider (done, Task 2)
│   │   └── llamacpp_provider.py     # (later, Task 3)
│   ├── domains/unit_test_generation/
│   │   ├── dataset.py                # realworld-py-v2-tier-*.jsonl loader
│   │   ├── sampling.py                # stratified_sample -- light/smoke subsets
│   │   └── experiment_config.py      # MODEL_PROFILES/SAMPLES/TIERS, shared by every pattern's run.py
│   ├── patterns/
│   │   ├── single_shot/
│   │   │   ├── graph.py               # P00 as a one-node LangGraph
│   │   │   └── run.py                 # resumable runner: model x sample x tiers
│   │   └── prompt_chaining/
│   │       ├── graph.py               # P02 as a two-node LangGraph (plan, then generate)
│   │       └── run.py                 # resumable runner, same schema as P00's
│   └── evaluation/
│       ├── sandbox.py                 # from-scratch subprocess pytest sandbox
│       ├── oracle_taxonomy.py         # static oracle-quality classifier (paper's taxonomy)
│       ├── test_smells.py             # 8-smell + 3 extra static detector (paper's taxonomy)
│       └── score.py                   # Execution Pass@1 + Non-trivial Pass@1 + smell prevalence
├── configs/
│   ├── light_sample_ids.json          # 100-task balanced subset, seed 42
│   └── smoke_sample_ids.json          # 30-task balanced subset, seed 42
├── experiments/                      # generation + scoring outputs (gitignored)
└── tests/
    ├── test_schemas.py
    ├── test_mock_provider.py
    ├── test_dataset.py
    ├── test_mlx_provider.py         # skipped until weights are downloaded
    └── test_single_shot_graph.py    # graph wiring, via MockProvider
```

## Known dataset caveat (read before touching the loader)

The TestContextBench-Py tier files (`realworld-py-v2-tier-{A,B,C}.jsonl`) each contain a
decoy `python_solution` field (a stub with `...` body, identical to that file's own
`context_card[tier].text`) alongside `python_solution_full`, which is the real reference
module. `dataset.py` always reads `python_solution_full` and raises if it's missing --
it will deliberately refuse to load the tier-less `realworld-py-v2.jsonl` base file,
whose `python_solution` differs from the repaired `python_solution_full` for 35/300
tasks. All three tier files are otherwise byte-identical except for the `tier` field
and that decoy, so it never matters which one you load from.

## Status / next step

- [x] Reviewed dataset and paper methodology, settled architectural decisions (this file).
- [x] Task 1: project scaffold (`uv init --package`), core Pydantic schemas
      (`BenchmarkTask`, `ModelConfig`, `GenerationResult`), `InferenceProvider` interface
      + `MockProvider`, TestContextBench-Py dataset loader (with the decoy-field caveat
      above), 8 passing unit tests (`uv run pytest`). No model download / LangGraph
      graph / sandbox yet.
- [x] Task 2: `MLXProvider` + first real model download (`mlx-community/Qwen3.5-4B-MLX-bf16`),
      end-to-end generate smoke test on a single task. Found and fixed the degenerate-
      narration bug via `repetition_penalty=1.15` (see decisions above); 2 passing tests.
- [ ] Task 3: `LlamaCppProvider` (`llama-server` subprocess + `/completion` client). Paused
      -- not needed while iterating on MLX locally.
- [x] Task 4 (in progress): P00 as a one-node LangGraph (`graph.py`) + from-scratch
      subprocess pytest sandbox (`evaluation/sandbox.py`) + Execution Pass@1 scorer
      (`evaluation/score.py`), verified against real generations (both a correct pass and
      a correct failure) plus a deliberate negative-control test. Added LFM3-1.7B as a
      second, non-paper-cohort model profile for fast iteration (see decisions above).
      Currently running the `smoke` sample (30 tasks x 3 tiers = 90 generations) on
      LFM3-1.7B to get the first base score -- base score pending until this completes.
- [x] Task 6: Static oracle taxonomy classifier (trivial/weak/strong/unknown, ported from
      the paper's `oracle_analysis.py`) + 8-smell detector (ported from the paper's
      `analyze_test_smells.py`) -- `evaluation/oracle_taxonomy.py`,
      `evaluation/test_smells.py`, wired into `score.py` as **Non-trivial Pass@1** +
      smell-prevalence report. No mutation testing, no runtime instrumentation (dropped
      per decision above -- static-only, one AST pass, no extra subprocess runs).
- [x] Task 7: Tracing -- self-hosted Langfuse (see Observability decision above),
      verified end-to-end against a real P00 generation via ClickHouse.
- [x] Task 5: P02 Two-step (prompt chaining) graph, run against the P00 winner
  (gemma-4-e2b-it, smoke sample). **Result: regression, not an improvement** --
  Execution Pass@1 11.1% (vs P00's 38.9%), Non-trivial Pass@1 5.6% (vs 31.1%),
  smell prevalence worse across the board. Consistent with the Gemma competition's
  prior finding that added reasoning/planning steps showed no reliable improvement --
  first concrete data point against "more planning helps" for this project. Contrary
  to the paper's reported two-step gain, so either this project's plan-then-generate
  framing differs meaningfully from the paper's per-target-line condition generation,
  or the effect doesn't transfer to a 5B model. Worth a closer look (e.g. does the
  plan step crowd out budget, or actively mislead step 2?) before building P01/P04+.
- [ ] Task 8: Full run — 300 tasks × 2 pipelines × 3 tiers (paper-cohort model), once the
      smoke-scale loop has produced enough one-variable-at-a-time hypotheses to be worth
      scaling up.

Update this list after each task; update the decisions section above if decisions change.
