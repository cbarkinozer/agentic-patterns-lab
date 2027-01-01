# Research context and handoff

## Question

Can a generative model create and maintain useful executable functions while a
separate, fast decision model plays a live game more effectively than either
direct decision-making or a slow code-writing agent alone?

The user proposed this after inspecting a public GGA notebook reporting 0.429.
Its general agent uses a Qwen3.8-Flash-Next thinker/actor and runtime-written
Python controllers; four official practice games have dedicated scripted
solvers. The user selected Cloudflare/CLEF-Flash as the real-time player. It is
not the user's own Reflex model and we must not silently substitute one.

## Agentic pattern being tested

This combines hierarchical control, dynamic tool creation, skill retrieval,
routing and execution-feedback revision:

1. The main model infers controls, mechanics and priorities from the brief and
   screenshots. It configures starter skills or writes functions.
2. It gives CLEF a versioned instruction and a bounded menu of named behaviors.
3. Functions provide speculative observations/action proposals. CLEF chooses a
   behavior from current images and those observations.
4. The selected function runs again on the newest pixels and emits input.
5. The supervisor receives errors, object-query diagnostics, recent choices,
   current source and bounded experience notes, and can revise the plan.

Previews isolate mutable memory and globals; unchanged functions preserve
committed memory across plan updates. Superseded/stale decisions are discarded.
Slow model calls run in workers; an input lease releases stale held controls.
Execution checks do not prove strategic correctness. Reviews are model-written
observations, not a learned accuracy estimate or a verified reward signal.

## Hypotheses

- **H1:** Game-specific supervisor instructions and choices improve a pretrained
  choice head's action quality relative to a fixed raw-input menu.
- **H2:** Reusable/calibrated functions improve precision or planning beyond
  prompting alone, while CLEF retains real-time behavior selection.
- **H3:** Supervisor edits adapt to custom mechanics that invalidate familiar
  game assumptions; a standard Snake solver need not work on custom Snake.
- **H4:** GPU contention, inference delay and unnecessary/incorrect code may
  cancel any strategic gain. Measure this rather than assuming the hierarchy wins.

## Implementation and evidence as of 2026-12-28

Ten executable primitives and 32 archetype recipes are implemented. A recipe
is guidance, not a solved game; Sokoban/Tetris/strategy require additional state
extraction and planning. The actual hybrid harness, supervisor JSON protocol,
versioned updates and GGA protocol adapter are implemented.

Earlier **separate** experiments, whose raw outputs are archived:

- Qwen compact-protocol coach: 60 seconds/game, two seeds. Configured skills
  cleared 15/19 Breakout bricks and returned 9/10 Pong balls; coach-written
  controllers cleared 12/11 and returned 13/13. Snake remained at zero. Mixed
  result, not the complete original thinker/actor protocol.
- CLEF direct action smoke: 30 seconds/game, one seed, 60 FPS development
  environment. Median inference 110–120 ms. Snake collected three apples;
  Breakout chose Space repeatedly and cleared no bricks. Pong chose Up
  repeatedly, so its four returns do not establish competent tracking.
- A five-second live-browser integration with both models mocked applied a
  starter and then a code edit at about 60 FPS. This verifies plumbing only.

**Actual co-resident v2 experiment completed privately** at
https://www.kaggle.com/code/cbarkinozer/gga-hybrid-local-experiment/2.
Both actual models loaded together: about 92,907 MiB of 97,887 MiB occupied.
Qwen became ready at notebook ~421 seconds; both loaded by ~10m23s. This is
within the 15-minute model-loading budget in this commit. Official rerun server
startup has not been exercised; only that rerun skips the development games.

V2: 20 FPS, target 5 Hz, 30 seconds/game, seed 0, five games, three conditions
(15 episodes). CLEF warmup is outside measured episodes. Condition order can be
rotated in multi-seed follow-ups. Raw output and interpretation are in
[runs/co_resident_v2/RESULTS.md](runs/co_resident_v2/RESULTS.md).

Each entry below is progress / failures; progress units differ by row.

| Game | Direct CLEF | Supervisor prompt | Supervisor + functions |
| --- | --- | --- | --- |
| Breakout (bricks) | 0 / 4 | 0 / 4 | 0 / 4 |
| Pong (returns) | 2 / 2 | 3 / 0 | 3 / 0 |
| Snake (apples) | 1 / 1 | 0 / 0 | 0 / 0 |
| Reversed controls (apples) | 0 / 0 | 2 / 0 | 1 / 0 |
| Lethal edges (apples) | 1 / 5 | 2 / 4 | 2 / 1 |

Conclusion: promising mechanism-specific effects, no uniform winner. Functions
reduced failures on lethal-edge Snake, while prompt-only collected more apples
on reversed controls. All variants failed Breakout. Four function plans failed
activation because of grid bounds or an unknown skill. Function-enabled Pong's
median inference rose to 339.6 ms despite the control loop remaining at 4.98 Hz.
Investigate typed tool contracts, action preconditions and latency before a
larger run. This does not establish an improvement over 0.429.

V1 never reached gameplay: Mamba cache size four could not serve a request
requiring five state slots. V2 uses eight. Qwen disables its MTP drafter,
caps KV at 32768 tokens, uses 16k context and one request, to fit beside CLEF.
This changes Qwen latency and is not identical to the 0.429 serving setup.

## Evaluation decisions and constraints

- User wants public/custom tests **before** official submission; keep Kaggle
  notebooks private. No official submission has been made. One submission/day
  is available; official scoring takes about six hours.
- A tiny change above 0.429 is not automatically reliable: official documentation
  reports repeat variation around 0.001–0.01. The public score averages 16 games;
  the private score uses the other 16. Local examples cannot predict that score.
- The current suite uses three public CC0 examples, not the four official
  practice games. Custom variants change controls or edge rules, not game identity.
  This is a mechanism test, not held-out-genre generalization.
- Compare raw progress jointly with failures, decision latency, control gaps,
  accepted coach replies and applied plans. Never average arbitrary raw counts
  across genres or call their proxy a Kaggle score.
- Before choosing an official candidate: longer episodes, multiple seeds,
  counterbalanced order, broader game identities and the complete base-agent
  comparison remain necessary. Keep shared hardware/timing assumptions explicit.
- User explicitly requested this separate folder and commit in agentic-patterns-lab:
  this is a new domain/pattern study, not a change to the test-generation prompts.
- Compute constraint (user): the Mac Mini GPU is occupied. Use the configured
  Kaggle/Colab GPU environment for actual models; local files and CPU tests are
  fine. Do not start local MLX/model inference for this experiment.

## Next actions

### V3 follow-up launched (2026-12-28)

User requested a real rerun of the proposed general architecture, including
budget awareness and distinctive/detailed tool descriptions. Implemented as a
separate `budgeted` arm; details in [BUDGETED.md](gga-skills/clef/BUDGETED.md).
Exact uploaded source/configuration is frozen in `runs/budgeted_v3/`.

Actual GPU job: https://www.kaggle.com/code/cbarkinozer/gga-budget-aware-v3,
version 2, private, completed. Version 1 timed out before gameplay due
to unusually slow checkpoint I/O (12/38 shards; about 56 s per large shard).
The retry removes duplicate full-checkpoint precaching and extends ONLY the
development wait to 50 minutes; official rerun keeps 13.5 minutes. It also
enforces neutral input after a function lease expires, covered by a local test.
Thirty matched episodes: five games,
three arms (prompt/functions/budgeted), two seeds, 45 seconds, 20 FPS / 5 Hz.
Automatic launch helpers are off in ALL arms. Real supervisor protocol checks
and warmup precede measurements. No official submission; no local model load.

Changes: real parameter bounds in the supervisor catalog; required purpose,
applicability, avoidance, observable outcomes and cost contracts; pixel guards;
short interruptible function leases; compact CLEF context; preview budgets and
cost diagnostics; remaining-time/call-aware event-driven coach; longer visual
history for the coach. Components are bundled, so individual effects are not
isolated. The old supervisor request matches frozen v2 byte-for-byte in a test.

Validation: 50 experiment tests pass (17 skills, 25 CLEF/hybrid, 8 benchmark),
root gate passes, mocked eight-second browser smoke exercises leased execution.
Do not substitute that mock result for real GPU outcomes. Real outcomes and
raw data are archived in runs/budgeted_v3/version2/.

### Remaining work after V3

User raised run-to-run nondeterminism during the active V3 run. Agreed that the
two environment seeds do NOT measure repeated-run variance at a fixed seed.
Treat V3 as exploratory screening. Confirmation should repeat each fixed
game/seed/configuration at least 3 times (preferably 5), counterbalance order,
and report mean/spread plus paired differences. This is repeated score
estimation, not Pass@3 (at least one binary success) or post-hoc best-of-three.
Do not infer nondeterminism from V2-versus-V3 alone: episode duration, helper
configuration and starting seeds also differ. The present harness is native
browser real-time timing, not the competition's full virtual lockstep gateway;
initialization and timing variance must be distinguished from policy variance.

1. V2 collection, summary and diagnosis are complete. Keep the exact raw JSON
   and frozen notebook; the default source builder may have evolved afterward.
2. Expose tool parameter bounds/applicability and test guarded actions (the
   Breakout player selected launch 75 times versus track_ball 14 times).
3. After addressing those prototype issues, run a longer paired follow-up
   (`build_submission(seconds=60, seeds=(0,1,2), game_fps=20)`).
4. Keep exact uploaded notebooks frozen separately from current source. Preserve
   attribution to the public starting notebook and the original sample solvers.
5. Run the experiment's tests explicitly; the main repository gate excludes
   `experiments/` by its existing configuration. No checks were weakened here.

### V3 completed: retain as exploratory evidence

All 30 real-model episodes completed. See
[runs/budgeted_v3/version2/RESULTS.md](runs/budgeted_v3/version2/RESULTS.md).
Budgeted versus legacy functions: 1 progress gain, 4 losses, 5 ties. Do not
promote this bundle as a general improvement. Supervisor calls fell 40 to 31
and CLEF calls 1626 to 1007; neither is a GPU energy measurement. Median of
episode CLEF latencies increased 130.9 to 304.2 ms. Tick gaps stayed <=0.202 s.

Budgeted had 11 failed replies/plans: eight missing required contract fields,
two invalid-code replies, one invalid option-field reply. Legacy functions had
eight combined errors/rejections, seven involving out-of-range grid columns.
Budgeted Snake seed 1 activated no supervisor plan. Guard checks rejected 680
candidates; there were 313 wait choices, 618 function executions and 305 leased
ticks. Counts alone cannot establish why reward changed. Follow-up should first
check repair feedback for reply-validation errors and whether guards / lease
expiry neutral inputs impede play; these are hypotheses, not proven causes.

Qwen became ready after about 862 seconds, followed by CLEF loading. This
synchronous development startup does not establish compliance with the official
13.5-minute rerun startup budget. No official submission or 0.429 improvement.

Confirmation protocol: freeze code/configuration first; repeat each fixed
(game, seed, arm) >=3 times, preferably 5, rotating arm order. Preserve timing,
actions and error logs. Report score mean, sample SD, range and paired score
differences per game/seed. Keep environmental seed variation separate from
repeat variance; pool neither raw units across genres nor select best-of-three.
Pass@3 is appropriate only for a separately defined binary success criterion.


## Post-V3 six-failure repair bundle

Implemented coach rejection feedback (same-poll collection included), complete
contract example and opt-in schema transport, authoritative skill capability
precheck, screenshot palette/query geometry, persistent detector/tool-loss
replanning and wait diagnostics, and CLEF prefetch before lease handoff.
Legacy coach request byte-equivalence still passes. Prefetched actions must pass
fresh availability checks; absent decisions release inputs after expiry.

55 experiment tests pass. Both-model-mocked browser smoke: 40 ticks, 33 function
executions, 21 leased ticks, 10 prefetches, 16 CLEF requests. Saved separately in
runs/repairs_v4/mock-browser-results.json; old smoke and V3 GPU evidence preserved.
No real-model score exists for this revision. Schema transport is opt-in pending
endpoint compatibility confirmation; default remains JSON object plus semantic
validation. No local GPU was used. Need matched Kaggle repeats before promotion.


## V4 repeated GPU follow-up launched

Frozen notebook, metadata, protocol and content hashes are in
`runs/repairs_v4/repeated_gpu/`. Uploaded private Kaggle version 1:
https://www.kaggle.com/code/cbarkinozer/gga-repairs-v4-repeated .
90 episodes: three fixed-seed repeats × two seeds × five games × three arms.
45 seconds per episode, 20 FPS / target 5 Hz; launch helpers and optional schema
transport off. Arm positions balance within each fixed seed across repeats.
Separate repeat directories preserve screenshots. Existing V3 artifacts untouched.

New strict repeated summary reports per-game/seed progress and failures mean,
sample SD/range, and paired progress differences; duplicate/unmatched episodes
are rejected. This is end-to-end variation, not Pass@3. No frozen V3 budgeted
arm: do not claim isolated repair effects. No score yet; successful upload does
not establish model startup or completed evaluation. No local GPU inference.
New tests passed, benchmark suite 10/10, CLEF suite 30/30, root gate 4/4.


## 2026-12-28: V4 repeated evaluation completed; competition candidate

Kaggle `cbarkinozer/gga-repairs-v4-repeated`, version 1, completed all 90
episodes: 30 per arm, five games, two fixed seeds, three repeats. Raw results,
paired mean/sample-SD/range tables, GPU preflight, notebook log and submission
artifact are preserved in `runs/repairs_v4/repeated_gpu/version1/`.

Budgeted versus prompt-only has higher mean progress in 5 of 10 game/seed
settings and ties in 5. Versus functions it wins 4, loses 5, ties 1. This does
not establish general superiority. Pong favors functions (3.667 mean progress
for each seed versus budgeted 3.333/3.000); budgeted shows gains in some Snake
variants. Repeated identical configurations vary: budgeted Snake seed 1 spans
0–3 progress. Three repeats have limited precision; native real-time timing and
model randomness remain uncontrolled. Do not pool raw scores across games,
call this Pass@3, infer causal improvement over V3, or claim an official score.

User authorized an official competition submission on 2026-12-28. Selected the
existing function-based competition adapter in frozen notebook version 1,
rather than promoting the unproven budgeted variant or selecting lucky single
runs. There is no unique statistically established overall winner. The notebook
retains inherited public practice solvers/start wrapper; custom benchmark
numbers are not predictions of official score. Official 13.5-minute startup
compliance remains unresolved. Submission receipt/status is recorded separately.

Official submission accepted: **60620626**, 2026-12-28 15:44:21 UTC, frozen
`cbarkinozer/gga-repairs-v4-repeated` version 1, `submission.parquet`. Status
PENDING at first check; no score yet. Kaggle reports zero submissions remaining
today. Receipt: `runs/repairs_v4/repeated_gpu/version1/submission-receipt.json`.


## 2026-12-29: official submission failed; no score

Single-submission CLI query (`kaggle competitions submission 60620626`)
confirms `COMPLETE` with an error: inference server disconnected unexpectedly
or a request timed out. The list/CSV endpoint omitted error_description. COMPLETE
means terminal status, not successful scoring. Always inspect single-submission
error details before reporting success. No public/private score was produced.

Startup is a concrete unresolved blocker: frozen V4 commit log records Qwen ready
at notebook 1177 seconds (~19.6 min) and both models loaded near 1359 seconds
(~22.6 min). Competition rerun sets SERVE_AT_S=810 seconds, waits for Qwen, then
raises if not ready, before loading CLEF and before starting GGAInferenceServer.
Thus a similarly timed rerun cannot reach its inference server. This is a strong
startup failure hypothesis, not a verified official traceback; request-time or
other rerun errors remain possible. The 5467-second development serve timestamp
includes the 90-episode benchmark, which is correctly skipped under RERUN and
is not evidence the official run executed those episodes.

Next repair must decouple timely server startup from model loading, maintain a
working fallback while models initialize, propagate initialization errors, and
validate through the official gateway with competition rerun settings before
another submission. Raising the development timeout does not fix the official
startup deadline. No code change or resubmission made during this diagnosis.


## 2026-12-29: V5 early server startup repair

User authorized repair and another official submission. Private notebook
`cbarkinozer/gga-hybrid-early-server-v5` version 1 uploaded at 03:29 UTC.
Source: `runs/startup_v5/notebook.ipynb`; builder `clef/build_startup_submission.py`
starts from immutable V4. Every embedded existing player module and prompt is
byte-identical; only `clef/startup.py` is added. No repeated games run at startup.

A daemon loader installs the cached CLEF packages, waits/warms Qwen, loads/warms
CLEF, then publishes the hybrid class. The inference server starts independently
and uses original UNSTICK commands through the original Qwen compiler at one
probe per game second. Probe calls never poll/warm the model manager. On loader
failure, stack/error is recorded in hybrid-startup.json and fallback continues;
commit validation fails so this cannot silently pass as a working hybrid.
Handoff releases inputs once before using the unchanged function-based player.
Original menu/start wrapper and four sample solvers remain intact.

Official server source was inspected from the competition data: its constructor
eagerly creates Agent; readiness ping does not call step. Non-rerun run_local_gateway
only emits placeholder submission.parquet, so a successful Save & Run is not a
full gateway test. V5 commit explicitly checks actual official predict observation
reconstruction, serialization, protocol validation, startup fallback (<1 sec),
then waits for both real models/warmup and exercises supervisor + CLEF through
the same endpoint. startup-validation.json must pass before another submission.
This is not a complete gRPC gateway game; official rerun remains the final check.
Early fallback can cost progress during initial games; startup optimization is
still useful even when the server itself starts on time.

Validation before GPU launch: 33 CLEF tests passed (including loading failure,
nonblocking fallback, once-only handoff, game resets, frozen source preservation
and notebook-cell compilation). Root gate 4/4 passed. No local GPU inference.

V5 live logs confirm `EARLY_SERVER_READY 103.91566920280457` seconds and the
official placeholder artifact written. CPU-only follow-up checked 20 inherited
probe actions against actual competition protocol.validate: all accepted (the
Python 3.9 test environment cannot import slots dataclasses, so this check used
the repository uv Python with numpy/Pillow; no model was loaded locally).

A detached local watcher carries the authorized resubmission through Kaggle
completion: `/tmp/gga-v5-submit-when-validated.py`; PID/status recovery metadata
`/tmp/gga-v5-resubmission-watch.json`, log `/tmp/gga-v5-resubmission-watch.log`.
It checks status every 45 seconds, downloads version 1 small artifacts only,
requires server <810 sec, fallback <1 sec, both models ready and positive CLEF/
coach calls, then submits version 1 once. An intent/receipt file prevents
automatic duplicate submissions. It saves receipt/outcome in
`runs/startup_v5/version1/`, commits that run directory and attempts git push.
A failed kernel/validation stops without submission. Never start a second
watcher or submit manually without checking its process, log and receipt first.
At handoff to the watcher, kernel was RUNNING and no new submission existed.


## V5 version 1 smoke failure; version 2 recovery-path validation

Version 1 completed actual model initialization at 1662.264 sec (~27.7 min),
with early server ready at 103.916 sec, but failed its development smoke. The
smoke directly called coach.future.result and raised a semantically rejected
proposal (invalid or duplicate option name). Live Coach.poll already catches
that ValueError, records an error, retains the current player and continues.
No automatic submission was made; watcher correctly stopped at kernel ERROR.
Frozen version1 now includes its original notebook, metadata, manifest and logs.

Version2 changes only the smoke test: require an independent real supervisor
setup reply of {} (validated by the unchanged semantic validator), then wait
for coach completion and let the NEXT official predict consume rejected
proposals through Coach.poll. HTTP/runtime errors and timeouts still fail.
Require consumed supervisor events, positive CLEF/coach calls, legal endpoint
replies, real CLEF inference, successful startup and both warmed models. Record
accepted/error supervisor events rather than treating a recoverable model
proposal rejection as a server crash. This tests operational recovery; it does
not claim every generated plan is correct. Player, validator and prompts are
unchanged. Added regression proves an invalid/duplicate name is rejected and
logged while CLEF still emits a compiled ArrowLeft action with plan version 0.
All 34 CLEF tests pass. Root gate pending at preparation.

Version 2 root gate passed 4/4; uploaded to the same private kernel. The
conditional watcher now targets version 2 only, adds supervisor_protocol_valid
and consumed supervisor_events checks, and preserves version 1 artifacts.
No new official submission exists yet; the prior watcher correctly stopped.


## Official V5 result: 0.255 public

Single-submission query confirms 60647540 COMPLETE with public score 0.255 and
no error. This establishes a scored end-to-end hybrid submission, not improvement.
It is 0.174 below the original source notebook's reported 0.429. The baseline
was not reproduced under matched conditions; cannot attribute the full gap to
CLEF, estimate its causal effect or claim only a small regression. Startup
fallback (both models took substantially longer than the early server),
adapter differences and gameplay policy all remain candidate explanations.
No per-game evaluation data obtained; do not diagnose a specific cause from
the aggregate alone. User reports rank in the 2000s; not independently verified.
Best next comparison is an unchanged original baseline under the same attached
inputs/runtime, followed by matched hybrid ablations. No further submission
authorized by this result update alone.


## Public release: clear hypothesis, 0.255 result, full upstream credit

User explicitly requested public sharing with concise readable code and ethical
reporting despite no improvement. Published reading edition via Quick Save
(no new GPU run or competition submission), notebook version 3. Renaming the
title changed Kaggle's slug: canonical URL is now
https://www.kaggle.com/code/cbarkinozer/gga-qwen-clef-function-player-0-255
(previous gga-hybrid-early-server-v5 URLs may 404; frozen records retain the name
used when submitted). Scored version remains 2 / submission 60647540 / 0.255.

Reading edition has a 588-word introduction, small core-loop excerpt, role and
result tables, credit table, collapsed historical notes and infrastructure.
No new algorithm implementation or score is claimed. It explicitly says the
upstream already used actor/coach and generated controllers. Our experimental
addition is CLEF selection over supervisor-defined skills/functions. It reports
the 0.174 gap, unmatched baseline, one official run, inherited four practice
solvers, absence of demonstrated speed/energy/generalization benefits, the
32.9-minute development model readiness and early fallback limitation, and the
negative/mixed V4 budgeted result. Credits retain source comments and historical
markdown, including ozertuu, nihilisticneuralnet, lightningv08, huikang, dfranzen,
kindasomethin, kozykappa, Tufa Labs/Duck, Pennyroyal and Cloudflare. Third-party
licenses/notices remain with their respective material; no blanket relicensing.

Own CLEF cache kernel made public via Quick Save version 2, with original source
unchanged, pinned public CLEF revision and license download retained. Confirmed
public metadata and existing completed outputs still available. No weight
redownload, GPU run or external messages/forum post. No credentials published.

Pulled remote scored v2 and matched executable cells to local frozen notebook;
archived exact notebook in runs/startup_v5/version2/. Public builder preserves
all 26 executable cells in order byte-for-byte, with only prose and cell
visibility changes. Pulled published v3 back from new slug and rechecked code,
empty outputs and public visibility. Extracted public/src files are byte-identical
views of embedded code, not claimed standalone replacements for the full stack.
Public manifest records source hashes and result provenance. Updated stale
experiment overview/HYBRID/provenance claims. Publication credential-pattern
scan passed. All 35 CLEF tests pass, including notebook-cell compilation and
source/attribution preservation. Root gate passed 4/4 before release; repeated
after canonical-slug builder adjustment.

Final root gate after canonical-slug adjustment: 4/4 passed; git diff --check passed.


## 2026-12-29 benchmark audit: metric calibration and concrete failures

User requested a grounded review of public benchmark scores and our successes/
failures before selecting a 70–80% target. Full audit, machine-readable V4
per-game statistics, scoring references and CPU screenshots are preserved at
`runs/benchmark_audit_2026-12-29/`. No policy/source changes, GPU model run, new
official submission or public notebook update in this audit.

Our development Breakout/Pong/Snake examples are NOT the four official practice
games. V4: 90 episodes, 45sec20FPS5Hz, helpers off, six episodes/game/arm.
Function Pong totals22 returns3 misses => observed88%, yet proxy mean18.33%
because scorer arbitrarily divides returns by20. That proxy is not competence,
completion or win rate. At20FPS a normal sustained Pong rally has ~13sec round
trips; episode length/physics limit raw counts. Earlier60FPS60sec pilots cannot
be causally compared with V4. Functions mean progress: Breakout0.167 bricks,
Pong3.667 returns, Snake1 best apple, reversedSnake0.167, lethalSnake1.5.
Budgeted has modest variable gains on some Snake variants, not general progress
improvement. Edge Snake has ~7–8 deaths/45sec. Wrapping survival alone is weak.

Strongest Breakout evidence: actual ballRGB211 vs generated255/tol40 (3/6final
function plans). Actual screenshot diagnostic using original controller finds
zero small255/tol40 targets after launch but detects211/tol20 ball. Stationary
ball is not rendered: visible-stationary launch guards can deadlock even after
color correction. Budgeted Breakout has1667 candidate guard rejections,814/1350
no-tool ticks,28 function executions,0bricks; fewer deaths is not improvement.
Other tolerances50/60 also fail, so calibration alone is not a full causal story.
Snake25x25 exceedsgrid_path12x12bounds:18activation rejections, plus runtime API
misuse. Functions:9coachreply errors+20activation rejections; budgeted16+3.
Budgeting reduces calls but median-of-episode CLEF latency280ms vs129msfunctions.
Scheduling still~4.98Hz, maxgap.202sec; no newmodeldecisioneverytick implied.
Legacy feedback only saves final observations/recent8events, preventing full
trajectory reconstruction. Need timestamped proposed/selected/executed traces.

Kaggle public16games includes4practice games. Conditional accounting: if four
inherited solvers each scored1, they alone yield.250; observed.255 then implies
other12public mean~.0067. Their actual scores are unknown; not a reconstruction
of hidden results. Thus official.255 does not establish substantial CLEF
contribution. Original0.429baseline still unmatched. Organizers' public results
JSON is an initial-release Nov21snapshot,32game Prime-harness evaluation; best
listedLLM.3323, decision.0595, noCLEF/DS1214. Do NOT directly rank our16game.255
against those. Site says optimal-reference scale; Kaggle prose says human
baseline; attached scorer uses configured floors/references. Registry enables
explicit70–80%targets: OffLine547–625rawscore; Cavebots420–480survival sec;
Asteroid4032–4608dollars; Blarglike632–722rawscore. OffLine is a candidate for
subsequent isolated hybrid testing with inherited solver DISABLED, not a
measured success. First repair perceptual/launch diagnostic with frozen controls
and compare idle/controller-only/hybrid under identical budgets/mechanics.


## Small visual decision-controller hypothesis: source verification

User proposed d1-2B/600M reactive player plus occasional VLM guidance and asked
about simultaneous controls. Correct prior framing: decision models can answer
multiple questions/multi-select; single-choice menus can also contain composite
actions. CPU check confirms current check_command/parse_program accepts
`hold ArrowRight Space` as one hold with two keys. Our original raw six-action
menu omitted such combinations; no inherent model/executor prohibition.

Reviewed model cards and AutoPILOT site. d1-2B is1.92B, supports visual/video
state and multiple typed answers; sensible first candidate, not a proven gaming
winner. 600M is a speed challenger with unpublished latency on its own card.
NitroGen is493M image-to-gamepad, documented input lacks teacher text; not a
drop-in instruction-conditioned keyboard/mouse agent. Game2Player4B generates
action tool calls, not a zero-token decision model. Jev-Vision0.8B community
checkpoint is not established as leaderboard Jev1.14. Keep distinction between
checkpoints d1.2/d1.2-ultra and newer d1 releases; scores do not transfer by name.

AutoPILOT's68.6vs38.3 AFK result supports generated closed-loop code, not proof
of a small neural student+teacher. Site still says code coming soon. Reuse its
controller approach as a reference arm rather than treating it as student-policy
evidence. Compare standalone, initial teacher guidance, and failure-triggered
guidance; evaluate one game first, fixed budgets/repeats, vision only. No new
model loading/training/submission authorized or performed in this research turn.

Important demo caveat: inspected LiquidAI/system-one-arcade game/web/pong.js.
Pong policy receives text state derived from internal coordinates; JS computes
wall-reflected arrival and describes where to move, then stops the paddle at
that computed target. It is not a pure screenshot-to-action evaluation. This
does not invalidate decision models or other demonstrations. Source:
https://huggingface.co/spaces/LiquidAI/system-one-arcade/blob/main/game/web/pong.js
Primary model sources: https://huggingface.co/LiquidAI/d1-2B ;
https://huggingface.co/LiquidAI/d1-omni-600M ; https://huggingface.co/nvidia/NitroGen ;
https://huggingface.co/game2player/Game2Player-4B ;
https://huggingface.co/IntelligenceLab/Jev-Vision-0.8B ;
https://autopilot-harness.github.io/ . Future model tests stay on Kaggle/Colab;
Mac Mini GPU remains occupied. Teacher hints condition inference, not online
weight updates; behavior cloning is a separate later experiment.


## User research context incorporated — 29 December 2026

User supplied an expanded literature/benchmark/model survey and requested
retaining useful context. Curated source-linked research map saved at
`research/2026-12-29-literature-notes.md`. Source-reviewed statements, author
reports, unverified detailed tables and our untested proposals are distinguished;
no paper/model scores are treated as measurements of our architecture.

New December 27 GG Agents paper establishes a separate 100-game study. Keep it
separate from Kaggle32 and older website32 snapshot. TORSI has an important
observation mismatch: structured state, not raw pixels, and teacher revision
between attempts rather than during play. Full details/links are in the map.
GameScaling-S3 is now a high-priority complementary candidate to d1-2B; preserve
its native history/template/action-chunk contract before measuring it.
P2P's supplied live integration is Windows/Recap, so browser use needs an adapter.

Proposed first screen: GameScaling-2B-S3 vs d1-2B, plus controller-only reference;
smaller checkpoints later. Separate initial guidance, live teacher interventions,
between-attempt instruction improvement, generated code and weight training.
Do not assume all components help when combined. One executor must own inputs;
neural policies, controllers and macros need explicit versioned mode handoffs.
Test33ms action substeps against our50ms frame grid, continuous holds, action
validity, actual latency and teacher GPU contention. No code changed, models
loaded, GPU jobs started, training run, publication or submission in this turn.

## Public practice optimization started — 29 December 2026

User requests sustained hypothesis/experiment/interpretation loops and a 70%
public benchmark target. Initial focus explicitly announced: official Off Line,
10-minute episodes, normalized >=0.70 (raw >=547 / reference781), at least three
repeats. This is one-game performance, not a four-game aggregate or completion
rate. Its fixed course means repeats measure runtime variation, not new courses.

Isolated implementation: `gga-skills/focus/`. Published/scored hybrid untouched.
CPU cache job `cbarkinozer/gga-small-actor-cache` v1 completed: pinned d1-2B and
GameScaling-2B-S3 plus Transformers5.19 offline wheels. No local inference.
Initial study uses d1-2B native `system_one` image decisions, separate axes that
permit simultaneous keys, a restart question, and bounded 200ms programs with
explicit release. Only screenshots/public brief/action history reach the actor.
Official `gga.Game` evaluator alone reads scores after stopping; no inherited
solver or DOM/state observations. Record timestamped decisions, probabilities,
latency, refusals, sampled screenshots, frozen official score and renderer stats.
A one-minute plumbing pilot precedes three ten-minute repeats.

Three CPU adapter tests passed; all18 axis/restart combinations accepted by the
actual official protocol. Root gate4/4 passed. GPU study v1 failed before setup:
cache output still uploading, so Kaggle rejected the source attachment. No game
ran and it is not a gameplay failure. Re-pushed v2 after cache COMPLETE. Pending
live model/benchmark results; 70% has NOT been achieved or measured yet.

Study follow-up: official `render_stats` is a property; corrected the evaluator
serialization and pushed v3. Added a CPU integration double that verifies scores
are accessed only after stop and properties serialize, plus image-only actor
state boundary. Four focus tests pass, root gate4/4 passes. v2 is diagnostic-only
because its post-pilot result serialization will fail. v3 retains the fix.
Observed v2 live inference samples:28–41ms, 100decisions/20game seconds. These
are samples, not final latency percentiles or a measured gameplay improvement.

First actionable finding: v2pilot299decisions, zero refusals, median inference
41.35ms; every decision includes Space. At20s and40s screenshot shows start menu
with highscore13. Continuous Space does not create another keydown event after
death. Program replacement at its final release boundary can keep it held.
Hypothesis H1: pulse restart for1frame, release Space for remaining3frames while
preserving movement keys. Implemented, unit assertions cover early release;
v4 pushed. v3 is retained as an uncorrected input-adapter reference. Its raw
score is pending; highscore13 from pixels is diagnostic, not official scoring.
Evidence archived in `runs/offline_focus_2026-12-29/diagnostic-v2/`. Four focus
CPU tests and root gate4/4 pass. Git push still blocked by missing HTTPS auth.

Public reader caveat confirmed from participant `gga/readers/__init__.py`: all
readers are withheld, READERS={}; only trusted competition gateway has them.
v3/v4 GPU studies therefore produce null scores and are not valid score runs.
Our new evaluator-only reader pins Off Line script SHA256
9a5bdb2ef5087c8f4d6561299d996147952642ac4634053018e41733282cce30 and
reads floor(score/10), not localStorage highscore. It changes no game mechanics.
The omitted pause helper is supplied as identity/no-input-script for this public
proxy. Labels explicitly distinguish participant proxy from official verifier.
New study fails closed on null scores. Updated GPU push blocked: maximum two
batch GPU sessions (v3 and v4). They finish finite scheduled episodes; no further
GPU jobs launched. Do not count unscored runs as zero or claim official results.

CPU controller-only ablations use the actual public bundle/official Game20fps
and Playwright1.60 Chromium148. Mac rendering now explicitly SwiftShader software
(renderer confirmed); no local models loaded. Early CPU plumbing failed on
missing newest Chromium and NumPy int64 diagnostics; corrected/pinned before
valid measurements. New color-perception reference, not inherited solver:
- CVv1,60s,seed0: raw18, normalized0.023047,299decisions, valid reader/no crash.
- CVv2,60s,seed0: raw81, normalized0.103713,299decisions, valid reader/no crash.
H2 fix: images precede previous input; compensate scheduled movement before
choosing the next command. Also track black healthbar top rather than mistaking
particles for player. These bundled changes improve one matched short pilot;
not repeated evidence, not neural improvement, and not 70% target achievement.
Artifacts saved under runs/offline_focus_2026-12-29/cv-v1 and cv-v2.

H3 running: replace greedy one-axis waypoint selection with 2D finite-horizon
health/line/potion path planning. Algorithm inspired by supplied original
notebook cell33 (Off Line DP solver); our separate perception/executor/controller
ablation. Attribution retained in route docstring. Never claim this as proof of
neural actor superiority. Source also reveals Off Line's fourKeyController
zeroes the other velocity axis on key press: simultaneous-key support in GGA
is not the same as actual diagonal movement in every game. The d1 action-space
prompt needs a game-specific exclusive-axis variant in a later scored test.
Eight CPU focus tests pass; latest root gate running after planner addition.

H3 pilot completed: CVv3 horizon planner,60s,seed0: raw344, normalized0.440461,
299decisions, no errors/input timeouts,58.1s playing (initial start excluded),
software renderer speed0.999. Survived the pilot; configured game theoretical
60s score ceiling is approximately360, so target0.70 cannot be reached in this
short pilot. This is not a 44% completion rate. Three full10minute repeats are
next, with this exact source frozen. Source uses a measured falling velocity,
visible health, 20frame receding horizon and5 single-axis primitives; adapted
DP principle explicitly attributed to the supplied original notebook. Eight
focus tests pass and root gate4/4 passes. No neural improvement established.

CVv3 frozen confirmation running from source commit0cd894c, copied unchanged to
/tmp/gga-focus-cv-v3-frozen; three10minute episodes, output
/tmp/gga-cpu-confirm-v3, process log/tmp/gga-cpu-confirm-v3.log. Do not alter this
code during confirmation. It survives past100s in repeat0; final score pending.

Prepared next neural screen: evaluator proxy, restart pulse, same pinned d1-2B,
matched seed0 one-minute pilots for (joint axes, minimal instruction) versus
(exclusive movement, explicit visual/mechanic skill hints). This is a bundled
action-space+guidance change, not an isolated factor estimate. Stop long repeats
if neither pilot clears0.25; otherwise winner gets three10minute repeats.
Model never sees evaluator scores. Nine focus tests and root gate4/4 pass.

Confirmation scheduling: added only --seed-start to CPU runner; controller remains
byte-identical to0cd894c. Seed0 continues /tmp/gga-cpu-confirm-v3. Seeds1 and2
now run separately in /tmp/gga-cpu-confirm-v3-seed1 and -seed2 to reduce wall time;
logs are corresponding .log files. Once seed0 completes, stop its redundant
sequential continuation, preserving seed0 result. Check game speed/deadlines for
all three before pooling. At100.2s seed0 screenshot shows571 (>=547), provisional
pixel evidence only; final frozen proxy score remains pending.

Guided d1 screening source frozen from5bfb5d2 into/tmp/gga-neural-screen-v5.
Private Kaggle push retries every45s while GPU session limit2 is occupied, up to
30 attempts; log/tmp/gga-neural-screen-push.log. Only one successful push allowed.
Process sessions: confirmation seed0 95857, seed1 82405, seed2 20516; push retry
61548. New CLI seed offset leaves policies/prompts unchanged; root gate4/4 passed.

Latest checkpoint: seed0 full10minute confirmation COMPLETE: raw758,
normalized0.9705505762;600game seconds, speed1.0,2999decisions, no driver/error/
input timeout. Stopped process95857 only after this saved result, because its
sequential repeat1 would duplicate the independent seed1 already running. Its
partial repeat1 is discarded and must never be pooled. Seeds1 and2 independent
jobs82405/20516 continue, ~426s game time when last checked.

Original supplied notebook cell33 solver, same public source seed0/60s/software
render/proxy: raw285 (normalized0.364917),299decisions, speed0.998, no errors.
New CVv3 pilot344 is better in this one short comparison; concurrent machine
load differed, no repeated superiority claim. Both are code controllers. New
CVv3 uses its own perception and simplified forecast, adapted DP principle.
Evidence archived under original-pilot and confirmation/repeat-0.

Confirmation COMPLETE, all three full10min seeds: raw758/771/748,
normalized0.970551/0.987196/0.957746, mean0.971831. All >=0.70; all600game seconds,
render speed1.0,2999decisions, no refusal/error/input timeout/wall cap. Decision
receipt p50 10–11ms,p95 13–15ms; actual observation-to-actuation p50/p95 both200ms.
See runs/offline_focus_2026-12-29/FINDINGS.md and confirmation/summary.json.
Full traces compressed and selected screenshots archived. Perception lost player
118/114/137decisions; next opportunity, no change to confirmed source. Public
proxy, fixed-course, code-only limitations explicit. No generalist/neural or
Kaggle leaderboard improvement established. All local confirmation jobs ended;
only neural push retry61548 and filtered watcher66698 remain active. Original
unscored GPU v3/v4 still finish their finite schedules; next scored d1 study
waits for the two-session limit. Do not submit or publish anything automatically.

Neural screen started successfully as Kaggle private kernel
cbarkinozer/gga-off-line-actor-study-v1 VERSION5 (push attempt21). Push process
61548 exited0. Filtered live watcher66698 writes /tmp/gga-neural-live.log and
screenshots under/tmp/gga-neural-live; it strips image base64 from displayed logs.
Prepared source is frozen5bfb5d2 in/tmp/gga-neural-screen-v5. Kernel has the score
proxy, one-frame restart pulse, paired short joint/exclusive-guidance screens,
and0.25 gate before any10minute repeats. Wait for actual result; do not infer
neural performance from code-only confirmation. Old unscored v3 finished; v4
finishes separately. Core confirmation committed e2e181f; source/status docs
ready for automatic compaction recovery. Next actions: inspect filtered live
logs, archive V5 result JSON, interpret two pilot scores, commit final findings.

V5 scored neural screen COMPLETE: joint axes raw47,normalized0.060179;
exclusive movement + explicit visual/mechanic hints raw45,normalized0.057618.
Both60s,seed0,299decisions, no invalid outputs/refusals/driver errors, speed1.0.
Inference p50 42.34/43.81ms; observation-to-reply p50 43/45ms. No demonstrated
improvement; long repeats correctly stopped below predeclared0.25 gate.
Traces show restart predicted in ALL299decisions in both arms. Joint moves left
168times; exclusive uses only neutral282/up17. This motivates testing action
semantics/input relevance rather than blaming rate limits or transport.
Archived d1-v5/results.json and compressed action traces.

H4 running as private kernel VERSION6: same model/images/evaluator/seed/duration,
exclusive action schema with detailed, distinct criteria explaining screen-axis
changes and applicable visible situations; restart question asks specifically
for visible menu text, excluding previous Space mentions. This is a bundled
semantic description/restart clarification change. Canonical SCREEN_MODES stays
joint/exclusive; generated /tmp/gga-neural-screen-v6/study.py changes only that
configuration to semantic-only. Prior joint/exclusive question JSON and gameplay
instruction strings verified byte-identical against frozenV5. Nine focus tests
and root gate4/4 pass. Filtered live watcher92847 logs/tmp/gga-neural-live-v6.log;
raw filtered frames under/tmp/gga-neural-live-v6. Model ready105.57s. Await actual
pilot score; no semantic-arm improvement assumed.

FINAL H4 result, V6 COMPLETE: semantic arm raw47,normalized0.060179,299decisions,
no refusals/invalid outputs/driver errors/input timeouts, render speed1.001.
Inference p50 43.49ms,p95 44.54ms; decision-receipt p50 44ms. Restart selections
fell from299/299 in earlier arms to23/299, but total score did not improve.
Choices: neutral186,down74,up16 plus23restart-containing decisions; no horizontal
movement. Semantic descriptions fix a specific behavior without establishing a
gameplay gain. Below0.25 gate, so no long neural repeats. Artifacts d1-v6 with
source manifest, V6 sourcecommit4b838b3. Nine focus tests/root gate4/4 passed after
last code change; baseline question JSON/instruction text byte-identical.

All local workers/watchers ended and Kaggle V4/V6 verified COMPLETE. Core target
is met for ONE public practice game and code-controller path only:97.18% mean,
95.77–98.72% range over3x10min. Same fixed course, custom evaluator proxy, no
neural/teacher improvement demonstrated; no official Kaggle score or generalist
claim. Final evidence and reproduction scope in FINDINGS.md. GameScaling cached
but untested. Do not treat earlier null-score GPU jobs as zero or compare short
neural pilots directly to full10min controller scores. No new submission or
publication. GitHub HTTPS push remains unavailable; commits are local.


## 30 Dec 2026: all four public games

The unchanged notebook solvers clear 0.70 on every public game over full
10-minute runs (proxy scores; no evidence about unseen games). See
runs/public_all_2026-12-29/FINDINGS.md.

## 30 Dec 2026: generalisation track (observations so far)

Goal (user): a player for games it has never seen. Fundamental skills are fine;
per-game code is not. Intended shape: small fast vision decision model as player,
slower image/video teacher giving hints (more when stuck), shared ability library.
The four public games are practice games now: `gga-skills/focus/explorer.py` was
developed while looking at them, so they are not held-out evidence.

Generic explorer, 10 min, seed 0 (participant score proxies, explorer / random):
Asteroid Capitalist 0.198 / 0.075; Blarglike 0.003 / 0.003; Cavebots 0.605 /
0.111 (idle alone 0.157); Off Line 0.029 / 0.035. Seeds 1-2 still running.
- Observation: menu passing and input coverage help on two games; screen-change
  heuristics do nothing for goal-directed play (Blarglike, Off Line).
- Observation (2-min pilot): animated menus defeat "screen stopped changing";
  a held mouse button never registers as a click.

Vision probe, Kaggle T4, 12 frames, image / blind (commit of this note's parent,
`gga-skills/focus/runs/vision_probe_2026-12-30`):
- Reflex-1 (text-trained LoRA on Qwen3.5-0.8B): game kind 12/12 / 3/12, menu vs
  gameplay 10/12 / 8/12, PLAY button 11/12 / 10/12, 0.25 s per call. It does use
  images; menus and buttons are barely above the majority answer (8/12, 10/12).
- d1-2B: 11/12 / 3/12, 12/12 / 4/12, 12/12 / 2/12, 0.95 s per call. The earlier
  live study measured ~43 ms; the difference is unexplained.
- GameScaling-0.8B-S3: ~6 s per action, no-op on all 8 frames. `causal_conv1d`
  was missing and the prompt may be wrong, so it is not ruled out.

Conclusion: reading a screenshot is not the blocker for either decision model.
Whether they can play is untested.
Next hypothesis (H-player): with the same generic skills, a decision model that
chooses skill/direction/target from the screenshot beats the model-free explorer;
teacher hints add more, mostly when stuck. Record failure types: never passes the
menu, does not find what it controls, ignores goal/hazards, reacts too late,
repeats when stuck, ignores the hint.

Generic explorer, final 10-min batch, seeds 0-2, 24 runs, no errors (mean proxy
score, explorer / random): Asteroid Capitalist 0.199 / 0.078; Cavebots 0.670 /
0.213 (idle 0.157, one run); Blarglike 0.003 / 0.003; Off Line 0.036 / 0.032.
Conclusion: menu passing plus input coverage is worth something on two of four
practice games; on the other two the heuristics are no better than random.

User hypothesis (30 Dec): once the system works, its ceiling is the strategist's
strategy ability, bounded by spatial reasoning. Frontier models show the limit
(user names GPT-6.3 Astra; spatial lead not verified) but the system should be
optimised with open models. Jev (closed, hosted) is a possible decision arm.
Test: same player and seeds with no hint / open teacher / frontier teacher /
human hints, plus a labelled spatial question set on screenshots (where am I,
where is the hazard, which way to the goal).

Player study 1 (Kaggle, 3 min, seed 0, REAL timing), explorer / Reflex-1 / d1-2B:
Asteroid Capitalist 0.170 / 0.047 / 0.000; Blarglike 0.003 / 0.000 / 0.000;
Cavebots 0.291 / 0.000 / 0.000; Off Line 0.018 / 0.041 / 0.070.
- Correction: the harness is NOT "wait for the agent". The game runs on a virtual
  clock that does not stop for replies. d1 made 34 decisions where the explorer
  made 899, so this run mostly measured latency (full 1600-wide frames).
- Both models gave near-constant answers (Reflex: right/up; Cavebots always
  "menu"), so the in-game questions do not yet track the screen.
- Change: `--paused` patches the driver so the game waits (diagnostic, not the
  official timing), and screenshots are shrunk to 768 px. Runs
  `gga-player-paused` and `gga-player-hint-paused` (teacher Qwen3.5-4B) pushed.
- `gga-skills/focus/monitor.py WORK_DIR` writes a live status page with traces.

## Failure analysis, 30 Dec 2026 (`gga-skills/focus/analyze_failures.py`)

Noise first (10 min, 3 seeds, explorer vs random): Asteroid 0.199±0.004 vs
0.078±0.004, Cavebots 0.670±0.070 vs 0.213±0.091, Blarglike 0.003 vs 0.003,
Off Line 0.036±0.011 vs 0.032±0.003. **On Blarglike and Off Line the explorer
is no better than random.** 3-minute single-seed runs cannot separate small gaps.

- **Constant answers (3 min, real timing).** Reflex: Asteroid horizontal "right"
  100%, Blarglike "down" 100%, Cavebots identical on every question. d1:
  "stay"/"down" about 100%. Constant answers on a frozen screen are expected, so
  stuck screens inflate this; check per frame on the full paused traces.
- **Menu skill (verified on one frame).** Cavebots "Defeat! / OK": Reflex said
  menu (correct), but `explorer.regions` returned one spot, (0.50, 0.52), inside
  the stats panel. The OK button (y 0.61-0.72) is never clicked. The dim border
  is the likely cause (edge threshold 14), not yet tested.
- **Menu wording (user's list, for consideration only).** Two kinds: whole-screen
  prompts ("press any key", "tap to continue": any key or click) and button
  labels (Play, Begin, Resume, OK, Got it ...: must click the label). The second
  needs text reading (OCR) or a better button detector. "Load Game" and similar
  can lead into sub-menus, so words need a priority order.

### Outline button finder (`explorer.outlines`), 30 Dec 2026

On three saved screens (Asteroid PLAY, Cavebots PLAY, Cavebots Defeat OK) each
button is now clicked by the 3rd click; before, PLAY on Cavebots and OK were not
among the candidates. Explorer, 10 min, seeds 0/1/2, before then after:
Asteroid 0.199±0.004 then 0.191±0.011; Cavebots 0.670±0.070 then 0.794±0.187
(0.755, 0.630, 0.998). **No significant score change either way** with 3 seeds.
Not checked: whether these runs ever met a Defeat screen. The Kaggle player runs
of 30 Dec were pushed before this change.

## Models as players with the game waiting, and teacher hints (30 Dec 2026)

3 min, seed 0, 899 decisions each, no errors. Explorer column is its real-timing
run (it is fast enough for pausing not to matter).

| game | explorer | reflex | reflex-hint | d1 | d1-hint |
|---|---|---|---|---|---|
| Asteroid | 0.170 | 0.132 | 0.144 | 0.170 | 0.123 |
| Blarglike | 0.003 | 0.000 | 0.002 | 0.000 | 0.001 |
| Cavebots | 0.291 | 0.137 | 0.137 | 0.182 | 0.032 |
| Off Line | 0.018 | 0.032 | 0.068 | 0.050 | 0.058 |

- Waiting helps a lot against real timing (Reflex Asteroid 0.047 to 0.132), so
  latency is one limit. It is not the only one.
- **Directions do not follow the screen.** Reflex: horizontal "right" and
  vertical "up" in 97-100% of decisions on Asteroid and Cavebots. d1: vertical
  "stay" 97-100%, horizontal mostly "stay". `target` does change between frames.
- **Hints show no gain** (8 pairs, -0.150 to +0.036, one seed). Hints change
  answers (Reflex Blarglike "down" 100% to "up" 51%), and several misread the screen.
- Both Reflex Cavebots runs ended trapped on "Defeat! / OK" (old button finder,
  0 tiles excavated), identical score 0.137.
- Not established: whether the models cannot see positions, or the questions are
  badly put (one frame, no history, never told which object is "you"). Next test:
  synthetic frames where only an object's position changes.

## Can the models see positions? 30 Dec 2026

**Made-up frames** (`focus/spatial_probe.py`, 72 frames, one red goal and one white
player, only positions change):

| Question | d1-2B | Reflex-1 |
|---|---|---|
| Where is the goal (left/centre/right, top/middle/bottom, ninth) | 100 % | 53-97 % |
| Which way to move, told "you are the white square" | horizontal 72-81 %, vertical 3-28 % | same answer on every frame |
| Which way to move, worded like the in-game player | 0-28 % | same answer on every frame |

So the failure in games is mostly not eyesight. d1 finds things and cannot turn
two positions into a move. Reflex, trained on text routing, ignores the picture
when asked for an action.

**Real screens** (`focus/locate_probe.py`, 32 shifted frames, share of answers within
a tenth of the screen on both axes, guessing is about 4 %). Asking again on an
enlarged crop ("zoom") beat 3 or 5 bins for d1: blarglike 100 %, Off Line 88 %
(role phrasing; 38 % by looks), Cavebots 75 %, Asteroid 50 %. Reflex: 12-62 %.
Five named bins were worse than three.

**Design that follows** (`focus/steering_player.py`): the teacher names what the
player controls, the goal and the threat; d1 only locates them; code moves toward or
away. This is the reflex-player plus strategist split, with the arithmetic moved out
of the model. The open 4B teacher was too slow to finish the made-up-frame run on a
T4 and has no spatial score.

## Held-out games, 30 Dec 2026

`focus/heldout.py` adds four small original games, written after the steering player
was frozen (commit 1002df4). Same harness and same screenshot-only rules. Do not fit
a player to them. Both authors are us, so they are less independent than a third
party's games.

Raw scores, 3 minutes, seeds 0-2, real timing:

| Game | Skill needed | Explorer | Random |
|---|---|---|---|
| balloon_pop | click moving things | 134, 47, 50 | 2, 3, 4 |
| rock_rain | dodge left/right | 14, 12, 11 | 8, 8, 11 |
| gem_run | chase and flee | 2, 0, 1 | 2, 0, 0 |
| step_maze | plan around walls | 0, 2, 0 | 1, 1, 2 |

The explorer passed all four title screens unchanged. It generalises on clicking,
slightly on dodging, and not at all where one must go to a particular place (gem_run,
step_maze). That is the gap the locate-and-steer player is meant to fill.

The first steering runs were stopped unfinished: about 9 s a decision on a T4, from
12-13 questions per step at about 0.4 s each. No scores from them.

## Steering player v1 on held-out set 1, 30-31 Dec 2026

d1 in float16 on a 512 px screen (0.1 s a call; bfloat16 on a T4 took 0.5 s and made
the first runs too slow to finish; locate accuracy 81 % against 78 %). Paused game,
2 minutes, seeds 0-2. Explorer and random are real-timing runs read at minute 2.

| Game | Explorer | Random | d1 picks moves | Steer, Qwen 4B teacher |
|---|---|---|---|---|
| gem_run | 1, 0, 1 | 1, 0, 0 | 2, 1, 1 | **6, 4, 7** |
| balloon_pop | 96, 47, 35 | 1, 3, 4 | **100, 131, 125** | 10, 35, 22 |
| rock_rain | 14, 8, 9 | 6, 8, 11 | 6, 4, 6 | 9, 10, 6 |
| step_maze | 0, 1, 0 | 0, 1, 1 | 0, 0, 0 | 1, 2, 2 |

- gem_run: locate-and-steer beats every other arm on all three seeds. The first
  evidence here that the split design plays a never-seen game.
- balloon_pop: it loses badly to d1 picking a ninth of the screen. Its aim is about
  ±8 % of the screen, wider than a balloon.
- rock_rain: no arm is distinguishable from random.
- step_maze: small gain over the others, still near zero.

## My observations so far, 31 Dec 2026

Written by the agent from the runs above.

**Best scores on the public games** (our proxy, 10 minutes, not official). Hand-written
per-game solvers: about 0.97. Best player with no per-game code (explorer, no model):
about 0.26 (Asteroid 0.19, Blarglike 0.003, Cavebots 0.79, Off Line 0.04). Model
players have only had 2-3 minute runs and did not clearly beat the explorer there.

**What works**

- The explorer passes title screens it has never seen.
- d1 finds a named object well; float16 made it 5x faster on a T4 with no loss.
- Teacher names, d1 finds, code moves: on gem_run (held out) it scored 6, 4, 7 where
  every other arm stayed at 2 or below.

**What fails**

1. Choosing a move. Asked which way to go, d1 mostly answers "stay" and Reflex-1
   repeats one answer, although d1 can say where both objects are.
2. Planning. Nothing routes around walls: Blarglike and step_maze stay near zero.
3. Aim. The locator answers in cells of a grid, about ±8 % of the screen. That is my
   design, not latency (the game was paused) or image size (512 and 768 px were alike).
4. Naming. The 4B teacher often gives "you" and "goal" the same object on busy screens.
   This does not yet show whether its spatial reasoning is the limit.
5. Motion. Each decision sees one still frame, so nothing knows where things are heading.
6. Real time. The model runs were paused. The real game keeps running, so expect lower.

**Limits of this evidence:** 2-minute runs, few seeds, the held-out games are our own,
and rock_rain separated no arm from random.

**Next hypothesis (not tested):** a player made of short vision-plus-action code, built
from skill templates (find-you by pressing a key and watching what moves, track, chase,
flee, aim, grid route), with a model choosing, filling in and later writing the code.
Unknown: whether an open model that fits the offline machine can do it.

Reflex-1 is out of this work at the user's request.

## Skills and templates, 31 Dec 2026, real time (the game never stops)

The paused mode is removed. `focus/skills.py` (objects with colour and velocity; "me"
found as what moves with the keys), `focus/templates.py` (collect, clicker, lanes,
grid, shooter, platformer), about 35 ms a frame on the Mac's CPU.

Raw scores, 2 minutes, seeds 0-2. "Hand picks": the agent chose template and colours
per game, a ceiling and not a general player. "LFM3-VL-2B picks": the model chose
from one screenshot plus the public brief, answer shape enforced, F16 on the Mac,
about 3 s, delay included in play.

| Game | Hand picks | LFM3-VL-2B picks |
|---|---|---|
| gem_run | 3, 5, 4 | 3, 1, 3 |
| balloon_pop | 132, 132, 132 | 60, 100, 44 |
| rock_rain | 55, 35, 53 | 10, 11, 12 |
| step_maze | 2, 12, 1 | 0, 1, 0 |
| fish_feast | 38, 16, 12 | 14, 20, 44 |
| mole_patch | 4, 4, 5 (template never fired) | 2, 1, 1 |
| apple_catch | 40, 42, 52 | 28, 21, 21 |
| star_floor | 50, 51, 2 | 0, 1, 0 |
| asteroid_capitalist | 940, 1120, 1260 | 630, 600, 680 |
| off_line | 2, 3, 2 | 37, 17, 23 |

- The skills carry most of the score when the choice is right.
- LFM3-VL-2B writing code itself: 3 of 12 programs load. Choosing from a fixed form
  it works far better; its misses are naming the player's colour as the goal, taking
  a mouse game for a walking one, and leaving out what to avoid.
- Its off_line pick beats mine by a lot: a hand pick is not an upper bound.
- Caveat: the templates and all eight added games were written by the same agent,
  so these games are no longer a clean held-out test for the templates.

### Model picks after fixing the form, and Qwen4 writing code (31 Dec)

The pick form had four names for one idea (goal, target, catch, enemy) and both
models often filled the wrong one. With one `target` field (saved answers repaired,
no new model calls), 2 minutes, seeds 0-2, mean normalised score over the 12 games:

| Player | Mean | Notes |
|---|---|---|
| 9B picks, repaired form | 0.228 | best model-driven player so far |
| 9B picks, original form | 0.183 | |
| Qwen4-35B picks, repaired | 0.180 | a bigger model did not pick better |
| Qwen4-35B writes code, no thinking | 0.177 | all 12 programs load |
| Agent's hand picks (10 games) | 0.282 | ceiling-like, not comparable |

Qwen4's code was first scored as useless because it called `screen.move(...)`
without returning it. The interface now accepts that; the flaw was ours, not the
model's. Thinking-on programs (9 of 12 load) were not scored: too slow to be useful.

### Direct play, stacked skills, and the write-and-revise loop (31 Dec)

Same 12 games, 2 minutes, seeds 0-2, mean normalised score, all on the Mac.

| Player | Mean | Why |
|---|---|---|
| 9B picks a skill once | 0.228 | |
| 9B writes and revises while playing | 0.161 | no way to tell if a change helped |
| 9B writes stacked skills once | 0.145 | 5 of 12 crashed or never acted |
| Game2Player-4B Q4 playing directly | 0.033 | about 8 s per action: ~15 moves a game |

Game2Player is only shown to be too slow on this Mac, not bad at playing.
Next: a judge that reads the on-screen score with the same 9B (right on 9 of 10
frames that show a countable score) and keeps the best skill so far.

The judged loop finished: mean 0.135 (unjudged loop 0.161, pick once 0.228); only
56 of 124 versions could be judged. Reading the score did not rescue revising
during a 2-minute game. Next: drop bare movement keys in games
that list none (found on cavebots, rule uses only the controls text), then compare
against the explorer over 10 minutes.

### Public games over 10 minutes (31 Dec)

Four public games, 10 minutes, seeds 0-1, same Mac, the two arms run in parallel.

| Game | Explorer (no model) | 9B picks |
|---|---|---|
| asteroid_capitalist | 0.195 | 0.284 |
| off_line | 0.039 | 0.017 |
| blarglike | 0.002 | 0.001 |
| cavebots | 0.693 | 0.221 |
| mean | 0.232 | 0.130 |

Finding: with more time the no-model explorer is clearly ahead on the public games,
almost entirely because of cavebots. The 9B-picked skill is ahead only on asteroid.
The 2-minute tie (0.103 vs 0.097) does not hold at 10 minutes. The 12-game lead of
the 9B (0.228 vs about 0.11) comes from our own small games and from 2-minute runs.
Hypothesis, not tested: a fixed skill repeats the same mistake for the whole game,
while random exploring keeps reaching new states.

### Watching games, and repair on visible failure (31 Dec)

Watched live with `watch.py`. Not yet compared by score.

- blarglike: tiled walls shredded into 763 pieces and hid the pickups. Frames with
  more than 400 pieces are now re-read keeping the most contrasting pixel (98 pieces,
  batteries seen as orange). The other 11 games analyse as before on sampled frames.
- The 9B pick there was `grid(goal='yellow')`, which is the player's own colour.
- `fixer.py`: the model rewrites the skill when the code sees it fail (crash, no move,
  only waits, "me" not found or not moving). Free-text replies took up to 59 s; a JSON
  form with one sentence of reason and then code takes about 5 s. The first live repair
  on blarglike still targeted the player's own colour.
- off_line: "me" was a blue pickup, not the car. Pickups drift, so they look like they
  obey the keys, and no failure trigger fires. Finding "me" is the thing to fix next.

### Read the game, pull a ready skill, review when the model chooses (31 Dec)

User's design: the model reads the game, a template starts at once, then the model
decides when to look again and whether to change; plain failures force a rewrite.
One live asteroid_capitalist run (not scored against the other players yet):
- A ready skill was playing by about 17 s; rewrites followed about every 15-20 s.
- The model never chose "keep" in the reviews seen.
- "me" was wrong: the reading said grey, so the tracker followed an asteroid while
  the ship is white and green. The read colour overrides movement, which was right
  for off_line and wrong here. Next: probe with opposite keys and take what follows.
- The first template aimed at orange; the enemies are red (a later rewrite shoots red).
An earlier version (no template) gave 0.149 on seed 0 and got its first skill at 30 s.

### Finding "me" by pushing, opening screen, genre sense (31 Dec)

Added: push each way and take what follows; thin long lines are kept (off_line's green
line was dropped as noise); the reading gets the opening screen; per-genre advice in
rewrites; the ready shooter backs away from anything sizeable nearby.
- On recorded off_line frames the car follows all four pushes under one track.
- Live, "me" is still not found reliably on off_line or asteroid_capitalist. Not yet
  debugged: log when a track is proven and why it is lost.
- off_line reading is now right (me black, collect blue, avoid orange, stay on the green
  line), but the ready skill it starts (lanes) has no notion of a line.
- 1-minute single runs: asteroid 0.097, off_line 0.009. Not comparable to 2-minute rows.

### Why "me" was lost, from live logs (31 Dec)

- Pushing each way does prove "me": off_line's car (its lower half), asteroid's ship.
- off_line: it dies every few seconds during the pushes and forgot "me" each time.
- asteroid title screen: look-alike letters swap tracks and were "proven". Things with
  5 or more look-alikes can no longer be me.
- Remembering the proven looks helps, but is not enough: after the ship is pushed into
  a corner a grey rock is still taken for it. Not yet explained (suspected: the rock was
  proven too). Pushing also costs health on off_line and corners the ship.

### "me" after the fixes, and the user's think-aloud as a protocol (31 Dec)

Proof now needs two pushes at least a right angle apart (left and up-left let a
drifting rock pass), and crowds are never "me". One logging run each: the ship and the
car are boxed correctly when a box is shown; some frames show none; one off_line frame
still boxed a score digit. No score comparison yet.

The user narrated how a person learns a new game. Stages to build the player around:
menu (read it, press play) -> push keys, see what moves: that is me -> others: friend
or enemy, learn from what happens -> goal -> try each button, find what it does ->
play -> die, respawn (blinking means briefly invulnerable) -> retry and refine.

### Line following on off_line, from the user's strategy (31 Dec)

`follow_line(collect, avoid)`: find the long upright line by shape, stay on it, dodge
toward a pickup. 2 minutes, seeds 0-2: hand-set 0.028, model reads and chooses 0.017
(explorer 0.03, single pick 0.02). No gain.
- The model read the game correctly and chose follow_line, then rewrote it into worse
  code within the run (never "keep").
- Logged car positions: overshoot and side-to-side swinging; "me" is missing or on the
  other half of the car in many frames, and the explorer then drives it off the line.
  Steering from the predicted position with a shorter pickup detour gave 0.027: undone.

## 1 Jan: last push on the repairing player (stop rule: must beat explorer on 2 of 4 public games, 10 minutes)

### Seeing and steering (recorded frames replayed offline, so comparisons are exact)
| off_line, 168 frames with the car | "me" on car | whole car | elsewhere | none |
|---|---|---|---|---|
| before | 0.68 | 0.00 | 0.07 | 0.25 |
| parts that move as one + all looks kept + a long sliver is never me | 0.84 | 0.54 | 0.08 | 0.08 |

Rejected: "me" never moves with no key held (0.80, worse); pressing for a time
proportional to the gap (the car moves one step per press whatever its length; 0.022).
Kept: after a press near the target, wait to see it land (a move shows one look late).
off_line follow_line, 2 min, seeds 0-2: 0.027 -> **0.059** (39, 38, 62 s; explorer 0.03).
The gain is from eyes and hands, not from the model.

### Rest of 1 Jan: what helped and what did not (2-minute checks)
- **A skill that steers "me" must not act until "me" has been proven.** On cavebots the
  reader picked "shooter" for a game with no character: 0.044 against the explorer's
  0.191. Gate ("nothing I press moves anything, so explore"; 5 proven frames): 0.154,
  one run fully out of the way, one fooled once.
- **Rewrites were worse than the ready skill** every time off_line was checked
  (0.059 hand-set, 0.046 and 0.035 with rewrites). The final comparison therefore
  has three players: explorer, ready skill only (`--learn --ready`), full design.
- A ready skill now plays about a minute before it may be rewritten.
- **Shooter variants** (dodge predicted positions, keep out of corners, shoot anything):
  0.156 / 0.136 / 0.156. No gain; run-to-run spread hides small effects.
- **Learning by touching: tried offline, no signal.** On recorded runs, harm followed a
  touch about as often as it followed any moment (off_line: healing blue 21/26,
  harmful orange 10/14, base rate 0.8). The harm detector is crude and 2 minutes holds
  few touches, so this is "not cheap", not "impossible". Not built.
- The 9B reading is sometimes wrong in a way that decides the game: on fish_feast it
  named the same colour for "me" and for the danger (score 1).

### Final comparison, 1 Jan (code d68abea; raw scores in article/final-2027-01-01.txt)
Explorer / ready skill (`--learn --ready`) / ready skill + rewrites (`--learn`), seeds 0 and 1.

| public, 10 min | explorer | ready | rewrite |
|---|---|---|---|
| cavebots | 0.693 | 0.539 | 0.587 |
| asteroid_capitalist | 0.195 | 0.196 | 0.151 |
| off_line | 0.039 | 0.072 | 0.049 |
| blarglike | 0.001 | 0.001 | 0.002 |
| average | **0.232** | 0.202 | 0.197 |

Own set2, 2 min: explorer 0.034, ready 0.126, rewrite 0.172 (mostly star_floor).
set2 games and the skills are ours, so this is not an independent test.

**Conclusion.** The stop rule (higher average than the explorer and 2 of 4 public games)
is not met: the ready player wins off_line, ties asteroid and loses cavebots. No more
abilities are added to this design. The cavebots gap is not diagnosed (suspected false
proof of "me"). What is left is a different design (a model that takes video and acts),
which is a new project.
