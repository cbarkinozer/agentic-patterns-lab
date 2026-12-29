# Off Line: public practice optimization, 29 December 2026

The frozen image-only controller cleared the predeclared 0.70 normalized-score
threshold in all three ten-minute episodes. Mean: **0.971831**. This is one
practice game with a participant-created score reader, not a Kaggle leaderboard
score, completion rate, or demonstrated neural-model improvement.

## Full confirmation

| Seed | Best raw score | Normalized / 781 | Game seconds | Render speed | Refused actions |
|---|---:|---:|---:|---:|---:|
| 0 | 758 | 0.970551 | 600 | 1.000 | 0 |
| 1 | 771 | 0.987196 | 600 | 1.000 | 0 |
| 2 | 748 | 0.957746 | 600 | 1.000 | 0 |

Each episode has 2,999 decisions, no driver error, no input timeout, and no wall
cap. Observation-to-reply receipt p50: 10–11 ms; p95: 13–15 ms. Actual actuation
follows the next GGA grid point: p50/p95 observation-to-application both 200 ms.
Faster inference alone cannot remove this fixed decision grid.

Full traces, selected screenshots, source hashes, environment and limitations:
[confirmation/summary.json](confirmation/summary.json). Traces are gzip JSONL.
Controller source frozen at `0cd894c`; seed-offset CLI added at `eb63a2b` without
changing controller code. Python3.11.15, NumPy2.4.6, Pillow13, Playwright1.60,
Chromium148.0.7778.96, software SwiftShader. No model loaded on the local GPU.

The course is fixed by the public game. These seeds vary visual effects, not
unseen courses. Ten-minute scoring retains the best attempt, including restarts;
it is not ten-minute continuous survival.

## Short hypothesis screens

All below are single 60-second seed0 episodes. Their shorter time budget means
they must not be compared directly with the ten-minute scores above.

| Policy | Raw | Normalized | Interpretation |
|---|---:|---:|---|
| Greedy visual avoidance | 18 | 0.023047 | Overshoots the line |
| Scheduled-motion compensation + improved player tracking | 81 | 0.103713 | Removes a one-decision control lag |
| Two-dimensional receding-horizon route planner | 344 | 0.440461 | Survives the pilot; anticipates hazards and healing |
| Supplied original notebook solver | 285 | 0.364917 | Single reference run; superiority is not established |

The original reference had different concurrent host load, although the same
20fps/5Hz timing, seed, software renderer and valid scoring. Repeat paired
comparisons before claiming an improvement over it. The new planner adapts the
DP principle from the supplied original notebook's Off Line solver (cell33);
its perception/executor implementation is separate. This is code-controller
optimization, not a novel neural gaming result.

## Failures that changed the experiment

- **Held Space deadlock:** d1's first diagnostic pilot included Space in all299
  decisions. Holding it across a death does not generate another keydown.
  Restart now pulses for one frame and releases before the next decision.
- **Withheld scoring:** the participant `gga/readers/__init__.py` explicitly ships
  an empty reader dictionary. Official Game timing works, but scores are null.
  Earlier GPU v3/v4 runs are unscored, not zero-scoring evidence.
- **Score proxy:** evaluator-only instrumentation pins the public script SHA256
  and reads `floor(score/10)`, as displayed. The actor receives only screenshots,
  brief, controls and action/timing history. No highscore from localStorage is
  credited. The omitted pause helper is an identity adapter for this public
  game. No game mechanics or timing are changed.
- **Image/input ordering:** GGA screenshots precede inputs at their grid point.
  Predict the already scheduled movement before choosing a new route.
- **Actual game controls:** GGA accepts simultaneous buttons, but this game's
  four-key handler zeroes the other axis. A general action schema needs
  game-specific control constraints.
- **Perception remains imperfect:** 118/114/137 decisions lost the player in the
  full runs, often around particles/health animation. This is a measured next
  improvement opportunity; the confirmed source remains frozen.

A pinned d1-2B GPU study is prepared to compare independent axes/minimal guidance
with exclusive movement/explicit visual skill guidance. These are bundled
changes. Both one-minute pilots use seed0; long repeats are gated at0.25 to avoid
spending half an hour on a broken configuration. Its result is recorded
separately when available; none is assumed here. GameScaling-2B-S3 weights are
cached but have not been evaluated.
