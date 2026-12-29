# All four public games at 0.70 or better (29–30 Dec 2026)

## Answer

Met. Every full 10-minute run of the selected controllers cleared 0.70 on every
public game, locally and on Kaggle CPU. The controllers are the **unchanged
scripted solvers of `gga-agent-0-429.ipynb`**. No controller was improved
tonight: the low earlier values came from 60-second runs.

**These are participant proxy scores, not official ones.** The official score
readers are withheld. The solvers are hand-written for these four games, so this
says nothing about unseen games, and it is not a leaderboard improvement.

## Results (normalized, three full runs unless noted)

| Game (0.70 line) | Idle baseline | Local runs | Local mean / min | Kaggle runs | Kaggle mean / min | Median solver latency, local / Kaggle |
|---|---|---|---|---|---|---|
| Asteroid Capitalist ($4032) | 0 (60 s) | 1.0, 1.0, 0.769 | 0.923 / 0.769 | 1.0, 1.0, 1.0 | 1.0 / 1.0 | 12 / 77 ms |
| Blarglike (632) | 0 (60 s) | 1.0, 1.0, 1.0 | 1.0 / 1.0 | 1.0, 1.0, 1.0 | 1.0 / 1.0 | <1 / <1 ms |
| CaveBots (420 s) | 0.157 (10 min) | 0.998 ×3 | 0.998 / 0.998 | 0.998 ×3 | 0.998 / 0.998 | 3 / 23 ms |
| Off Line (547) | 0.059 (60 s) | 0.995, 1.0, 1.0 | 0.998 / 0.995 | 1.0, 1.0, 1.0 | 1.0 / 1.0 | 11 / 34 ms |

Raw values: Asteroid local 7300, 7480, 4430; Kaggle 7320, 7480, 7400.
Blarglike 8932 in all six. CaveBots 599 s in all six. Off Line local 777, 1769,
998; Kaggle 3449, 3414, 3230.

Asteroid was repeated because it is the one game that varied: five further local
runs (seeds 3–7) scored 7550, 7400, 7530, 7290, 7300. Over eight local runs the
mean is 0.971, with one run (0.769) near the line.

Errors in the local runs tabled above: no solver exceptions, rejected actions,
driver errors or input timeouts. Kaggle runs: no solver exceptions.

## Other controllers measured

- Off Line horizon line controller (`visual_controller.py`): local 0.971, 0.987,
  0.958 (earlier session); Kaggle 0.985, 0.983, 0.958. It passes, but the
  notebook solver is at least as good over 10 minutes, so it is not selected.
- GameScaling-2B-S3, neural only, one 60 s run per game: raw 0, 0, 0, 46, at
  47–83 s per decision. Not usable in this integration; the cause of the latency
  is unverified, so this does not measure how well the model plays.

## Limitations

- Blarglike and CaveBots returned the same value in every run. Treat three runs
  as repeats of one course, not three independent samples.
- The Blarglike HUD shows "Daily Run: 20260101". A different date may give a
  different level; untested.
- CaveBots is timed from screenshots (first battle frame to results), and 599 s
  means the Core was still alive when the episode ended.
- Local runs used software rendering at 0.92–1.0 of real time. Kaggle CPU ran
  Asteroid, Blarglike and CaveBots at 0.31–0.45, which gives a controller more
  wall time per decision. Off Line ran at full speed there.
- Off Line scores are much higher on Kaggle than locally at the same speed.
  Unexplained.
- Kaggle kernel version 1 for Blarglike and CaveBots was cut at 488–506 game
  seconds by this evaluator's wall cap. The table uses the uncapped version 2.

## Failure examples

- `frames/asteroid-s2-boss-one-life.jpg`: at the first boss with one life, the
  only weak run.
- CaveBots idle: the Core falls at 94 s.

Other frames in `frames/` show the passing states. Full frames and action logs
were left in the session scratchpad and are not durable.

## Reproduce

From `gga-skills/focus`, with a harness directory holding `gga/`, `games.json`
and the public game assets from the competition download, and Python 3.11 with
`numpy==2.4.6 pillow==13.0.0 playwright==1.60.0`:

    python public_games.py --harness HARNESS --output OUT \
        --game blarglike --policy original --minutes 10 --seeds 0 1 2

    python build_confirm.py OUT
    kaggle kernels push -p OUT/blarglike   # private CPU kernel, not a submission

Commits: 4de5890 (evaluator), cbc5056 (Kaggle confirmation), 2ace4d5 (local
runs), a900b4c (uncapped reruns). Nothing was submitted or published.

## Next hypotheses

1. The real gap is unseen games: the notebook's fallback only presses Space,
   Enter, clicks, then holds Right. Hypothesis: a generic screenshot explorer
   (find the menu button, probe each key, keep what changes the screen or a HUD
   number) beats it. Test on the public games with their own solvers disabled.
2. Primitives taken from the four solvers (grid path search, threat dodging,
   menu clicking), picked by screen features, transfer better than one model
   choosing keys. Test leave-one-game-out. These four were also used to design
   them, so confirm on a game not used in development.
3. Asteroid's weak run is lost lives before the first boss. Keeping more
   distance while the boss is on screen should remove it. Only worth doing if
   the public score itself matters more than transfer.
