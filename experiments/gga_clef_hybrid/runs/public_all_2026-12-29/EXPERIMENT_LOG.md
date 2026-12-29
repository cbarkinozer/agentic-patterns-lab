# All four public games, night of 29–30 Dec 2026

Goal: at least 0.70 normalized on each public game, mean of three full 10-minute
runs. All scores here are participant proxies, not official verifiers.

Resume: the batch is `scratchpad/batch.sh` (frozen copy of `public_games.py`);
CPU confirmation kernels are built by `gga-skills/focus/build_confirm.py`.

## E1 — 60 s pilots, notebook solvers against idle (four in parallel)

Original/idle raw: Asteroid 1030/0, Blarglike 102/0, Cavebots 59/59 s,
Off Line 285/46. No solver errors. Readers agreed with the on-screen HUD.

## E2 — 10-minute runs, notebook solvers, local software rendering (complete)

Three seeds per game, one at a time, speed 0.92–1.0. Every run cleared 0.70;
no solver errors, rejected actions or input timeouts. The one weak run is
Asteroid seed 2 (4430): the ship reached the first boss with one life and died.

Conclusion: the low 60 s values reflected run length. No solver change was
needed to meet the target, so none was made.

## E3 — Kaggle CPU confirmation

Version 1 (complete): Asteroid and Off Line ran the full 600 s. Blarglike and
Cavebots hit the evaluator's own wall cap (1500 s) at 0.34–0.35x speed, after
488–506 game seconds, so those six values are lower bounds. The Cavebots
shortfall was truncation, not the Core dying.

Version 2: Blarglike and Cavebots rerun with a 2700 s wall cap.

## E4 — GameScaling-2B-S3 neural-only screen (complete, rejected)

One 60 s seed-0 episode per game on a Kaggle GPU. Raw: Asteroid 0, Blarglike 0,
Cavebots 0, Off Line 46 (equal to idle). Replies parsed, but each decision took
47–83 s, so each episode had only 3 decisions. This measures latency in this
integration, not the model's play quality. The cause of the latency is unverified.
Not pursued: the code controllers need no model.

## E3 version 3 — Off Line notebook solver on Kaggle

3449, 3414, 3230, all 600 s at full speed.

## E5 — five more Asteroid runs (seeds 3–7)

7550, 7400, 7530, 7290, 7300. The boss death stays at one in eight local runs.
Final results and conclusions: FINDINGS.md.
