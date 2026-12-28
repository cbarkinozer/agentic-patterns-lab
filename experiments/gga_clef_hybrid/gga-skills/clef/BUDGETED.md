# V3: contracts, applicability and measured budgets

This is a new experimental treatment in `budgeted.py`. Existing `prompt` and
`functions` arms retain their old supervisor prompts; a test compares the
legacy request bytes with the frozen v2 notebook. The new bundle is not a
one-variable ablation and no individual component's causal effect is claimed.

The supervisor receives the executable catalog with defaults, numeric ranges,
integer constraints and skill assumptions extracted from the real validator.
It creates up to four distinct options. Each needs a short player description
and a detailed contract: purpose, when applicable, when to avoid it, observable
success/failure, effect, lease duration (0–0.8 s) and evaluation cost (1–30 ms).
Purpose/description duplicates, unknown skills and invalid parameters reject
the whole new plan; the old plan remains available.

Pixel guards check visible/moving/stationary coloured objects. Motion checks
require an unambiguous object match across two observations. A stationary
condition must persist for a configured interval. The `launch` effect denotes
starting a stopped object and requires such a guard; one-shot launch/interact
actions cannot receive a control lease. These declared contracts do not prove
the model assigned the correct semantic effect or colour.

CLEF sees only currently available options, concise descriptions, proposed
inputs, compact function features and current budget. Full contracts, source
and object-query diagnostics stay with the supervisor. Optional `s.mem['features']`
is a small JSON object of estimates, not verified reward or hidden state.

A selected function can run on fresh pixels during its short lease without
another CLEF inference on each tick. Guard failure, scene change or function
failure interrupts it. The repaired implementation prefetches a CLEF choice near expiry using measured
latency plus one control tick. At expiry it consumes that choice only after
rebuilding the current candidate menu and executing against fresh pixels. If no
valid choice is ready, inputs are released. Guard failure still interrupts it.
The existing input staleness lease (2 s) also bounds raw actions while a new
model decision is pending. These checks run on the observation cadence, not an
independent hard real-time timer. Counters distinguish model calls, function
execution and leased ticks.

The preview scheduler has a 40 ms scheduling budget and rotates candidate order.
It cannot preempt an already executing function; original compiler execution
limits still apply. A function exceeding its declared measured cost becomes
unavailable. Thus neither a declared cost nor this budget is a hard real-time
guarantee. Actual tick gaps, inference times and overrun counts are measured.

The supervisor receives remaining episode time, measured decision latency,
function costs and remaining coach calls. It runs on invalid/unavailable tools,
scene changes or repeated inputs, with a 20 s heartbeat and the shared request
cap. It suppresses new requests when estimated response time leaves too little
time to use the result. A previous supervisor-request image plus the newest
image gives it longer-range visual evidence; the elapsed gap is reported.
Pixel change and repeated input are diagnostics, not objective progress.

## Matched real-model experiment

`runs/budgeted_v3/` freezes the uploaded notebook and configuration:

- Actual original Qwen coach and actual pinned CLEF head on Kaggle RTX Pro 6000.
- Prompt-only, legacy function menu, new budgeted bundle.
- Breakout, Pong, Snake, reversed-control Snake, lethal-edge Snake.
- 45 s per episode; seeds 0 and 1; 20 FPS / target 5 Hz: 30 episodes.
- Automatic initial/periodic Space helpers OFF for every arm.
- CLEF and all three real supervisor protocols warmed outside measured episodes.
- Same maximum supervisor calls per episode; V3 may use fewer through its budget.
- Condition order rotates across seeds. This is not complete counterbalancing.

Compare within this run. V2 used shorter episodes, one seed and the shared
launch helper, so its raw totals are not a matched baseline for V3. The new
bundle is tested together; later ablations are needed to identify which part
helps. No official competition submission is made. All actual model inference
uses Kaggle/Colab, not the occupied Mac Mini GPU.

Local tests use the original compiler/pixel API with mocked models. The
eight-second live-browser smoke was also mocked and is not model-quality data.
Its 40 control ticks included 25 actual function calls and 16 leased ticks with
14 mock decision requests, demonstrating the execution path only.

The first GPU attempt timed out before gameplay: only 12/38 Qwen checkpoint
shards loaded during the original 13.5-minute preparation window. The retry
disables redundant whole-checkpoint precaching and allows 50 minutes only for
non-rerun development preparation, with progress logging. The official rerun
limit remains 13.5 minutes before serving. A slow experimental load does not
prove the configuration can meet the official startup deadline.

Completed real-model results: [V3 report](../../runs/budgeted_v3/version2/RESULTS.md).
The bundle reduced model calls but had 1 progress gain / 4 losses / 5 ties versus
legacy functions. Missing required contract fields caused eight reply failures.
Treat this as an exploratory prototype, not an improved competition agent;
fixed-seed repeats and repair/guard diagnostics are needed before promotion.

## Repair bundle after V3 (not yet a real-model result)

Six targeted changes address observed failures:

- The next coach request includes the last three bounded validation errors,
  including errors collected in the same poll. Activation rejections also trigger
  replanning and remain in the existing recent-event feedback.
- A complete valid output example accompanies mandatory contract fields. Optional
  `--coach-json-schema` sends the schema on a verified compatible endpoint. Default
  remains JSON object transport until provider support is tested; no fallback
  requests or safety-field defaults conceal invalid replies.
- Skill capability precheck uses the authoritative parameter validator, rejects
  unsupported grid dimensions and recommends another skill or bounded custom
  code. It does not infer a game's grid dimensions automatically.
- A bounded screenshot palette and query/guard blob positions and sizes help the
  coach calibrate colours and object filters. Zero-match queries are reported as
  failed detection evidence; persistent loss triggers replanning after 0.6 s.
  Colour frequency is not object identity, and absent hazards can be legitimate.
- Wait counters distinguish pending decisions, model-selected waits, no tools,
  unavailable selections, scene/guard aborts and failed execution. Persistent
  unavailability triggers replanning; these are diagnostics, not reward signals.
- Lease prefetch reduces the opportunity for neutral handoff gaps while retaining
  expiry, version, age and fresh candidate checks. It adds speculative previews
  near expiry, so actual latency/cost must be measured on Kaggle.

Local validation: 55 experiment tests (17 skills, 30 CLEF, 8 benchmark).
Eight-second browser smoke uses **both models mocked**: 40 ticks, 33 actual
function executions, 21 leased ticks, 10 prefetches, 16 decision requests. This
validates plumbing only. Its report is in `runs/repairs_v4/`. Previous V3 GPU
artifacts are unchanged. No claim of improved score or model accuracy is made.
Next evaluation must freeze this bundle and compare matched fixed-seed repeats
(at least three per condition), reporting mean, sample SD and paired changes.
