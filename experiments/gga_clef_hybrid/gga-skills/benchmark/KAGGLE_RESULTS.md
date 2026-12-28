# Measured GPU experiments — 28 December 2026

These are development tests on three public CC0 browser examples, not a Kaggle
competition score. Games continue at approximately 60 FPS while the control loop
runs at approximately 4.98 Hz. Both experiments completed on an RTX Pro 6000.

## Skill and code-writing baseline

[Private completed notebook](https://www.kaggle.com/code/cbarkinozer/gga-live-skills-benchmark),
version 2. Each game ran for 60 seconds with seeds 0 and 1: 18 episodes total.
Raw results: [gga-benchmark-results.json](../kaggle-results/gga-benchmark-results.json).

| Mode | Breakout bricks, seeds 0 / 1 | Pong returns, seeds 0 / 1 | Snake apples, seeds 0 / 1 |
| --- | --- | --- | --- |
| Idle | 0 / 0 | 0 / 0 | 0 / 0 |
| Configured skills | 15 / 19 | 9 / 10 | 0 / 0 |
| Skills + Qwen code-writing coach | 12 / 11 | 13 / 13 | 0 / 0 |

The coach used the original Qwen serving setup, with reasoning disabled and a
compact JSON protocol. It generated custom controller code in all six assisted
episodes. All 18 model requests were accepted; median request latency was
1.7085 seconds. The largest control tick gap across all episodes was 0.202
seconds. Asynchronous requests did not pause the game control loop.

Pong improved and Breakout regressed. Snake remained unsolved. Two seeds do not
establish a reliable generalization gain. Configured skills used known colours
and controls and had no Snake controller. This was the earlier four-skill
catalog, not the expanded ten-skill library, and not the full original
thinker/actor protocol.

## CLEF-Flash direct visual decisions

[Private completed notebook](https://www.kaggle.com/code/cbarkinozer/gga-clef-flash-smoke),
version 2. Actual Cloudflare/clef-flash release, including its trained schema
head, pinned to revision `22b75507981345858dd152fbd9a6f8c0c4068b0a`.
Each game ran for 30 seconds with seed 0. There was no Qwen model and no
handcrafted skill controller active. The shared Breakout launch helper remained.
Raw results: [clef-benchmark-results.json](../clef/kaggle-results/clef-benchmark-results.json).

| Game | Progress | Median inference | p95 inference | Observation |
| --- | --- | --- | --- | --- |
| Breakout | 0 bricks, 13 failures | 113.9 ms | 116.7 ms | Every recorded choice was Space. |
| Pong | 4 returns, 7 failures | 110.1 ms | 111.8 ms | Every recorded choice was Up; returns alone do not show competent tracking. |
| Snake | 3 apples, 0 failures | 120.5 ms | 124.1 ms | Chose multiple directions; promising single short run. |

There were 419 accepted decisions, one discarded cold-start decision taking
5.447 seconds, and no inference errors. Maximum control tick gap was 0.202
seconds. No output tokens were generated: decisions came from the choice head.
The runtime used the Torch fallback because optional fast linear-attention and
causal-convolution implementations were absent. These are measured inference
times; they exclude screenshot collection and scheduling. Inputs update at 5 Hz.

The model is fast enough for this control loop, but action quality is mixed.
Its confidence is not an accuracy or reward estimate. This experiment does not
test CLEF as a skill selector or a thinker-supervised hybrid. Its 30-second
totals must not be directly compared with the 60-second baseline totals.

## Expanded library validation

After these GPU runs the library grew to ten executable primitives and a
32-archetype planning index. It now retains bounded per-game coach reviews and
edited-controller lineage/source for repeated revision. Seventeen skill
integration tests, five benchmark tests and three CLEF backend tests pass
locally. These check execution, routing, missing-observation handback, grid
obstacle routing, review memory and nonblocking inference. They do not establish
that all 32 archetypes are solved or that the expanded catalog improves score.

## Hybrid development harness added afterward

The supervisor/function-menu/CLEF integration is now implemented with direct,
prompt-only and function-enabled experiment configurations. Current local
validation comprises 17 skill tests, 7 benchmark tests and 15 CLEF/hybrid tests
(39 total). A separate five-second live-browser smoke test applied an initial
skill and then a custom-code revision while the game continued near 60 FPS.
Both models were mocked in that smoke test. This does not change or extend the
GPU measurements above. See [HYBRID.md](../clef/HYBRID.md) and the clearly marked
[mocked live result](results/hybrid-mocked-live/results.json).

## Actual co-resident pilot completed afterward

The separate experiment archive now contains `runs/co_resident_v2/results.json`
and `RESULTS.md`: 15 actual-model episodes, five games, three conditions, 30 s,
seed 0, 20 FPS and target 5 Hz. Prompting helped some mechanics; functions reduced
lethal-edge Snake failures, but no method won uniformly. Function-enabled Pong
median inference reached 339.6 ms. Four function plans failed tool/grid validation.
The 0.429 source score has not been reproduced or exceeded. No official submission
was made. Local experiment tests now total 42; the root repository gate also passes.
