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

## Architectural decisions made so far

- **Agentic pattern order:** Start with P00 (Single-step) vs P01 (Two-step/prompt chaining),
  the direct counterparts of the paper's two pipelines. Other patterns (reflection,
  execution-feedback repair, error-aware routing, ReAct, parallelization,
  evaluator-optimizer, orchestrator-workers, adaptive) will be added one at a time later,
  each as its own variable.
- **Context tier scope:** For the first experiment, use the full **A/B/C factorial**,
  as in the paper (300 tasks × 2 pipelines × 3 tiers = 1800 generations). We will change
  one variable at a time to isolate the effect of context enrichment across tiers.
- **Model:** Qwen3.5-4B, thinking mode on. Practical/recommended sampling parameters
  for coding/thinking tasks: `temperature=0.6, top_p=0.95, top_k=20, min_p=0.0,
  presence_penalty=0.0, repetition_penalty=1.0`. Context window and generation cap
  match the paper (16384 / 8192) — confirmed, not changing.
- **Inference backends (two, behind a backend-agnostic `InferenceProvider` interface):**
  - **llama.cpp — primary/default backend.** Matches the "runs on every device"
    philosophy (3090/4090/CPU/Mac, same binary logic). Already installed locally
    (`llama-server`, via Homebrew). Model: `bartowski/Qwen_Qwen3.5-4B-GGUF:Q8_0`
    (close fidelity to bf16, a realistic quantized-deployment scenario). `llama-server`
    is launched as a subprocess; TPS metrics (prompt_tps, predicted_tps) are read from
    the `/completion` endpoint's `timings` field.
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
- **Evaluation:** No mutation testing. **Pass@1** (and where feasible, the paper's three
  gates: Execution / Static-presence / Runtime Non-trivial) + assertion quality
  (trivial/weak/strong/unknown oracle taxonomy) + test smell presence + TPS + total task
  completion time. The harness is written from scratch, independent of the paper; we
  only reuse the dataset and the taxonomy definitions as reference.
- **Observability:** LangGraph + LangSmith will be used (API key not yet set, to be
  added when needed).
- **Dependency management:** `uv`.
- **Methodology:** Change one variable at a time, observe, form a hypothesis. No full
  factorial design overall (except context tier — that one is full from the start, as
  in the paper).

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
│   │   ├── mlx_provider.py          # (later, Task 2)
│   │   └── llamacpp_provider.py     # (later, Task 3)
│   ├── domains/unit_test_generation/
│   │   ├── dataset.py                # realworld-py-v2-tier-*.jsonl loader
│   │   ├── prompts/                  # (later) single-step / two-step templates
│   │   └── sandbox/                  # (later) subprocess pytest sandbox
│   ├── patterns/
│   │   ├── single_shot/              # (later) P00 (LangGraph)
│   │   └── prompt_chaining/          # (later) P01 (LangGraph)
│   └── evaluation/
│       ├── execution.py              # (later) pytest exit code, terminal status taxonomy
│       └── oracles.py                # (later) trivial/weak/strong/unknown classifier
├── configs/                          # (later) model + experiment config (YAML)
├── experiments/                      # (later) experiment outputs (gitignored)
└── tests/
    ├── test_schemas.py
    ├── test_mock_provider.py
    └── test_dataset.py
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
- [ ] Task 2: `MLXProvider` + first real model download (`mlx-community/Qwen3.5-4B-MLX-bf16`),
      end-to-end generate smoke test on a single task.
- [ ] Task 3: `LlamaCppProvider` (`llama-server` subprocess + `/completion` client).
- [ ] Task 4: P00 Single-step LangGraph graph + subprocess pytest sandbox + Execution
      Pass@1 measurement (one tier, small subset).
- [ ] Task 5: P01 Two-step (prompt chaining) graph, compare against P00 on the same subset.
- [ ] Task 6: Oracle taxonomy classifier (trivial/weak/strong/unknown) + Runtime
      Non-trivial Pass@1.
- [ ] Task 7: Full run — 300 tasks × 2 pipelines × 3 tiers, with LangSmith tracing.

Update this list after each task; update the decisions section above if decisions change.
