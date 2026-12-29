# All four public games, night of 29–30 Dec 2026

Goal: at least 0.70 normalized on each public game, mean of three full 10-minute
runs. All scores here are participant proxies, not official verifiers.

Resume: the batch is `scratchpad/batch.sh` (frozen copy of `public_games.py`);
CPU confirmation kernels are built by `gga-skills/focus/build_confirm.py`.

## E1 — 60 s pilots, notebook solvers against idle (four in parallel)

Original/idle raw: Asteroid 1030/0, Blarglike 102/0, Cavebots 59/59 s,
Off Line 285/46. No solver errors. Readers agreed with the on-screen HUD.

## E2 — 10-minute runs, notebook solvers, local software rendering (running)

Seed 0: Asteroid 7300 (1.0), Blarglike 8932 (1.0; the HUD's High Score shows 8932).
Cavebots frames show the Core sealed and alive at 420 s.

Hypothesis update: the weak 60 s pilot values reflect run length, not weak
controllers. Verify seeds 1–2 before changing any solver.

## E3 — Kaggle CPU confirmation (queued)

Four private CPU kernels, three 10-minute seeds each: notebook solvers, and the
horizon line controller for Off Line. Tests another machine and its timing.

## E4 — GameScaling-2B-S3 neural-only screen (queued on Kaggle GPU)

One 60 s episode per game.
