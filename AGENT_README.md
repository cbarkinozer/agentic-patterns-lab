# agentic-patterns-lab

A laboratory for implementing and measuring agentic AI design patterns (with LangGraph).
Primary focus: **Python unit test generation with SLMs**. An isolated GGA supervisor–player
experiment is now archived under `experiments/gga_clef_hybrid/` (user request, 2026-12-28).

This is the AGENT working-notes file (the human-facing overview is README.md). It is a "note to self" kept so we can pick up where we left off even if the chat
history resets. Decisions live here; rationale and details live in the chat.

## Ultimate research goal (user, 2026-12-30)

Move toward **complex swarm systems**: study how collective behavior emerges from interacting
agents and how agent systems scale. Python test generation and the current pattern sweep are
initial experimental domains and building blocks toward this goal.

**Experimental dimensions:** agent count and network topology; communication style and protocols;
agent heterogeneity (roles, memories, capabilities, and eventually different models); social
dynamics; organizational structure; adaptation; and allocation of limited resources such as
inference, tokens, context, memory, time, and communication budgets.

**Behaviors and outcomes to measure:** collective intelligence; cooperation; coordination;
groupthink; emergent hierarchy; resilience to agent failure; communication overhead; knowledge
propagation; and performance scaling as agent count and resources change. Emergence is a research
question to test, not an assumed benefit. Distinguish structures that emerge from interaction
from roles or hierarchies imposed by the experiment.

**Initial execution model:** one resident SLM can serve many logical agents sequentially.
Each invocation receives the selected agent's own memory, identity/role, and permitted incoming
messages. Persist that agent's updated memory separately after its turn. Reuse model weights
without treating all agents as one shared conversation or giving them access to one another's
private memories. Shared knowledge must flow through the configured communication channels.
Agent heterogeneity can initially come from roles, memory, context, and tools even when every
agent uses the same underlying model.

True parallel agent inference is not currently available in this approach. Start by practicing
and measuring collective behavior with sequential scheduling; preserve a path to concurrent
execution later. Record scheduling and separate logical interaction rounds, model calls, tokens,
and message costs from actual wall-clock time. Sequential simulation can study interactions,
but does not demonstrate parallel speedup or reproduce all asynchronous timing effects.
Compare collective outcomes with single-agent controls under explicit resource budgets.

This goal guides future experiments. It does not replace or restart the currently authorized
pattern sweep. Do not reduce the long-term agenda to improving unit-test-generation scores.

## LESSONS FROM THE SPEC-FIRST PILOT (2026-12-28) — apply these in every later experiment

User: "write these down so they are not forgotten; we will use them in later experiments". The pilot is
closed. Full write-up: `experiments/spec_il_pilot/REPORT.md`; raw data:
`experiments/vast_2026-12-28/`. The work goes back to the agentic patterns.

**Findings (LFM3-1.7B, smoke 30, 3 seeds)**
1. Input format and pipeline do not move code correctness for this SLM. Paragraph, template,
   contract line, IL and fix loop all pool at 36-40% hidden-test solved: no 20-30 point effect.
2. **Test correctness has two parts; measure them separately.** Use `scripts/test_correctness.py`
   (sandbox `per_test=True`): **setup accuracy** (the test reaches its check) and **oracle
   accuracy** (the expected value is right when it does).
3. **The bottleneck is setup, not the oracle.** Plain pytest: oracle about 90% (S1 36/40, C1 88-95%)
   but setup only 10-33%. Caveat: few tests reach their check and they are likely the easy ones, so
   treat 90% as an upper estimate until a clean rerun.
4. **Each extra format the SLM must write costs accuracy.** IL improves setup (about 40%) but drops the
   oracle to 34-58%, and only about half the IL documents are valid. Principle: the model does only
   what only it can do (predict outputs, write code); construction, mocks, patches and format are
   done deterministically.
5. **A fix loop is only as good as its tests.** The model's loop tests failed on the reference about
   93% of the time, but rows with right tests were solved 12/13. Before trusting a loop arm, check its
   `loop_passed` count and run its tests on the reference.
6. **Likely reason execution-feedback patterns (P06, P09) beat single shot:** they repair setup
   errors. Check this with the setup/oracle split on the pattern rows.
7. **Seed noise is about ±3-4 tasks out of 30.** A single run of 30 hides anything under about 25
   points: use several seeds, pool, and pair (sign test).

**Harness and ops lessons**
- **Never rely on PATH inside the sandbox.** It now runs `sys.executable -m pytest`. On Vast, PATH
  had a system pytest and every in-loop test failed silently.
- **The benchmark's `class Solution` wrapper is a TestEval-harness artefact.** User: "forget Solution".
  - Spec-first code loads `load_tasks(unwrap_solution=True)`; real classes are in
    `original_owners.json` (smoke only; 96 method tasks are still unresolved).
  - Patterns P00-P22 still load the wrapped module (frozen comparability); moving them needs the
    user's call.
  - The sandbox prefers classes defined in the module over imported ones.
- **A `pgrep -f <script>` wait loop matches its own command line.** Wait on a PID or a file instead.
- **Before using the Mac GPU, check all heavy processes** (the user's media pipeline runs there).
  On Vast, `/workspace` is not persistent: pull everything first. Setup scripts are in
  `experiments/vast_2026-12-28/remote/`.
- **The thesis repo `slm_test_generation` is read-only for us.** Never change it without asking.

**Ideas left open**
- T1: the model writes only input → expected value lines; the harness builds the setup.
- The fix loop with oracle IL as the upper bound.
- A 7-8B model.

## CURRENT STATE (2026-12-21) — read this first; it overrides older entries below

- **LOCAL MONITOR (user, 2026-12-30).** Read-only dashboard at http://127.0.0.1:8790,
  auto-refresh 10 s, served by `src/agentic_patterns_lab/monitor.py`; static UI in
  `scripts/monitor/`. Start: `PYTHONPATH=src uv run python -m agentic_patterns_lab.monitor --port 8790`.
  Background log/PID: `experiments/logs/monitor.log` / `monitor.pid`. Port 8765 was occupied,
  so this instance uses 8790. Shows six runs, pipeline diagrams, saved counts, batch/workers,
  rough ETA, initial prompt reconstructed from frozen template/context, final generated tests,
  saved execution feedback and strict verdicts when available. Loop passes stay separate from
  strict scores. Does not claim per-call live telemetry; records appear after saving. ETA uses
  observed throughput for the running arm, historical durations/proxies for queued arms and
  excludes unmeasured scoring overhead. No thermal monitoring. Four monitor tests cover partial
  appends, strict-vs-loop counts, per-run ETA origin and explicit output-field selection.
  Root gate 4/4 passed; browser tested run/result selection, tabs, empty runs, 390px layout,
  no horizontal overflow or JavaScript errors. No experiment source or prompts changed.

- **PATTERN SWEEP RESUMED (user, 2026-12-30: "continue running").** IL pilot remains closed;
  no GGA work is part of this resume. `scripts/resume_2026-12-30.sh` uses the merged main
  checkout, preserving the existing pattern prompts and model settings. P06 contract ON,
  B=4, cap=2 resumes `p06ccb4` from 25/90 unique rows (65 remaining); P00/P09 contract B=4
  are already complete and are not regenerated. Then the old sequential contract-OFF queue:
  P05 from 59/90, P04, P06 cap-0, P00 seeds 1/2. Each run must reach exactly 90 unique rows
  with no duplicates before scoring and paired comparisons; otherwise the queue stops.
  Hypothesis: execution feedback improves setup accuracy beyond the explicit call contract;
  the same-engine P00/P09 comparisons test whether repair adds value over baseline/resampling.
  No new efficacy conclusion yet. Existing wrapped pattern inputs stay fixed for comparability.
  Log: `experiments/logs/resume_2026-12-30.log`; queue PID file alongside it; dedicated thermal
  guard log/PID `thermal_guard_2026-12-30.*`. User then requested removing thermal
  monitoring; this dedicated guard was stopped, leaving thermal handling to macOS.
  Other active browser-game processes were left running; no media/model inference process was found at preflight.
  Startup confirmed 25 existing rows and 5 workers over 65 remaining generations.
  Validation: shell syntax passes; root safety gate 4/4 passes (including pytest).

- **New domain: live game supervisor + fast player (user, 2026-12-28).** Separate experiment
  at `experiments/gga_clef_hybrid/`; its `AGENT_README.md` records hypotheses, architecture,
  evidence and handoff. Main model: Qwen3.8-Flash-Next, generates/maintains a function menu;
  CLEF-Flash: real-time visual choice head selects which function/input to use. Functions
  execute on latest pixels; bounded feedback enables code/parameter/instruction revision.
  This tests hierarchical control + dynamic tools + retrieval + execution feedback in a
  real-time domain; existing unit-test-generation prompts/source are unchanged. Ten skill
  primitives, 32 approach recipes, local tests and frozen private GPU experiment v2 are
  archived. Actual Qwen/CLEF co-residency verified (92,907/97,887 MiB occupied);
  gameplay pilot completed: five public/custom examples × three conditions, 30 s,
  seed 0, 20 FPS / 5 Hz. Results: prompt helped Pong/reversed controls; functions reduced
  lethal-edge Snake failures, but there is no uniform winner. Four plans failed grid/tool
  validation; function-enabled Pong median inference was 339.6 ms. See the experiment's
  `runs/co_resident_v2/RESULTS.md`. No official submission or reproduced 0.429. The user's
  priority is public/custom validation before spending a daily submission. Actual GGA
  model runs MUST use Kaggle/Colab: the Mac Mini GPU is occupied (user, 2026-12-28).
  **V3 follow-up now running:** private `cbarkinozer/gga-budget-aware-v3`, 30 matched
  episodes (45 s, seeds 0/1, five games, prompt/functions/budgeted arms), 20 FPS / 5 Hz,
  launch helpers off for every arm. New treatment: detailed unique contracts and actual
  parameter bounds for the coach, compact choices for CLEF, pixel guards, short function
  leases, measured scheduling budgets and remaining-time/event-aware supervision. Frozen
  artifact/config at `experiments/gga_clef_hybrid/runs/budgeted_v3/`; 50 local experiment
  tests + root gate pass. No official submission; real outcome pending.
  V3 attempt 1 timed out on checkpoint I/O before any game; attempt 2 is running,
  with duplicate model precaching removed and longer development-only load wait.
  Official rerun startup limit is unchanged. Frozen retry is under `version2/`.

- **Solution wrapper REMOVED + test correctness split (user, 2026-12-28: "the Solution structure was
  there to use TestEval's harness; remove it, we forget Solution"; "you can split the measurement in
  two").** Spec-first code and scorers use `load_tasks(unwrap_solution=True)` (functions module-level,
  methods in their real class from `domains/unit_test_generation/original_owners.json`, smoke only so
  far). Pattern runners P00-P22 still load the wrapped module so their frozen numbers stay comparable.
  Pilot files migrated by `scripts/remove_solution_wrapper.py`; hidden 30/30, oracle IL 13/13, splice
  30/30 re-verified. `scripts/test_correctness.py` splits **setup accuracy** (test reaches its check)
  and **oracle accuracy** (right expected value when it does). On the old rows: plain pytest oracle is
  about 90% (S1 36/40, C1 88-95%), setup only 10-33%; IL oracle 34-58%. The bottleneck is setup, not
  the oracle. Old code rows: regrade with the hidden tests as of 9c5b015. Next: rerun test-gen arms on
  the unwrapped modules for clean numbers, then attack setup.
- **SANDBOX PATH BUG on Vast -> fix-loop arms C1/C3/C3k INVALID, rerun DONE (2026-12-28).** The sandbox
  exec'd `pytest` via PATH; on Vast the unactivated venv left system `/usr/local/bin/pytest` first, so every
  in-loop test run failed with empty output (`loop_passed=True` 0/81 rows): the loop arms got 2 blind
  rewrites, not test feedback. Single-shot arms, Q1 arms and all hidden-test grading (done on the Mac) are
  valid. Fix: `sys.executable -m pytest` + regression test in `tests/test_sandbox.py`. Rerun labels
  `code<arm>fix[sN]`, 3 seeds, `/workspace/queue3.sh`. Full write-up: `experiments/spec_il_pilot/REPORT.md`.
  RERUN RESULT (pooled /90): C1 39%, C3 37%, C3k 40% vs C0 36%, C2 40%: no effect. Cause: the model's loop
  tests are wrong ~93% of the time (the reference fails them); rows with right tests were solved 12/13.
  Next candidate (not decided): fix loop with oracle/human IL as the upper bound.
- **Contract without IL + 3 seeds (user, 2026-12-28: "try paragraph/template + contract without IL").**
  New arms C0k / C2k = C0 / C2 single shot + only the CONTRACT_LINE (no IL, no tests). Seeds default, 1, 2
  (APL_SEED -> request seed), same Vast setup. Solved per seed, pooled /90: C0 12,10,10 = 36%; C0k 13,12,10
  = 39%; C2 12,14,10 = 40%; C2k 11,10,11 = 36%; C3k 16,13,9 = 42%. Paired over 90: C0k vs C0 +7/-4
  (p=0.55), C2k vs C2 +9/-13 (p=0.52), C3k vs C0 +11/-5 (+7%, p=0.21). The run-1 C3k +13% was seed luck
  (seed 2: 9/30). Verdict: no arm gives the 20-30% the user wants; all within ~36-42%. Grader:
  `experiments/vast_2026-12-28/pool_seeds.py` (run from repo root, PYTHONPATH=src).
- **Q3 + Q1 pilot result (Vast RTX 4090, vLLM 0.36, LFM3-1.7B bf16, smoke 30, 2026-12-28; rows in
  `experiments/vast_2026-12-28/`).** Code arms, hidden tests solved: C0 paragraph 12/30, C2 template 12/30,
  C1 paragraph+own tests 12/30, C3 template+IL+tests 11/30, C3k C3 + pre/post contracts 16/30 (vs C0 +4/-0,
  p=0.125). No 20-30% effect from template or IL; the only lift is the contract line, and only 17/30 IL
  files were valid. Test-gen arms (strict Pass@1): S0h 5/30, S1 3/30, S2 (IL) 1/30 (16 valid IL, 17 hit
  the token cap). Not comparable with the Mac MLX runs (different backend).
- **Q3 inputs done by me, run on the Mac (user, 2026-12-28: "if it's ready, run it").** Paragraphs:
  `scripts/render_paragraphs.py` (deterministic template -> prose, same facts). Hidden tests: 30
  `codegen_inputs/hidden/*.yaml` written by me from the reference code (other values than the spec
  examples, spec-stated interface only), all strict-pass on the reference; gaps in
  `codegen_inputs/NOTES.md`. IL additions for them: `$amock` (async methods), `"()"` key (calling the
  mock), case `vars:` + `{$var: n}` (shared objects), case `stdout:`, dependency `module:` (lazy imports,
  mirrors the sandbox's relative-import flattening), `self` in method satisfies; expressions now only
  ban dunder attributes. Mac was idle, so the arms run here on MLX lfm3-1.7b (comparable with the lab).
- **Q3 code-generation experiment built (user, 2026-12-28): the REAL research question.** User: goal is
  reliable/accurate SLM vibe coding in Python; does plain paragraph -> code (or TDD) improve when the
  request is template English -> IL -> unit tests -> code in a fixed format (contracts in docstrings)?
  Only big effects matter (20-30%, not 3-5%). Arms (`patterns/spec_first/codegen.py`, runner
  `run_codegen.py`, APL_CODE_ARM): C0 paragraph->code, C1 paragraph->own tests->code fixed against them,
  C2 template->code, C3 template->IL->compiled tests->code fixed against them (invalid IL after 1
  validator round -> C2-style single shot, il_valid=False), C3k = C3 + pre:/post: docstring contracts.
  Same information and same module skeleton (focal body replaced by `...`) in every arm. Grading:
  `scripts/score_codegen.py` splices the method into the real module and runs HIDDEN Spec IL tests
  (`codegen_inputs/hidden/`, to be written by the user's agent from the code, different values from
  the spec examples, only spec-stated interface) + paired sign test. Paragraph versions
  (`codegen_inputs/paragraphs/`) also come from the agent; its prompt: `codegen_inputs/PROMPT.md`.
  Splice validated: reference method round-trips AST-identical on 30/30 smoke tasks; oracle tests pass
  13/13 on spliced modules. Backend for free Colab (user: "not MLX; CUDA, else GGUF"):
  `providers/openai_compat_provider.py` (vLLM or llama-server, stdlib HTTP), profile `lfm3-1.7b-oai`
  (`LiquidAI/LFM3-1.7B`, transformers-format, open; GGUF repo has F16/Q8_0), `APL_DATASET_PATH`
  env override, mlx-lm marked darwin-only, notebook `colab/spec_il_codegen.ipynb` (generation on Colab
  straight to Drive, grading on the Mac). Colab numbers are NOT comparable with MLX runs.
- **Specs in, IL v0.1, oracle check 13/13 (2026-12-28).** User's agent wrote the 30 template specs
  (`spec_writing/specs/`, 131 examples it says it ran against the reference; its note
  `spec_writing/VERIFICATION.md`; its driver was in /tmp and is not kept). My checks: template structure,
  names and async flag OK on 30/30; flagged "copied" lines are interface values (messages, call
  arguments), one local variable name leaks (cmd_sync_receipt). Oracle S2 (I translated 13 specs to IL
  WITHOUT reading code, `experiments/spec_il_pilot/oracle_il/`, `scripts/score_oracle_il.py`): strict
  13/13, mutants 55/82. Needed IL v0.1: `$obj` (plain object, only listed attributes), `$new` (real
  object, e.g. io.BytesIO), `$instance` (passes isinstance), `$class` (stand-in class/exception for an
  uninstalled module, kwargs become attributes), `{"m()": {$raises: ...}}`, `raises: {type, args}`,
  `expect.match`, `$ref`/names resolve builtins and importable modules, patches create missing names
  and parents. Bug fixed: `satisfies` re-built the call arguments, so checks on a passed object looked
  at a copy; args are now bound once (`_il_args`). Int dict keys no longer crash. S2 prompt teaches the
  new tags. Spec gap seen: L3 specs don't say HOW a dependency is called (query chains), so tests
  must guess; a "dependency protocol" line may belong in the template.
- **Spec-first arms ready (2026-12-28, not yet run; waiting for specs).** `patterns/spec_first/`:
  `APL_SPEC_ARM` = S0h (tier-A card) | S1 (template spec) -> model writes tests, both with
  HARNESS_LINE (patch via `_reference.<name>`, instance = `<name>.__self__`; facts the S2 compiler
  knows, so S1 vs S2 is not harness trivia; tested in the sandbox) | S2 (template spec -> model
  writes Spec IL -> compiler; `APL_IL_REPAIRS=N` validator-feedback rounds, default 0 = single shot).
  Row `tier` = arm name (scorer and resume work unchanged); invalid IL -> text "" -> scored as fail;
  rows also keep il_text / il_valid / il_problems / consistency_problems / raw_texts. Default labels
  `specs0hcc`, `specs1cc`, `specs2cc[rN]`. Spec writer: user's own agent (Sonnet) runs
  `experiments/spec_il_pilot/spec_writing/PROMPT.md` over `inputs/` (git-ignored, from
  `scripts/export_spec_inputs.py`) into `specs/<task_id>.md`. Before running: check every spec
  follows the template and its examples agree with the reference code.
  Run: `APL_MODEL=lfm3-1.7b APL_SAMPLE=smoke APL_CALL_CONTRACT=1 APL_SPEC_ARM=S2 uv run python -m
  agentic_patterns_lab.patterns.spec_first.run`, then `evaluation.score` on the jsonl.
- **Spec IL v0 built (user, 2026-12-28: "IL is your design; first trial on our benchmark").**
  Research direction (user): controlled-English spec (a TEMPLATE) -> verifiable IL -> tests/contracts
  compiled DETERMINISTICALLY -> SLM writes code. Package `src/agentic_patterns_lab/spec_il/` (strict
  typing): `schema.py` (YAML IL + validator that lists every problem, usable as model feedback),
  `compile_pytest.py` (IL -> pytest + mock + Hypothesis, fitted to the sandbox), `consistency.py`
  (examples must satisfy properties, checked before any code exists). IL features: unit (function /
  method, owner class, optional construct, async), state and per-case state, dependencies (callable
  fake returns/raises/side_effect, or plain `value` for constants), cases (returns / returns_approx /
  raises / satisfies, call checks, state_after), properties (forall strategies, requires, ensures).
  Expressions = whitelisted Python subset (other backends translate the AST). Design rulings: YAML
  core with template-English and Gherkin as generated views; compiled tests never contain an import
  statement (the sandbox comments out import lines containing the focal name or "Solution") and all
  helpers are `_il_`-prefixed; classes reached via `sys.modules["_reference"]`. By construction the
  compiler can't produce focal_not_executed / invented imports / own copies. Validated: 20 unit tests
  through the real sandbox; 3 real smoke tasks with HAND-written IL (written from reference code, so
  not experiment data; `experiments/spec_il_pilot/hand_written/`) all strict-pass, mutants killed
  6/7, 4/7, 1/2. Harness check on the way: a do-nothing test binds the focal on 296/300 tasks (the 4
  others fail anyway), so the sandbox's method binding is not what blocks stateful tasks.
  **Benchmark caveat found:** tier-A docstrings are one-liners (15/300 have examples), not the clear
  spec the research assumes. Plan: a spec writer (proposed: Sonnet from the reference code, user
  spot-checks) produces template specs; arms on smoke, lfm3, contract ON, no reference feedback:
  S0 docstring -> tests (= p00cc 22/90), S1 template -> tests, S2 template -> IL -> compiler. S1 vs S2
  is the one-variable IL effect. Pending user approval: Sonnet spend for spec writing.
- **safe-fast-python gate adopted (user, 2026-12-28).** The skill (written this session; global
  copy in `~/.claude/skills/`, versioned copy in `.claude/skills/safe-fast-python/`) is installed
  in ratchet mode, with no source changes: `scripts/gate.py` + `scripts/check_dynamic.py`, config in
  pyproject. Baseline at adoption: basedpyright standard 87 errors in 17 files (baselined; strict
  would be 934 in src), ruff ~290 findings in 32 rules (ignore list marked "ratchet"), dynamic
  checker clean, 85 tests pass. Gate passes; a planted new type error fails it. ruff F821/B023 hits
  in `bench_batch.py` and `parallel.py` were checked and are false positives (lambda runs within
  the iteration). pytest now gets `pythonpath = ["src"]` from pyproject, so plain `uv run pytest`
  works without `PYTHONPATH=src`. Not done yet: ruff format (skipped), contract modules
  (candidates: `scripts/paired.py` sign test, sampling stratification, quality index), mutmut.
- **No worktrees (user, 2026-12-26).** The batch engine (branch `batch-engine`, worktree
  `../agentic-patterns-lab-batch`) is merged into main (17b8311); the worktree and branch are
  deleted. All code and the B=4 outputs (p00b4, p00ccb4, p09ccb4, p06ccb4 25/90) now live in
  this repo's `experiments/`. Batch runs go from here with `APL_BATCH=4`. `queue2`/`queue4`
  scripts still point at the old worktree path: historical only, do not re-launch them.
- **STOPPED by user (2026-12-26 ~19:20):** queue4 and p06ccb4 (P06 + contract, B=4) stopped
  at 25/90, all rows valid; the runner is resumable. Done in queue4: p01ntcc, p00ccb4, p09ccb4
  (best so far: 27/90). Not started: old section B (sequential, contract OFF). Re-launching
  queue4 as-is would also re-score the finished runs; resume only p06ccb4 + what follows.
  Thermal guard left running (it only acts on runners).
- **2026-12-26 results + queue3.** lfm3 **p00cc (P00 + call contract) = 22/90 vs P00 9/90, paired +15/-2,
  sign p=0.0023** (first significant result; survives a x6 correction). focal_not_executed 16 -> 0,
  import_error 15 -> 3. Clean batch bench (worktree): B1 27.8 tok/s, B2 2.01x, B4 3.83x (6.8 GB),
  B8 6.81x (10.3 GB). Batch validation p00b4 is COMPROMISED: the engine dies with
  `[metal::malloc] Resource limit (499000) exceeded` (Metal buffer COUNT, not bytes) after 20-40 rows,
  and a fresh BatchGenerator then fails at once (so the leak is process-level, not in the generator).
  87/90 rows: 7 vs 9, +2/-4, p 0.69; reasons shifted (focal_not_executed lost 11 / gained 2, p 0.022
  uncorrected; `mymodule` imports 13 -> 23). Engine effect vs run-to-run noise is unresolved, so batch
  runs are compared to a same-engine baseline (p00ccb4), not only to sequential runs.
  **Leak fixed (worktree, uncommitted):** mlx-lm batch caches update bookkeeping arrays every step that
  LFM3's decode graph never evaluates; an unevaluated chain keeps ~1 Metal buffer per step (~12/step at
  B=4). Greedy + no penalty leaks the same (not our sampler); sequential does not. Fix: evaluate every
  mx.array in the batch caches every 32 steps (`_eval_cache_state`), and gc the failed generator before
  rebuilding. Repro `scripts/leak_stress.py` (pre-allocates 470k buffers): old crash at step ~2350,
  fixed completes; staggered 6-worker test 18/18 at 488k pre-allocated. B=1 still token-identical to
  sequential (4/4 greedy + sampled), 85 tests pass.
  User (2026-12-26): use batching, re-run P09 and P06 with the contract, <=10 h each.
  `scripts/queue4_2026-12-26.sh` (log `experiments/logs/queue4_2026-12-26.log`; queue3 stopped before
  it started anything): p01ntcc (seq, gate) -> pair; then B=4 in the worktree (outputs in its
  experiments/): p00ccb4 -> p09ccb4 -> p06ccb4 (cap 2), each paired same-engine vs p00ccb4 and vs the
  sequential p00cc / p09 / p06; then old section B sequential (contract OFF). Timing fields of batch
  rows include queue time: not comparable to sequential efficiency numbers.
  Thermal guard restarted with GUARD_LOG=experiments/logs/thermal_guard.log (old log dir was gone).

The task log below is chronological and is kept as history. When an older entry contradicts
this block, this block wins.

- **Batch engine built, NOT adopted yet (user asked to optimize inference, 2026-12-25 night).**
  Code lives in git worktree `../agentic-patterns-lab-batch` (branch `batch-engine`, uncommitted)
  so the running queue never sees half-written code. Diagnosis first: decode is ~100% of wall
  time (prefill <=0.5%, so prompt/KV caching is worth nothing); batch-1 decode 27.5 tok/s is ~75%
  of the M4 weight-streaming roofline (3.2 GB bf16 weights, ~120 GB/s); runner used 3.6 GB of a
  17.8 GB GPU working set. LFM3 KV = 12 KB/token (6 full-attn layers; 5 sliding, 13 conv), so
  even batch 8 at a full 32k context fits. Pieces: `providers/mlx_batch_provider.py`
  (`mlx_lm.BatchGenerator` on one engine thread; same template/tokenization/EOS/max_tokens/
  finish_reason/token counting as MLXProvider; `KeyedSampler` gives each sequence its own key
  chain = exactly the draws of `mx.random.seed(seed)` + global draws, tested), shared runner
  loop `domains/unit_test_generation/parallel.py` (all 9 run.py moved onto it mechanically;
  APL_WORKERS=1 is the old loop), `APL_BATCH>1` in `build_provider`, and a sandbox fix:
  preexec_fn (unsafe with threads: child can deadlock pre-exec -> fake 120 s "timeout") replaced
  by an exec launcher applying the same rlimits; rescoring stored p00 with it reproduces 90/90
  verdict rows on every field. Equivalence: B=1 engine == sequential token for token (4 prompts,
  greedy and sampled, rep-penalty on/off). B=4: rows of one batch identical to each other; vs
  batch 1 logprobs differ by bf16 steps (0.125-0.25) only below the top token; total-variation
  distance of the temp-0.1/top-50 sampling distribution ~0 (max 5e-18) on every step; greedy
  divergences sit exactly on bf16 top-1/top-2 ties (margin 0.0). So the sampling distribution is
  unchanged; rows can diverge after a tie. Note: the sequential runs never shared rows either:
  P06 round 0 (same prompt, same seed as P00) matches P00's text in 0/21 rows, so the paired
  design does not rely on byte-identical generations. Speed (measured while the p00cc run
  shared the GPU): B=4 ~2.9-3.0x. Night queue `scripts/queue2_2026-12-25.sh` (log
  `experiments/logs/queue2_2026-12-25.log`): after p00cc -> score+pair p00cc -> clean benchmark
  B=1/2/4/8 -> validation run p00b4 (P00 seed 0, APL_BATCH=4, written to the worktree's
  experiments/) paired vs sequential p00 -> then queue_2026-12-25.sh unchanged (sequential).
  Adoption for the remaining queue is the USER's decision.
- **Call-contract probe RUNNING (user, 2026-12-25).** Instead of a full contract-ON re-run of
  every pattern, try `APL_CALL_CONTRACT=1` on the two cheapest patterns first: `p00cc` (P00,
  ~6.5 h) then `p01ntcc` (P01nt, ~5 h), each paired against its contract-OFF lfm3 run. Queue:
  `scripts/queue_2026-12-25.sh` (log `experiments/logs/queue_2026-12-25.log`; the in-flight
  p00cc runner's own output goes to `experiments/logs/cc_probe_2026-12-25.log`, from the first,
  replaced probe script). After the probe it runs the paused lfm3 sweep (P05 from 59/90 -> P04
  -> p06nr -> p00 seeds 1/2), same env as `sweep_lfm3_2026-12-21.sh`. New: a completeness
  gate (re-invoke each resumable run until 90 unique rows, 3 attempts, else log INCOMPLETE;
  the old scripts scored a short file silently when a generation raised) and
  `scripts/paired.py` (paired flips + exact sign test) after each run. The sweep had been
  resumed at 22:36 and was paused again at 22:45 for this; P05 stayed at 59/90, lines valid.
  **Pre-launch verification (2026-12-25):** (1) the running p00cc gets the contract: prompt
  70 -> 145 tokens on the same task (contract = 76 tokens); (2) mock-provider capture over all
  90 smoke generations, P00 and P01nt: OFF prompt == HEAD prompt byte for byte, ON == OFF plus
  exactly one contract sentence right after the first sentence, P01nt makes 1 call; (3) the
  contract's claim holds on all 30 smoke tasks: a test that only references the bare name
  (module level and inside a test class; bound-method check) imports and resolves on 30/30
  (no import_error; methods come back bound to an instance); no dunder names in smoke; 3 tasks
  are async (contract says nothing about await, same for OFF); (4) rescoring the stored p00
  lfm3 run with today's scorer reproduces 90/90 verdict rows exactly (9/90).
  **Correction, P09 significance:** on the post-fix verdicts lfm3 P09 vs P00 is +6/-1,
  sign p=0.125, not +6/-0 p=0.031 (that was pre-fix). No pattern is near significance now.
  **Correction:** the older claim "every pattern imports PROMPT_PREFIX, so the toggle reaches
  all of them" was FALSE for P01/P01nt (react) and P02 (prompt_chaining), and so for P22's
  sub-agents too. Fixed for react on 2026-12-25 (`react/graph.py` inserts
  `CALL_CONTRACT_LINE` after the first sentence; OFF is byte-identical, md5-checked). P02 still
  ignores the toggle. Per-pattern focal_not_executed on lfm3 (contract OFF): P00 16, P01nt 17,
  P06 31, P09 27. So the "ranking carries over" assumption is doubtful: the repair loop and
  the selector use lenient in-loop checks and push the model towards self-copies.
- **P22 Agentic Workflow added (user request 2026-12-23), coded + unit-tested, NOT run.**
  Source: obra/superpowers' subagent-driven-development. The control flow is a fixed
  workflow, but each step is a fresh-context ReAct agent (the P01 loop reused as a subgraph,
  same `run_test` tool), the way superpowers dispatches a Claude Code / OpenCode subagent per
  task and per review. Code: `patterns/agentic_workflow/`. Flow: planner (1 call, up to
  `APL_SDD_TASKS`=2 behaviours) -> per task: implementer agent (tier card + task brief +
  accepted tests) -> deterministic gate -> reviewer agent (has `run_test`, ends with
  `Verdict: APPROVED|ISSUES`) -> fresh fixer agent on issues (`APL_SDD_FIX_ROUNDS`=1, then
  the task is parked) -> final whole-module reviewer + one fix pass. Sub-agent tool cap
  `APL_SDD_TOOL_CALLS`=2. Rulings made while mapping superpowers to this domain:
  (1) brainstorming needs a human, so it is dropped; (2) the "verification before completion"
  step became a deterministic gate: a candidate replaces the accepted module only if it passes
  the in-loop (non-strict) sandbox, or if the accepted one does not pass either. This stops a
  later task from breaking an all-or-nothing module. (3) The final review fixes via a fresh
  implementer, not the reviewer itself, as in superpowers. Built-in control:
  `APL_SDD_TASKS=0 APL_SDD_REVIEW=0 APL_SDD_TOOL_CALLS=3` sends P01's exact prompt (tested).
  Round 0 is NOT the P00 prompt (planner comes first, like P02). P01's `build_react_graph`
  got an optional `system_prompt_header` argument; the default keeps P01 byte-identical.
  **Cost warning:** typically about 10-14 model calls per generation vs P01's ~3-4, so roughly
  3-4x P01 on lfm3 (P01 was 537 s/task): about 30 min/generation, ~1.5-2 days for the 90-item
  smoke run. Not queued; the sweep is still paused by the user. Hypothesis to test: given
  P02 (planning) regressed and P05 (model-judged review) was weak, the expected outcome at
  this capacity is no gain over P06/P09; a gain would mean tool-using reviewers beat
  tool-less ones.
- **Primary model (user decision 2026-12-21): lfm3-1.7b only.** Paired on identical 90
  generations (strict, pre-fix verdicts) lfm3 beats gemma on every pattern: P00 9 vs 4
  (+5/-0), P01 11 vs 7, P01nt 13 vs 7, P02 5 vs 1, P06 13 vs 6 (+7/-0, sign p=0.016), P09 15
  vs 6 (+9/-0, p=0.004). gemma's passes are stronger (mutation 61-86% vs 35-75%) but rare.
  From now on each pattern runs on lfm3 only. gemma comes back later for a generalization
  check on the best 2-3 patterns ("do SLMs in general behave like this"). The old sweep's
  gemma runs (P04, P06 cap2, p06nr, seed variance) were dropped; `scripts/sweep_lfm3_2026-12-21.sh`
  replaces the rest of `sweep_2026-12-18.sh`: P05 lfm3 (in flight) -> P04 -> p06nr -> p00 seeds 1/2.
- **PAUSED by user (2026-12-21, ~15:30):** lfm3 sweep + P05 lfm3 stopped cleanly at 59/90
  (all lines valid). Resume ONLY when the user says so:
  `nohup zsh scripts/sweep_lfm3_2026-12-21.sh >/dev/null 2>&1 &` (resumes P05 from 59, then
  P04 -> p06nr -> p00 seeds 1/2).
- **Harness fixes (2026-12-21, commit a70abba):** Solution-first resolver, name-mangled
  `__x` methods, relative imports named like stdlib/installed modules (`.types`) no longer hit
  the real module, mock fallback finder scoped to imports triggered by `_reference` (a test-side
  missing import is now a real `import_error`, not a silent MagicMock). Broken tasks 13 -> 5;
  the 5 left are dataset-side (SyntaxError, metaclass conflict, missing `regex`) and listed in
  `domains/unit_test_generation/excluded_tasks.json`; score.py reports Pass@1 with and without
  them. score.py also reports a secondary per-test pass rate (user: module-level all-pass stays
  the headline, devs expect the whole suite to pass). Call contract v2 is precise ("already a
  global name, call it directly, no import, no own class, omit self"); still default OFF.
  Runs started after this commit use the fixed harness in-loop too (P06-type feedback).
  **Rescore of all 20 smoke runs with the fixed harness:** 0 gains, 5 losses (qwen P00,
  Sonnet p00cc, lfm3 P02/P06/P09 each -1). Every loss is a test that imports or patches a
  module the MODEL INVENTED (`sharing`, `db`, `sdk_module`, `mysdk_client`; none appear in
  the reference). The old finder silently mocked them; in a real repo they would fail, so the
  losses are correct. The smoke sample contains none of the 5 excluded tasks. The two smoke
  tasks the resolver used to bind wrongly (`isfile`, `close`) now bind to Solution but still
  gain no pass. New strict smoke Pass@1: lfm3 P00 9, P01 11, P01nt 13, P02 4, P06 12, P09 14;
  Sonnet P00 11, p00cc 11, P06 28. Ranking unchanged. Secondary per-test pass rate: lfm3
  40-61% (P06 best), gemma 16-50%, Sonnet P00 62% / P06 81%. Many modules fail on 1-2 tests
  out of 5-15 (all-or-nothing scoring is harsh, but kept as the headline per user).
  Stateful-method tasks (87/300): explained to the user, decision pending (recommended: report
  as a separate unsolvable subset rather than adding class context).
- **Scoring:** strict. A pass must also execute the real focal function's body
  (`focal_not_executed`). Strict scoring also rejects modules where nothing really passed (all
  xfail/skip, `no_real_pass`). All smoke runs have been rescored. Every Pass@1 number and
  conclusion from before 2026-12-20 that used lenient scoring is SUPERSEDED. That includes the
  tier split between repair and resampling, oracle-strength comparisons and the lenient quality
  indices; re-derive them on strict verdicts before using them.
- **Strict Pass@1, smoke (/90), gemma / lfm3:**
  - P00: 4 / 9
  - P01: 7 / 11
  - P01nt: 7 / 13
  - P02: 1 / 5
  - P06: 6 (cap 3) / 13 (cap 2)
  - P09: 6 / 15
  - P08: 2 / running
  - Only signal near significance: lfm3 P09 vs P00, +6/−0 (p 0.031, uncorrected).
- **Main bottleneck:** the prompt has no call contract, so the model writes its own copy of the
  function and tests that copy. The fix exists behind `APL_CALL_CONTRACT=1` (default OFF). The
  user decided on a later re-run batch with it ON; until then we assume the ranking carries over.
  This assumption is untested.
- **Frontier calibration moved EARLIER (user, 2026-12-20).** It is now a sanity check of the
  harness, not a last step. Reasoning: if Claude Opus 5.5 also scores only ~30% under strict
  scoring, the harness or prompt is suspect, not model size. Profile: `claude-opus-5-5`
  (adaptive thinking, effort medium, no sampling params, no refusal fallback; APL_API_BUDGET_USD hard cap — user budget $5–20). Plan: P00 smoke
  with the call contract OFF and with it ON. Needs Anthropic credentials (none on this machine
  as of 2026-12-20). The Sonnet-5 profile was replaced.
- **Local models are bf16 MLX** (not 4-bit).
- **Calibration model changed to Claude Sonnet 5.5** (user, 2026-12-20: budget $5–20, smoke
  sample only, drop the clearly bad patterns). Plan in `scripts/sonnet_calibration.sh`:
  - p00, contract OFF (anomaly test), cap $3
  - p00cc, contract ON, cap $3
  - p06 repair cap 2, cap $3.5 (user loaded $10; p01nt dropped)
  Each run has its own hard cap via `APL_API_BUDGET_USD`. P09 is skipped (3× cost). P02, P08
  and the P01 loop are dropped as known-bad or no gain.
- **P08 lfm3 stopped at 14/90 (user: drop clearly bad patterns).** P08 was already 2/90 on
  gemma. The partial file is kept and the run is resumable.
- **SONNET 5.5 P00 = 11/90 (12.2%) strict: the anomaly the user predicted (2026-12-20).**
  The frontier model lands in SLM territory (lfm3 P00 9/90). Failure reasons: test_failed 63,
  focal_not_executed 10, import_error 4, no_real_pass 2. Cost $0.014 per generation (P00 total
  about $1.2). Diagnosis so far:
  (a) **Black-box spec.** Every context tier shows only signature + docstring + `...`; the
      function body is never shown. This is the paper's design too: its tier-A system prompt
      says "you are given only the function signature and docstring". Tests are therefore
      guesses about behavior, and real code often diverges from its docstring.
  (b) **Whole-module, all-or-nothing scoring.** The paper asks for ONE test function with ONE
      input. We ask for a whole pytest module, and Sonnet writes 15–30 tests, so a single
      wrong guess fails the module. Of the 63 test_failed modules: 32 have 0 passing tests,
      24 have <50%, and 7 have ≥80%.
  (c) **Leaky mock-import finder.** `_SandboxFallbackFinder` stays in `sys.meta_path` for the
      whole pytest process. Any import in the TEST of a module that doesn't exist (e.g.
      `importlib.import_module("sdk_control")`, `from mypkg import f`, `sklearn`) silently
      returns a MagicMock instead of raising. Defensive "import or fall back" code then binds
      the focal name to a MagicMock, and assertions fail with MagicMock values. 18 of the 63
      test_failed rebind the focal name; MagicMock appears in 30 failure tails.
  (d) **Harness-broken tasks.** The binding probe (scratchpad bindcheck.py) found 13/300 tasks
      where `_reference` does not yield the real focal callable: 2 bind the wrong class via the
      resolver's "first class with that attribute" rule (`isfile` → LocalFileSystem, `close` →
      BufferedIOBase), 1 is missing, and 10 crash on import (a local `types` module shadowing
      the stdlib, metaclass conflicts, regex mock KeyError, a nonlocal SyntaxError). Smoke has
      2 of them (rwt2_ddd85f02d9ee, rwt2_9f8cc7f24703). Fix: the resolver should prefer
      `Solution`, plus an excluded-task manifest.
  Implication: strict module Pass@1 mostly measures "did every guessed assertion match an
  unseen implementation", not test-writing skill. Candidate metric fixes (USER DECISION):
  - per-test pass rate;
  - "prune failing tests, then score the surviving suite" (a common practice in LLM test-gen
    tools) with coverage/mutation;
  - showing the body (white-box tier).
  p00cc (call contract ON) result pending.
  **p00cc (contract ON) = 12/90 (13.3%).** The contract cut focal_not_executed from 10 to 2,
  but the passes barely moved. Sonnet now searches for "the class exposing f" and
  `pytest.skip`s when it can't find one (no_real_pass rose from 2 to 7). The contract
  wording is too vague: it never says the name is already a bound global.
  (e) **ROOT CAUSE, stateful methods.** 11/30 smoke tasks (87/300 full) are methods whose
      card shows `def f(self, ...)` while the body uses `self.<attr>`. The card hides the
      class name, `__init__` and the attributes, so no model can build the needed state.
      **Every run scores 0/33 on these generations** (SLMs and Sonnet alike; 1/33 for p00cc).
      Excluding them and the 2 broken tasks (54 generations): Sonnet 11/54 (20%), lfm3 P00 9
      (17%), lfm3 P09 15 (28%), gemma P00 4 (7%). So even on well-posed tasks the frontier
      model is not ahead. The remaining gap is (a)+(b)+(c): black-box guessing,
      all-or-nothing scoring, leaky mocks.
  **Sonnet P06 (repair cap 2) = 28/90 (31.1%), paired vs Sonnet P00 +18/−1.** Stateful
  methods 4/33 (error messages leak attribute names); other tasks 24/54 (44%). Mutation score
  on passes is 55.8%. BUT focal_not_executed rose to 22: in-loop feedback uses LENIENT
  sandbox checks, so when Sonnet can't make real tests pass, it "repairs" by switching to a
  self-copy that passes in-loop. A strict in-loop check (the custom-pattern idea) would close
  this. Cost: P06 is about 2.5× P00 (repair rounds).
  Total Sonnet spend: about $7.6 of the user's $10 (P00 $1.2, p00cc $1.24, P06 $5.1).
  **Calibration conclusion:** a frontier model is NOT far above the SLMs at P00 (12% vs 10%).
  Execution feedback is where it separates (31% vs lfm3 P06 14%). The harness/benchmark
  ceiling is real. Open decisions for the user:
  - handle the stateful-method tasks (exclude them, or add class context);
  - make the call contract precise;
  - fix the leaky mock finder;
  - add a per-test or pruned-suite metric;
  - make the resolver prefer `Solution` and add an excluded-task manifest.
- **P05 Builder-Verifier gemma (strict, smoke):** 5/90 = 5.6% (P00 gemma 4/90). Reasons:
  test_failed 57, focal_not_executed 23, import_error 5. All 5 passes STRONG; mutation 65.6%
  (21/32). The fresh-context verifier barely moves gemma, and focal_not_executed is high:
  the verifier approves self-copies too, because it only sees the test, not execution.
- **Running:** P05 lfm3. Queued next: P04 both, P06 gemma cap 2, p06nr, variance runs.
- **Paper repo cross-check:** the paper's harness has the same shadowing hole (gemma-4-E4B
  133/248 self-copies). See the CROSS-CHECK section. Nothing in the paper repo was modified.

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
  - **Organizing principle for an SLM budget (2026-12-16):** prefer patterns that
    substitute a DETERMINISTIC signal (our sandbox pass/fail, coverage, mutation,
    deterministic retrieval) for the *model's own judgment* -- self-evaluation is the
    SLM's weakest faculty (what the weak-assertion / NONE-oracle result measures), and
    "reason/plan before generating" has already regressed (P02). This predicts the order:
    deterministic-signal patterns (P06, P16, P09-with-sandbox-selector, P08-objective)
    over self-judgment ones (P04 Reflection, P07 Reflexion -- run those as hypothesis-
    *confirming* baselines, not hopeful bets).
  - **Catalog additions from an external architecture review (2026-12-16), with
    SLM-suitability triage:**
    - **P16 Retrieval-Augmented Code Generation (RepoCoder, Zhang et al. 2023) -- ADD,
      high priority.** Attacks the thesis's measured failures (dependency hallucination,
      missing context) deterministically, no extra LLM call -- ideal shape for a weak SLM.
      Must be a *separate condition from ReAct*: automatic retrieval BEFORE generation vs
      model-directed retrieval DURING generation. Benchmark-specific framing: the A/B/C
      tiers already supply graded oracle context, so the sharp question is "can automatic
      retrieval approximate the oracle tier context?"
      **Retrieval design = LEXICAL-FIRST, no embeddings (decided 2026-12-16, backed by
      months of practitioner experience that semantic similarity on code underperforms
      even with a reranker and HyDE).** Code retrieval wants exact identifiers, not NL
      cosine similarity; HyDE additionally burns an LLM call to hallucinate a snippet that
      a weak SLM often gets wrong, polluting retrieval -- a bad fit for an SLM budget, and
      non-deterministic. Our task is mostly *symbol resolution* ("fetch what this focal
      function needs to be tested"), so tier the retriever: (1) exact **AST + import-graph
      resolution** of the symbols the focal code references (deterministic, no ranking);
      (2) **BM25 + grep** as the fuzzy fallback (usage examples, similar tested functions,
      whatever resolution misses); (3) embeddings / reranker / HyDE **not at all** unless a
      *measured* recall gap later demands it. Reframes the Gemma competition's "hybrid
      retrieval" win: the lexical half is load-bearing. Fits the deterministic-signal
      principle -- retrieval runs entirely outside the model (no LLM call, no GPU,
      reproducible).
    - **P17 ReWOO (Xu et al. 2023) -- add LATER / optional.** Plan-all-tool-calls-upfront;
      same "reason before generating" family as the regressed P02, and test-gen is
      essentially single-artifact, so it buys little here despite a generic "high" rating.
    - **P18 LLMCompiler (Kim et al. 2024) -- later / optional.** Parallel tool-call DAG;
      our per-task work has no obvious parallel DAG.
    - **P19 Swarm/Handoffs, P20 Mixture-of-Agents (Wang et al. 2024), P21 Tree-of-Thoughts
      (Yao et al. 2023), P22 LATS (Zhou et al. 2024) -- Phase 5 / optional.** All lean on
      heavy self-evaluation and/or many model calls -- the two things an SLM budget can
      least afford.
    - Dedup confirmed: Self-Refine=P04, objective Evaluator-Optimizer=P08, Error-Aware
      Routing=P14, Hierarchical Teams=P12 extension, Debate=P13. Self-Consistency = a P09
      variant ONLY if "selection" = our deterministic score (passes + best oracle), since
      majority-vote over test *files* is ill-defined.
  - **Revised near-term priority (post-P02-regression):** P06 Execution-Feedback Repair,
    P16 Retrieval, P09 Best-of-N (deterministic selector), P08 Evaluator-Optimizer
    (objective), P05 Builder-Verifier, then P04 Reflection / P14 Routing / P17 ReWOO.
  - **External corroboration -- Gemma-4 developer-agent Kaggle competition (synthesis
    reviewed 2026-12-16):** an independent body of evidence (61 experiments, 12 LoRA
    adapters with 0 reliably beating baseline, multiple participant reports) converges on
    our deterministic-signal principle: simple single-agent + strong base model + targeted
    retrieval + objective feedback + efficient termination beat orchestration complexity.
    Their "refined prompt 20%->12%" mirrors our P02 regression; "longer reasoning / more
    detailed prompts frequently ineffective; multi-agent / forced verification / graph
    retrieval no reliable gain" all match. Actionable transfers:
    - **Effect-size + variance bar (the most important one).** In that competition,
      *identical* configs varied ~3pp between submissions. On our 90-task benchmark 1 task
      = 1.11pp, so e.g. 26.7%->28.9% is just two tasks -- inside the noise. Therefore: no
      single-sample, few-point delta establishes a pattern win. Required going forward:
      (a) repeat the baseline to estimate variance, (b) **paired comparisons on identical
      tasks** (not just aggregate %), (c) a minimum meaningful effect size of several tasks.
      This is the external justification for seeding (see the seed decision) and for
      multi-seed pass@k on any headline number. Their "equal score, different tasks solved"
      also strengthens **P09 with a deterministic selector** (diverse runs aggregate gains
      even when no single config wins on average).
    - **Do NOT transfer their success criterion.** The competition rewarded "patch applies
      / submit any non-empty patch, ignore assertion failures." For our domain a meaningless
      passing test IS the failure we measure (weak/NONE oracle). Transfer principles, never
      that metric.
    - **Capacity-regime reality check.** Capacity dominated (31B 28.1% vs E4B 9.6-12.6% on
      their 167-task eval). Our models (gemma-4-e2b ~ E4B, lfm3-1.7b) sit in the weak band
      where 0/12 adapters beat baseline -- so a legitimate, publishable outcome here is
      "at this capacity no orchestration reliably helps; only context acquisition, execution
      feedback and termination move the needle." P00-best / P02-regressed is its opening
      evidence. (Also: their retrieval win was +recall, an *intermediate* metric -- score
      P16 on downstream pass@1/oracle, not retrieval recall.)
    - **Budget-fitting from trajectories (not fixed guesses).** They fit budgets to measured
      run behavior (e.g. "no source edit by tool-call 12 -> ~87% fail"); our adaptation is to
      record time-to-first-executable-artifact and termination reasons, then fit per-node /
      tool-call / wall-clock budgets to observed trajectories. Their specific numbers (28
      calls, 8 min, 240s timeout) are harness-specific -- transfer the method, not the values.
  - **Shared-harness checklist (engineering capabilities, cross-cutting -- NOT patterns;
    from the competition synthesis).** Have: per-node + workflow token budgets; immediate
    candidate persistence (resumable runners); exact model/prompt/config versioning (+seed).
    On the roadmap / to add: enforce wall-clock + tool-call + iteration limits; terminate on
    success criterion (fast exit); keep best *valid* candidate not latest; pin original task
    during any context compaction; detect repeated tool / reasoning loops; concise targeted
    tool outputs; record time-to-first-artifact + time-to-first-*executable*-artifact;
    record termination reasons + incomplete generations; repeat baselines for variance;
    paired comparisons on identical tasks.
  - **Future work (after all patterns are done) -- external "mature agent harness"
    reference, run as a *reference point*, NOT as one of our controlled patterns** (it
    changes many variables at once -- its own system prompt, tool suite, context
    management, loop control -- so a difference is not attributable to "the ReAct
    pattern" the way P01 is). Two candidate harnesses, and a decided split:
    - **OpenCode CLI -- ruled out for local SLMs.** Its system prompt + tool schemas
      alone overflow a small model's usable context before the task is even presented,
      so gemma/lfm3 can't drive it. It stays relevant only as a *frontier-model* ceiling
      reference (a different, also-useful experiment -- don't conflate with the SLM track).
    - **Pi / Pilav harness -- the viable SLM vehicle.** Super-lightweight, and already
      drives local models via LM Studio (see the Pilav project), so its prompt+tool
      footprint fits an SLM's context. This is the right harness for the
      minimal-scaffold -> mature-scaffold, *same local brain* comparison.
    Rules either way: (1) harvest the emitted test file and score it through our **same
    sandbox + scorer** so output quality stays apples-to-apples even though the process is
    uninstrumented (no per-node traces, rough wall-clock only, our seed won't apply);
    (2) **sandbox it for fairness** -- same information our tasks give the model, no peeking
    at the reference impl, no network. Belongs on an "external reference points" track
    alongside the frontier-model baseline, after the controlled Phase 1-2 patterns.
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

- **Survivorship bias in the conditional metrics (2026-12-15):** mutation / assertion /
  coverage are only measured where a generation passes (or is measurable), so each model
  is scored on its *own* passing set -- a different, differently-hard set of tasks. A
  stronger model passes more (and harder) tasks and so gets graded on a harder curve,
  which can make it look *worse* on a conditional metric precisely because it is better.
  Micro-averaging does not fix this (it only fixes small-denominator distortion within a
  run). `compare.py` now also reports every conditional metric on the **common subset of
  tasks every run passes** (`common_subset_metrics`). On the P00 smoke runs this flipped
  the reading: per-run, LFM3 "beat" gemma on mutation (22.7% vs 21.2%) and the quality
  index ranked gemma last on it; on the 6 shared tasks the two are **tied** (32.9% vs
  32.5%) and the coverage gap nearly vanishes -- both were survivorship artifacts. Only
  **assertion strength** survives the control (gemma 83.3% > LFM3 61.1% > qwen 38.9%),
  which -- with gemma's highest pass@1 and 3.3x speed -- makes gemma the real winner once
  survivorship is removed, not the index's nominal winner LFM3. Shared n is small (6), so
  this is directional. Takeaway: read the quality index with the common-subset block, not
  alone.
  Treat every Execution Pass@1 number reported in this repo as suspect unless it postdates
  this fix; all four completed runs were re-scored against the corrected sandbox.
- **Seeded decoding by default (2026-12-16), `ModelConfig.seed` None -> 0:** decoding is
  stochastic (temperature 0.6), and the seed was previously unset, so every run drew a
  fresh sample and no two runs were comparable. This surfaced concretely when the P00 8k
  -> 16k re-run moved gemma's pass@1 26.7% -> 21.1% *while never truncating at 16k* -- a
  change fully inside the re-sampling noise band, not attributable to the cap. Fix: seed
  defaults to 0 so a re-run reproduces exactly and any difference is attributable to the
  variable under test. Temperature is left at 0.6 (pinning the seed chooses which sample
  we draw; it does not switch to greedy, which would be a different confound and risks the
  repetition failure mode). Single-sample pass@1 therefore still has a noise band -- set
  `seed=None` for a fresh draw, or vary the seed (0,1,2,...) for multi-sample pass@k, which
  is the planned path for any *headline* (vs iteration) number. Corollary: the P00 8k/16k
  and P02 numbers predating this are single unseeded draws; only margins well outside the
  noise band (e.g. the P02-vs-P00 regression) are safe to assert.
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
├── README.md                       # human-facing overview
├── AGENT_README.md                 # this file (agent working notes)
├── AGENTS.md                       # standing instructions for coding agents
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
- [~] Task 9 (2026-12-16): budget/metrics/seed pass + standing-pair runs. Done:
  - **Standing model pair = gemma-4-e2b-it + lfm3-1.7b** going forward (two models to
    separate model-specific from general effects); qwen3.5-4b deprioritized (slowest,
    Pareto-dominated, still truncates 14/90 at 16k).
  - **P02 per-node budget fix** (plan step hard-capped at 1024 tokens, generate keeps full
    budget; both told their budget in-prompt). Re-ran **P02 LFM3 @16k: Execution Pass@1
    12.2% (11/90)**, only 2/90 truncations (~2.2%). Verdict: the fix *eliminated plan-
    starvation* (was the mechanism), but **P02 is still a regression vs P00** (lfm3 P00 =
    21.1%) -- so plan-then-generate genuinely hurts, it is not a budget artifact. P02 now
    regresses on BOTH models (gemma 4.4%, lfm3 12.2%) -> a *general* effect, not model-
    specific. Silver lining: when LFM3 P02 passes, oracle is STRONG 9/11 (plan may sharpen
    assertions on the survivors even as it sinks pass rate).
  - **P00 re-run @16k** (archived the stale 8k runs first): gemma 21.1% (19/90, zero
    truncations), lfm3 running. 16k did NOT help the pair -- gemma never truncates at 16k
    yet pass@1 is <= its 8k (26.7%); the apparent drop is within the re-sampling noise band
    (-> motivated the seed fix). So **8k was never the bottleneck for gemma/lfm3**; the cap
    only ever mattered for the verbose qwen.
  - **Evaluation redesign** (see decisions): micro-averaged mutation/coverage + ordinal
    quality index + speed on a Pareto axis + survivorship-controlled common-subset metrics.
    Survivorship control flipped a reading: LFM3's per-run mutation "win" over gemma
    (22.7 vs 21.2) vanished on shared tasks (32.9 vs 32.5, tied); only assertion strength
    survived the control (gemma 83.3% best).
  - **P01 ReAct gemma @16k, seed=0: Execution Pass@1 32.2% (29/90)** -- best gemma result,
    above P00 gemma (21.1%) and P00 lfm3 (27.8%). BUT the win is MISATTRIBUTED if read as
    agentic tool use. Mechanism, traced from the per-row join (tool_calls_used x passed):
    - **70/90 generations made ZERO tool calls** (said `Action: Final Answer` on turn 1), so
      their only diff from P00 is the ReAct *prompt* (forced `Thought:` + "check your test
      actually passes before finalizing"). Paired vs P00 on those 70 identical tasks:
      13 fail->pass, 2 pass->fail = **net +11 from the prompt alone**.
    - On the 20 tool-using tasks: pass rate 30% and **paired net -1** (1 fail->pass, 2
      pass->fail). The loop added nothing -- slightly negative. Of tasks that hit the loop
      cap (MAX_TOOL_CALLS=3), **8/8 FAILED** -> reaching the cap is a reliable *failure*
      signal, not an accomplishment mechanism; passers used only 1-2 calls.
    - **Not domination, churn**: P01 vs P00 passing sets overlap Jaccard 0.45 (+14 new, -4
      lost, 15 shared). The +10 net is a single-draw trade, not a superset; multi-seed needed
      to separate durable gain from sampling churn.
    - **Conclusion (gemma, provisional on lfm3):** across P00/P01/P02 all signal came from
      deterministic *prompt* instructions; every agentic mechanism (chaining, tool loop,
      self-correction) added zero or negative value. A ~2B model cannot productively *drive*
      a scaffold -- can't judge when to call a tool, can't recover by iterating, loses
      coherence when the task is fragmented. Mechanism-level confirmation of the governing
      hypothesis. **P01 was also NOT budget-aware** (only P02 had the in-prompt budget note),
      so budget is not a confound here.
  - **gemma ablation CONFIRMED (p01nt, 2026-12-17): ReAct prompt + tool loop DISABLED
    (MAX_TOOL_CALLS=0) = 33.3% (30/90)** -- i.e. *removing* the loop did not lower the
    score (32.2% -> 33.3%, within noise), paired prompt effect still +11 (14 fail->pass,
    3 pass->fail). So for gemma the loop is **dead weight**; 100% of the ReAct gain is the
    prompt (forced `Thought:` + "make sure the test passes"). Wired via a new env knob
    `APL_MAX_TOOL_CALLS` (+ `APL_SEED`, `APL_LABEL`) on the runners, one variable isolated.
  - **P01 ReAct lfm3 @16k, seed=0: 43.3% (39/90)** -- big jump from P00 lfm3 (27.8%),
    paired net +14 (22 fail->pass, 8 pass->fail). **BUT the two models DIVERGE in HOW they
    get there, and that revises the headline claim:**
    - gemma: **70/90 made zero tool calls** -> loop inert, win is prompt (see above).
    - lfm3: **0/90 zero-tool; all 90 used the loop** (16x1, 21x2, 53x3=hit cap). Pass rate
      *falls* with more calls (1 call 75%, 2 calls 38%, cap-3 36%) -- yet at the cap lfm3
      still passes **19/53**, where gemma passed **0/8**. So lfm3 *does* rescue tasks by
      iterating; the loop is NOT obviously dead weight for it.
    - Consequence: "agentic machinery adds nothing" is **confirmed for gemma but NOT yet for
      lfm3** -- the effect may be model-specific. Because lfm3 used the loop on every task,
      prompt and loop are fully entangled in this run and cannot be separated from it alone.
  - **RESOLVED (2026-12-17): p01nt lfm3 = 34.4% (31/90)** -- between P00 (27.8%) and full
    P01 (43.3%), so BOTH the prompt AND the loop contribute for lfm3. Paired on the identical
    90 tasks, the gain decomposes cleanly and additively:
    - **prompt effect** (P00 -> p01nt, loop OFF): net **+6** (16 fail->pass, 10 pass->fail).
    - **loop effect** (p01nt -> P01, prompt held constant): net **+8** (15 fail->pass,
      7 pass->fail). The tool loop is **load-bearing for lfm3** -- it adds ~+8pp on top of
      the prompt, roughly as much as the prompt itself.
    - total P00 -> P01 = +14 ≈ (+6 prompt) + (+8 loop).
  - **DECISIVE CONCLUSION: "no orchestration helps at this capacity" is REFUTED as a general
    claim -- the effect is MODEL-SPECIFIC.** gemma never invokes the loop (70/90 zero calls),
    so for it the loop is dead weight and the whole ReAct gain is prompt. lfm3 invokes the
    loop on all 90 tasks and genuinely rescues failures by iterating (+8pp net). Whether
    agentic orchestration helps depends on whether the specific model will *use* the loop
    productively, not on capacity alone. This refines, rather than confirms, the governing
    hypothesis.
  - **Cost/quality caveat on lfm3's loop:** the +8pp pass@1 from the loop costs **2.7x
    wall-clock** (536.7s vs 198.3s/task) and comes with **worse oracle quality** -- full P01
    has lower mutation (10.4% vs 18.3%) and lower assertion strength (69.2% vs 77.4%) than
    prompt-only p01nt, which is the **Pareto winner** (quality_index 24 vs 31). So the loop
    makes lfm3 pass *more* tests but *weaker* ones -- the "passes but doesn't test" failure
    mode creeping back in. A pass-rate-only reading would overrate the loop.
  - **Churn, not domination (both models):** P01 vs P00 passing-set Jaccard 0.45 (gemma) /
    0.36 (lfm3) -- net gains ride on a shifted task set from a single draw, so seed-variance
    runs (P00 + p01nt at seeds 0/1/2) are queued to put a band under the deltas.
  - **Corollary for P06 (next pattern):** feed execution results back *unconditionally*,
    never via a model-chosen tool call. Rationale now evidenced: gemma won't call the tool
    (so optional feedback never fires) and even lfm3's self-chosen loop degrades as it
    iterates; a forced, deterministic repair signal is the design that could actually help.
- [~] Task 10 (2026-12-17): **P06 Execution-Feedback Repair implemented** (`patterns/
  execution_feedback/`). The next pattern, chosen as the direct test of the governing
  hypothesis coming out of the ReAct finding.
  - **What it is:** generate → *unconditionally* run the sandbox → if it failed, feed the
    pass/fail + error output back and let the model rewrite → repeat, bounded by
    `MAX_REPAIR_ROUNDS` (default 3), stopping the instant a test passes. The execution check
    is **not** a model-chosen `Action: run_test` (that was P01) — the harness runs it every
    round. Only the *repair* is left to the model.
  - **Hypothesis (what P06 is testing):** at ≤2B capacity, the ReAct result showed the model
    can't be trusted to *decide* to verify (gemma never did) nor to productively *drive* its
    own loop (lfm3 degraded as it iterated). If the bottleneck is the *decision*, not the
    *signal*, then making the execution feedback deterministic + unconditional should convert
    some first-shot failures into passes where P01's optional tool did not. If P06 ≈ P00 too,
    the conclusion strengthens to "even a free, forced correctness signal isn't usable at this
    capacity — the model can't act on an error it's handed."
  - **One-variable design:** round 0 uses the **exact P00 prompt** (imported, not re-typed),
    so `MAX_REPAIR_ROUNDS=0` must reproduce P00 at the same seed — a built-in sanity control
    (`p06nr`). The only added variable vs P00 is the repair loop itself. New env knob
    `APL_MAX_REPAIR_ROUNDS` mirrors `APL_MAX_TOOL_CALLS`.
  - **Wiring verified** with a fake provider: cap=0 → 1 generation (P00-equivalent); cap=3 +
    always-failing → exactly 4 generations (initial + 3 repairs); pass on round 0 → stops at 1
    (efficient termination); repair prompt carries the prior code + failure feedback.
  - **Runs queued** (`master.sh`, science-first order): after the decisive **p01nt lfm3**
    ablation, P06 headline on gemma + lfm3 (cap 3) and the `p06nr` cap-0 sanity on both, then
    the gemma seed-variance error bars.
  - **RESULT — P06 gemma = 42.2% (38/90), seed 0.** Best gemma result to date (P00 21.1%,
    P01 ReAct 32.2%). Paired on the identical 90 tasks:
    - **P00 -> P06: net +19, with ZERO regressions** (19 fail->pass, 0 pass->fail). This is
      **domination, not churn** -- every task P00 passed, P06 still passes, plus 19 more. The
      ≤4-shot budget means P06 essentially never does worse than P00's single shot.
    - **P01(ReAct) -> P06: net +9** (12 fail->pass, 3 pass->fail). **Forced, unconditional
      feedback beats the model-chosen tool loop** -- exactly the P06 hypothesis. In P01 gemma
      refused to self-invoke the tool (70/90 zero calls); P06 removes the choice and the model
      acts on the error it's handed.
    - Repair budget actually used: `rounds_used` {1:26, 2:9, 3:2, 4:53}. 26 pass first shot;
      repairs rescue +12 more (9+2+1); 53/90 exhaust the cap (mostly the hard tasks) and only
      1 of those passes at the cap -- so most of the gain is the *first* repair, with
      diminishing returns after. A smaller cap (1-2) would capture most of the benefit at a
      fraction of the cost.
    - **Quality did NOT degrade** (unlike lfm3's P01 loop): P06 is the Pareto winner
      (quality_index 25 vs P01 28, P00 37), tops coverage (28.7%), and on the
      survivorship-controlled common subset (12 tasks passed by all) its **assertion strength
      is 88.9% -- the best of the three** -- so the repair loop does not weaken the tests it
      shares with P00. Aggregate mutation dips (10.3% vs P00 14.3%) chiefly because P06 admits
      harder tasks into the passing pool (survivorship), not because shared tests got weaker.
    - **Cost is the trade:** 301s/task vs 71s P00 / 120s P01 (4.2x P00), driven by the 53/90
      cap-hits each paying the full 4-generation budget. Pareto-dominant on *quality*, clearly
      dominated on *speed* -- the cap-size tuning above is the lever.
  - **DECISION 2026-12-18: P06 cap 3 -> 2** (`MAX_REPAIR_ROUNDS` default now 2). Why: on gemma
    the cap=3 run's 4th generation almost never helped (53/90 tasks used it, 1 passed there),
    and on lfm3 each cap-hitting task cost ~25 min / ~40k tokens. Estimate from the cap=3
    trajectories (rounds up to 3 are the same trajectory at cap 2): gemma 38 -> **37/90**,
    lfm3 partial (49 tasks) 36 -> 35. So cap 2 costs about 1 pass and saves a large share of the
    compute. The cap=3 data is kept as `p06c3_*` (gemma complete, lfm3 partial 49/90); the
    canonical `p06` label means cap 2 from here on. gemma is being re-run at cap 2 so both models
    are compared at the same cap (one variable).
  - **Queue (scripts/sweep_2026-12-18.sh, resumable, survives session end):** P06 lfm3 cap2 ->
    P09 -> P08 -> P05 -> P04 (each on gemma + lfm3, compare vs P00 after each) -> P06 gemma cap2
    -> p06nr cap0 sanity -> seed-variance runs. Observations get written here after each round.
  - **RESULT P06 lfm3 (cap 2, 2026-12-19): 50.0% (45/90) -- new overall top**, beats lfm3's
    self-chosen loop P01 (43.3%). Answers the open question: forced feedback beats the model
    choosing when to call the tool, on BOTH models.
    - Paired: vs P00 **+21 / -1 (net +20)**; vs P01 +15 / -9 (net +6); vs P01nt +21 / -7 (net +14).
      Near-zero regressions vs P00 again (same as gemma's 0), so repair is "safe" given the
      round-0 prompt is P00's.
    - Per tier A/B/C = 14/14/17 -- tier C (B + mock-hint comments; NOT "full context") helps most.
    - `rounds_used` {1:21, 2:18, 3:51}: 21 first-shot, 18 rescued by the 1st repair, then
      45-21-18 = 6 rescued by the 2nd repair; 45 tasks exhaust the cap. On lfm3 the 2nd repair
      still pays (+6), unlike gemma where the late rounds barely helped.
    - Quality: Pareto winner, quality_index **19** (P00 35, P01 36); tops coverage (28.3%) and
      assertion strength (72.2%); aggregate mutation 20.2% ~= P00 21.4% and **2x P01's 10.4%**
      -- the lfm3 P01 loop's quality degradation does NOT happen with forced feedback.
      Common subset (11 passed by all): P06 coverage 21.8 / mutation 13.3 / assertion 63.6 vs
      P00 22.3 / 17.5 / 68.2 -- slightly weaker on shared tasks, so some of P06's aggregate
      quality comes from survivorship (harder tasks admitted), not stronger shared tests.
    - Cost: 765s/task (3.0x P00 259s, 1.4x P01 537s), driven by the 51 cap-hitters.
    - **Union idea (P01 ∪ P06), oracle upper bound:** lfm3 54/90 (60%) vs P06 alone 45;
      gemma P01 ∪ P06c3 = 41 vs P06c3 alone 38. The P01 and P06 solved-sets overlap only
      partly on lfm3 (9 tasks only P01 solves), so a hybrid has real headroom on lfm3, less on
      gemma. Oracle = "pick whichever passed", so it is a ceiling, not a pattern score.
  - **Still pending:** the `p06nr` cap-0 sanity (must reproduce P00 at seed 0 -- also tells
    us whether round-0 generation is seed-deterministic, since P06's first-shot passers (26)
    exceeded P00's 19, hinting round 0 is not byte-identical to the separate P00 run).
- [~] Task 11 (2026-12-17): **breadth-first pattern build-out** — code ALL near-term patterns
  now (in parallel with the running inference), then run both standing models through every
  one to get the whole map before deep-diving any single lever. Decided with the user.
  - **Coded + wiring-verified (fake provider: routing, termination, state, prompt wiring):**
    - **P09 Best-of-N** (`best_of_n/`): N draws at seed+i, DETERMINISTIC selector (passes >
      coverage > lowest index); selection is pass+coverage only, never mutation/assertion, so
      those stay an honest readout. `APL_BEST_OF_N=1` = P00. Knob `APL_BEST_OF_N` (default 3).
    - **P04 Reflection** (`reflection/`): self-critique → self-refine loop, NO external signal
      — isolates pure self-evaluation (SLM's weakest faculty); a hypothesis-CONFIRMING baseline
      and the self-judgment contrast to P06's deterministic signal. `APL_MAX_REFLECT_ROUNDS`
      (default 2); 0 = P00.
    - **P05 Builder-Verifier** (`builder_verifier/`): independent FRESH-CONTEXT verifier (sees
      only function + test, no builder reasoning) approves or returns concrete fixes; early-
      terminates on approval. `APL_MAX_VERIFY_ROUNDS` (default 2); 0 = P00 with no wasted call.
    - **P08 Evaluator-Optimizer** (`evaluator_optimizer/`): OBJECTIVE evaluator = sandbox +
      bounded mutation each round; feeds surviving-mutant + coverage gaps back to strengthen
      assertions (targets the weak-assertion failure directly). `APL_MAX_EVAL_ROUNDS`
      (default 2); 0 = P00. Note: mutation-in-the-loop is costly — cap mutants (default 6).
  - All reuse the exact P00 prompt at round 0 (imported, not re-typed) and are resumable; they
    do NOT include a budget note yet (budget is a later-stage ablation on winners — see memory).
  - **Not yet coded (deliberate):** **P16 Retrieval** is next-priority but needs a decided
    retrieval CORPUS source (the dataset ships only per-tier context cards, no browsable repo) —
    flag for a design call before coding, don't invent it. Phase 4–5 multi-agent patterns
    (P03/P10/P11/P12/P13/P14/P17) deferred until the Phase 2–3 map is read.
  - **Run plan:** once P06 lfm3 + trailing runs clear, sweep P04/P05/P08/P09 on gemma + lfm3
    (smoke), score + paired-compare vs P00/P01/P06, update findings here.
  - **RESULT P09 Best-of-3 gemma (2026-12-19): 42.2% (38/90) -- ties P06c3 exactly**, with
    no feedback at all, just 3 independent draws + deterministic pass>coverage selection.
    - Paired: vs P00 **+19 / -0** (same domination shape as P06); vs P01 +13/-4 (net +9);
      vs P06c3 **+3/-3 (net 0), union only 41** -- P09 and P06 solve almost the SAME tasks.
    - Interpretation (hypothesis): for gemma, most of P06's gain is NOT "using the error
      message" but simply "getting more draws + a pass/fail filter". The repair feedback adds
      ~nothing over resampling on this model. Candidate count: 52/90 tasks had 0/3 passing
      candidates, 14 had 1, 19 had 2, 5 had 3 -- the 38 solved need only one lucky draw.
      Check on lfm3 (whose P01 loop DID use feedback productively) before generalizing.
    - Tier split A/B/C = 15/15/**8** (P06c3: 13/14/11): resampling helps less on tier C
      (B + mock-hint comments), where repair with feedback does better.
    - Quality: **Pareto winner on gemma, quality_index 26** (P06c3 37.5, P01 39, P00 47.5);
      best coverage (29.4%), assertion strength 89.5% (= P00, best). Mutation 10.5% ~= P06c3,
      survivorship again (common subset of 12: 12.7% vs P00 14.3%).
    - Cost: 212s/task vs P06c3 301s -- cheaper for the same pass@1, so P09 dominates P06c3 on
      gemma (P06 gemma cap2 re-run still queued; cap2 is expected ~37/90 and cheaper).
    - Selected index: 0 for 64/90 (includes all-fail tasks, which default to index 0).
  - **RESULT P09 Best-of-3 lfm3 (2026-12-20): 46.7% (42/90)** -- below P06 lfm3 (50.0%).
    - Paired: vs P00 +18/-1 (net +17); vs P01 +13/-10 (net +3); vs P01nt +16/-5 (net +11);
      vs P06 **+6/-9 (net -3), union 51** -- P09 and P06 overlap less on lfm3 than on gemma.
    - Quality: quality_index 30 (P06 23); best coverage 29.7%; mutation 18.9%; assertion
      70.2%. Oracles among passes: 26 STRONG / 7 WEAK / 9 NONE -- *more* weak/none than P06
      (30/5/10 relative to more passes); "runs but doesn't test" rate ~38% of passes.
    - Failures: 48 test_failed, **0 no_code_block** (P06 had 8) -- truncation at the 16K cap is
      a multi-round-repair phenomenon (growing prompt + long reasoning), not a model-wide one.
    - Cost: 787 s/task, ~21.5K tokens/task -- about the same as P06 on lfm3 (3 full draws ~=
      repair with many cap-hits). On gemma P09 was cheaper than repair; on lfm3 it is not.
    - Dependency level L0/L1/L2/L3: 13/19/8/2.
  - **KEY CROSS-MODEL FINDING: repair vs resampling splits by context tier, consistently on
    both models** (P09 vs P06; gemma uses P06c3):

    | | Tier A | Tier B | Tier C (mock hints) |
    |---|---|---|---|
    | gemma P09 / repair | 15 / 13 (+2/-0) | 15 / 14 (+1/-0) | 8 / **11** (+0/-3) |
    | lfm3 P09 / repair | 16 / 14 (+3/-1) | 15 / 14 (+3/-2) | 11 / **17** (+0/-6) |

    On tiers A/B resampling matches or slightly beats repair; on tier C repair wins every
    discordant pair (9 of 9 across both models). Hypothesis: with mock hints present, the error
    message tells the model *how* its mocking went wrong, which it can act on; with less context
    the failure is mostly "wrong guess about behaviour", which a fresh draw fixes as well as a
    repair. This REFINES the earlier "on gemma repair ~= resampling" note: true for A/B, false
    for C, on both models. Small cells (single seed) -- directional. Motivates a tier-routed
    hybrid (Best-of-N on A/B, repair on C) as a custom pattern candidate.
  - **Tier definitions (correction 2026-12-19, from the paper):** A = signature + docstring;
    B = A + same-file dependency stubs; C = B + explicit mock-hint comments. Earlier notes and
    chat summaries called tier C "full/long context" -- wrong; it is the *mock-hint* tier.
  - **Cross-model: P09 gemma vs P06 lfm3 (each model's best so far), 2026-12-19:**
    - Pass@1 38 vs **45**; both 32, only-gemma 6, only-lfm3 13, union 51, neither 39.
    - **Oracle strength reverses the ranking:** passing tests with STRONG oracle gemma **34**
      vs lfm3 30. lfm3 passing = 30 STRONG / 5 WEAK / 10 NONE (NONE kill 2/50 mutants);
      gemma = 34 STRONG / 4 NONE. Only 2 of lfm3's NONE tests are among its 13 exclusive
      wins -- the other 8 are on tasks gemma also passes with a proper test. So lfm3's extra
      pass@1 is mostly real, but it writes "runs but doesn't test" tests far more often.
    - **Survivorship check on mutation:** aggregate 10.5% (gemma) vs 20.2% (lfm3) is NOT a
      like-for-like comparison. On the 32 common passes: 12.6% vs 12.1%; on the 18 common
      passes where both oracles are STRONG: 19.6% vs 18.8% -- a tie. lfm3's aggregate edge
      comes from its 13 exclusive wins (35.4% mutation), 11 of which are tier C.
    - Tier A/B/C: 15/15/8 vs 14/14/**17** -- tied on A/B; lfm3's advantage is entirely tier C.
      Dependency level L0/L1/L2/L3 (n=24/24/21/21): gemma 16/16/4/2, lfm3 16/19/7/3 -- both
      collapse at L2-L3, consistent with the paper's dependency ordering.
    - Failure modes: gemma 50 test_failed / 2 import_error; lfm3 34 test_failed /
      **8 no_code_block** (hit the 16K generation cap mid-reasoning -> no code; lfm3 is trained
      to think very long, ~21K tokens/task vs gemma ~4K) / 3 import_error. lfm3 P06 is likely a
      slight underestimate; raising the cap would break comparability (one-variable), so left
      as a user decision.
    - Cost: 5.3h vs 19.1h total; 212 vs 765 s/task; ~4.3K vs ~20.7K tokens/task.
    - Caveat: cross-pattern AND cross-model, single seed -- descriptive, not a controlled test.
  - **CONSOLIDATED CONCLUSIONS (2026-12-19; smoke n=90, single seed, 2 SLMs -- directional):**
    - Execution-grounded patterns (sandbox signal) roughly doubled pass@1 on both models with
      ~0 regressions vs P00. **Best per model differs:** gemma -> Best-of-N (ties repair on
      pass@1, cheaper, stronger oracles); lfm3 -> Execution-Feedback Repair (50%; lfm3 P09
      pending).
    - Plan-then-generate (P02) hurt both. A model-chosen tool loop (ReAct) helps only if the
      model acts on feedback (lfm3 yes, gemma no); forcing the feedback beat leaving it to the
      model on both. "Orchestration doesn't help SLMs" is not supported as a general claim.
    - On gemma, repair ~= resampling (same tasks) -> gain likely from extra draws + a
      deterministic filter rather than from the error message itself (lfm3 check pending).
    - Pass@1 overstates quality: lfm3's NONE/WEAK-oracle rate is ~1/3 of passes; coverage is
      flat at 27-29% for every pattern/model; mutation differences mostly vanish under
      survivorship control (exception: lfm3 ReAct genuinely weakens tests).
    - Remaining bottleneck looks like missing context at L2-L3 rather than orchestration ->
      motivates P16 Retrieval.
  - **Staged plan (agreed with user):** (1) finish the breadth map (P08/P05/P04 on both
    models); (1b) try CUSTOM patterns built from what the map shows works (e.g. ReAct ∪ repair
    hybrid, routing by tier/model, repair + assertion-required rule, retrieval for L2-L3);
    (2) maximize pass@1, then once it plateaus target the other metrics one by one
    (coverage, mutation, assertion strength, smells); (3) efficiency last (tokens, wall-clock,
    model calls) -> pick the optimal quality/cost structure; (4) validate the winner across
    seeds and run it on the full 300-task set; (5) frontier calibration with claude-sonnet [now claude-opus-5-5, moved earlier — see CURRENT STATE]
    (Task 12).
  - **RESULT P08 Evaluator-Optimizer gemma (2026-12-20, APL_MAX_EVAL_ROUNDS=2, 6 mutants/round):
    31.1% (28/90)** -- WORSE than P06c3/P09 (42.2%). Paired: vs P00 +13/-4, vs P01 +9/-10,
    vs P06c3 +0/-10, vs P09 +0/-10. Tiers 11/12/5 (A/B/C), levels 12/13/1/2. Mutation 6.1%
    (12/196), assertion 89.3%, quality_index 58 (last of 5 gemma runs), 296 s/task.
    Per-round sandbox trajectory (round0, round1, final): FFF 56, PPP 20, FPP 5, PPF 3, PFF 2,
    FFP 2, FPF 1, PFP 1 -> ever-passed 34 but final 28: **6 tests that passed were broken by
    the "tighten assertions" step** (no keep-best guard; final = last round). In-loop kill
    counts NEVER improved across rounds (0/6 -> 0/6, 5/6 -> 5/6, 3/6 -> 3/6). Root cause below.
  - **!!! VALIDITY FINDING (2026-12-20): most "passes" never call the real focal function.**
    The 2026-12-15 `_neutralize_focal_redefinitions` fix only renames TOP-LEVEL `def
    {func_name}`. Its docstring explicitly leaves methods nested in a class alone. But the
    dominant pattern now is the model inventing its own wrapper class (`class DeviceIndexer:
    def _index_device_tokens(self, ...)` "mock class simulating the context") and testing
    `DeviceIndexer()._index_device_tokens(...)` -- its own reimplementation. The test passes
    vacuously against the reference. Detection: focal line coverage <= 1 (the def line runs
    at import, so 1 = body never executed). Validation: ALL such passes kill 0 mutants; the
    106 passes that do execute the focal body kill 430/810 = 53.1% of mutants (95/106 kill
    >= 1). Mechanism (4 runs checked): every vacuous pass is the "method in a self-made class"
    form, ~40% also with patch/MagicMock.
    | Run | Pass@1 | never-calls-focal | focal-exercising Pass@1 |
    |---|---|---|---|
    | P00 gemma | 19 | 15 | 4 (4.4%) |
    | P01 gemma | 29 | 22 | 7 (7.8%) |
    | P01nt gemma | 30 | 23 | 7 (7.8%) |
    | P02 gemma | 4 | 3 | 1 (1.1%) |
    | P06c3 gemma | 38 | 32 | 6 (6.7%) |
    | P09 gemma | 38 | 32 | 6 (6.7%) |
    | P08 gemma | 28 | 26 | 2 (2.2%) |
    | P00 lfm3 | 25 | 16 | 9 (10.0%) |
    | P01 lfm3 | 39 | 28 | 11 (12.2%) |
    | P01nt lfm3 | 31 | 18 | 13 (14.4%) |
    | P02 lfm3 | 11 | 6 | 5 (5.6%) |
    | P06 lfm3 | 45 | 32 | 13 (14.4%) |
    | P09 lfm3 | 42 | 27 | 15 (16.7%) |
    | P00 qwen3.5-4b | 15 | 8 | 7 (7.8%) |
    Consequences: (a) every Pass@1 reported so far is inflated, gemma most (gemma writes more
    self-consistent mock classes -- same as the 12-15 bug); (b) the "repair/Best-of-N doubles
    Pass@1" headline largely reflects MORE VACUOUS passes, not more real tests -- on the
    focal-exercising metric gemma's patterns go 4 -> 6-7 and lfm3's 9 -> 13-15 (counts are
    tiny; n=90, single seed: treat as directional); (c) the low mutation scores (10-20%)
    were diluted by vacuous passes -- real tests are ~53%; (d) P08 is the clearest victim:
    26/28 of its passes are vacuous, so "0/6 bugs caught" was a correct signal the model
    could not act on (it never realized it was testing its own copy). This IS the paper's
    "tests that run but don't test" phenomenon, in a stronger form than weak assertions.
    **Direct confirmation (sabotage test):** replaced the real focal function body with
    `raise RuntimeError` and re-ran every passing test. P09 gemma: 32/32 coverage<=1 passes
    STILL PASS, 6/6 coverage>1 passes fail. P09 lfm3: 27/27 still pass, 15/15 fail. P00 gemma:
    15/15 still pass, 4/4 fail. Classifier agreement 100% -> those tests provably never
    depend on the real code.
    Raw generations are unaffected -> fixing is score-time only (rescore, no regeneration).
    **Decision for user (not yet applied):** (1) report focal-exercising Pass@1 as the
    headline metric (non-invasive; added to notes now); and/or (2) sandbox fix: also
    neutralize class-nested redefinitions (e.g. rebind the method to the real reference, or
    treat body-not-executed as fail) + rescore everything. Custom-pattern idea: feed
    "your test never executed the real function" (coverage-based) back to the model.

  - **FIX APPLIED + FULL RESCORE (2026-12-20, user approved "ikisi birden"):**
    `run_generated_test(..., require_focal_execution=False)`. When True, a pass whose run left
    focal coverage <= 1 becomes `passed=False, reason="focal_not_executed"`. Only
    `evaluation/score.py` passes True, so in-loop pattern feedback (P01/P06/P08/P09) and the
    mutation engine are UNCHANGED. Running/queued sweep patterns stay comparable with earlier
    runs; their final scoring is strict automatically. Tests added in tests/test_sandbox.py
    (54 pass). All 15 completed smoke runs rescored (verdicts overwritten; old ones are in git
    history before this commit). Corrected Pass@1 (/90): gemma P00 4, P01 7, P01nt 7, P02 1,
    P06c3 6, P08 2, P09 6, P00s1 4; lfm3 P00 9, P01 11, P01nt 13, P02 5, P06 13, P09 15;
    qwen3.5-4b P00 7. Paired vs P00 (exact McNemar): gemma P01 +3/-0 (p .25), P01nt +3/-0, P06c3
    +2/-0, P09 +2/-0, P02 +1/-4, P08 +1/-3; lfm3 P01 +7/-5, P01nt +8/-4, P06 +5/-1 (p .22), P09
    +6/-0 (p .031, uncorrected), P02 +1/-5. Oracle union across ALL patterns: gemma 7 tasks,
    lfm3 20 (P06 ∪ P09 = 17). Mutation among strict passes: 34-86% per run (diluted 6-20%
    before). Quality index ranking: gemma P09 42 < P01nt 48 < P06c3 51.5 < P01 59 < P08 61.5 <
    P00 78.5 < P02 79.5; lfm3 P09 37 < P06 41.5 < P02 45 < P01nt 51.5 < P00 65 < P01 75. Common
    subsets are now 1-2 tasks, so survivorship-controlled metrics are meaningless at smoke size.
    **Revised conclusions:** (1) the dominant failure is not calling the real function at all
    (stronger than the paper's weak-assertion finding); (2) lfm3 is ~2x gemma on every
    pattern, and the old "tie" was gemma's more self-consistent fake classes; (3)
    execution-grounded patterns help modestly and directionally; only lfm3 Best-of-3 reaches
    p<.05 uncorrected; (4) Prompt Chaining still hurts; (5) the smoke sample is underpowered at
    these rates, so move to the 100-task light sample earlier than planned; (6) every lenient-era
    conclusion above (tier split repair-vs-resampling, oracle strength 34 vs 30, ReAct
    analysis) is SUPERSEDED until re-derived on strict verdicts. Next lever: a custom pattern
    with coverage-based "you never executed the real function" feedback, and/or an explicit
    import instruction in the base prompt (changes the baseline; needs the user's decision).

  - **CROSS-CHECK AGAINST THE PAPER REPO (2026-12-20, read-only; nothing in slm_test_generation
    was modified).** The user asked us to look for gaps without copying the paper's own flaws.
    (a) **The paper's harness has the same shadowing hole.** `HARNESS_TEMPLATE` runs `from
    under_test import Solution` / `import *` FIRST, then the model's code, so a model-written
    `class Solution` (or `def func`) silently replaces the real one. Nothing in step4_evaluation
    handles it, and the oracle classifier is name-based (`_call_is_focal`), so
    `Solution().func(...)` against a self-made class is still classed as a focal call.
    Sabotage test with the paper's own `evaluate_single_test_worker` (second_experiment/run_1,
    linecov, all tiers, real focal body replaced by `raise`), counted as passes that still pass:
    | Model | Still pass | of which define their own copy |
    |---|---|---|
    | gemma-4-E4B-it | 140/248 (56%) | 133 |
    | granite-4.0-micro | 115/183 (63%) | 39 |
    | Ministral-3-3B-Reasoning | 65/116 (56%) | 1 |
    | Qwen3.5-4B | 13/192 (7%) | 5 |
    | Qwen3-4B-Thinking | 2/167 (1%) | 0 |
    The non-self-copy still-passes (sampled on tier A for Ministral and granite) are
    assertion-free stubs (`solution = Solution()` and nothing else). The paper's NONE/no-assertion
    category already captures those. The NEW issue is the self-copy group: about 178 passes,
    mostly gemma (54% of its passes). These have real assertions, so they are probably counted
    as STRONG oracles. This could inflate gemma-4-E4B-it's pass rate and oracle-strength numbers,
    and maybe its ranking. Not yet checked: how the paper's oracle files labelled these exact
    suites, and the first_experiment/HumanEval runs. User has been told the paper itself may be
    affected; any fix there is the user's call.
    (b) **Why our lab is hit much harder: prompt contract.** The paper's prompt shows the program
    (`class Solution:` wrapper) and requires the test to start with `def test_f():
    solution=Solution()`. Our PROMPT_PREFIX ("Write a pytest test module for the following
    Python function.") + context card gives NO call/import contract. For methods (signature has
    `self`) the model must invent a container, and it invents a class holding a copy. Candidate
    fix: one line in the base prompt (e.g. "`{func}` is already imported and bound: call it
    directly; do not reimplement it"). This changes the baseline, so all runs must be
    regenerated. Needs the user's decision.
    (c) Paper checks we lacked: an xfail/all-skipped vacuous-pass flag. In our 110 strict
    passes there are 0 xfail/skip markers, and strict focal-execution scoring covers
    all-skipped suites, so no action is needed. The harness-broken-task manifest is a possible
    later addition.
  - **USER DECISIONS ON THE CROSS-CHECK (2026-12-20).**
    (1) Call contract: ADDED as a toggle, NOT re-run now. `APL_CALL_CONTRACT=1` appends
    `CALL_CONTRACT_LINE` to `PROMPT_PREFIX` (single_shot/run.py). Every pattern imports that
    prefix, so the toggle reaches all of them. Default OFF, and the default prompt is
    byte-identical to before, so the running P08 lfm3 and the queued P05/P04/P06/p06nr runs
    stay comparable with the existing smoke results. Re-run plan: one later batch with the
    contract ON for every pattern (distinct APL_LABEL, e.g. `p00cc`, `p09cc`).
    **Working assumption until then (user):** the contract shifts all patterns by roughly the
    same amount, so the pattern ranking from the strict no-contract runs is assumed to carry
    over. This assumption is UNTESTED. Check it in the re-run with paired comparisons: does
    the pattern order hold, and does the focal_not_executed share fall evenly across
    patterns? Gemma should move most, since it is the heavier self-copier.
    (2) Assertion-free tests: already handled (oracle NONE category plus strict focal
    execution).
    (3) xfail / skip awareness. User's note: humans rarely write these, so LLMs rarely
    reproduce them, but mutation-testing tooling meets them often. Gap found while checking:
    focal-execution scoring catches all-skipped modules (the body never runs), but NOT an
    all-xfail module whose tests do call the real function. pytest exits 0 with "N xfailed",
    so that module would have scored as a pass. Added strict-only reason `no_real_pass`:
    returncode 0 but the pytest summary shows 0 "passed" (only skipped/xfailed/xpassed). Modules
    with some real passes plus some xfail are still allowed. If no summary line is found, the
    verdict is left unchanged. Two tests were added (56 pass). Effect on existing verdicts: none
    expected, since there are 0 xfail/skip markers in the 110 strict passes and the guard only
    fires at 0 real passes. In the mutation engine an xfail test can never kill a mutant (exit
    0 either way), so xfail can only deflate mutation score, never inflate it.

- [~] Task 12: **Frontier LLM calibration — MOVED EARLIER (2026-12-20, was "do LAST").**
      Now a harness sanity check: does `claude-opus-5-5` score high under strict scoring? If
      it lands near ~30%, the harness or prompt is the bottleneck. Provider updated to the
      current API (adaptive thinking, `output_config.effort`, no temperature/top_p, streaming).
      The `claude-sonnet-5` profile was replaced by `claude-opus-5-5`. First run: P00 smoke,
      with the call contract OFF (`p00`) and ON (`APL_CALL_CONTRACT=1 APL_LABEL=p00cc`). The
      full per-pattern sweep stays for later. Blocked on credentials (`ant auth login` or
      ANTHROPIC_API_KEY).
- [ ] Task 8: Full run — 300 tasks × 2 pipelines × 3 tiers (paper-cohort model), once the
      smoke-scale loop has produced enough one-variable-at-a-time hypotheses to be worth
      scaling up.

Update this list after each task; update the decisions section above if decisions change.

## 2026-12-28 — Spec IL pilot: behavior specifications

Hypothesis: the controlled-English template can convey the reference methods'
observable behavior to a test-writing model without exposing their implementations.
Wrote all 30 `experiments/spec_il_pilot/spec_writing/specs/<task_id>.md` files,
using the supplied inputs and PROMPT.md. Every spec identifies Solution, state,
controlled dependencies, rules and 3–8 examples. No S1/S2 experiment was launched.

Validation: all 30 IDs, signatures, parameter names, async flags and template
sections were checked. All 131 examples were executed against the reference method
bodies with controlled dependencies; none remain unverified. This is isolated
example validation, not original-project integration or proof of completeness.
Missing production constants/helpers remain explicit dependencies rather than
assumed values. See `experiments/spec_il_pilot/spec_writing/VERIFICATION.md` for
four tasks with missing context and the temporary driver/report paths.

Findings: `save` writes once per selected attribute, including missing attributes;
`near_vector` preserves storage order without requested distance metadata; the
shape validator accesses `.replace` before its `typing.Any` identity check; and
`_is_fitted` may return a non-bool hook result. Conclusion: outputs are ready for
human review before S1/S2 with lfm3; comparative benchmark conclusions remain open.
Only Markdown artifacts changed, with no repository code or contract edits.

## 2026-12-28 — GGA budget-aware V3 results

Real Qwen + CLEF Kaggle GPU comparison completed, 30 episodes, three arms,
five example games and two seeds. Budgeted versus legacy functions: 1 progress
gain, 4 losses, 5 ties; model calls declined but no general quality improvement.
Raw data/report: experiments/gga_clef_hybrid/runs/budgeted_v3/version2/.
No official submission or reproduced 0.429. User highlighted nondeterminism:
two seeds are not repeated runs. Future confirmation requires >=3 repeats per
fixed game/seed/arm and mean/spread plus paired differences, not Pass@3 or
best-of-three. All model compute stayed on Kaggle; local CPU only.
