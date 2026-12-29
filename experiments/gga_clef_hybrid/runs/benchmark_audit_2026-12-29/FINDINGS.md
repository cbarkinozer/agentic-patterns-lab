# What our benchmark results actually establish

Retrospective audit of saved results and scorer code, 29 December 2026.
No new GPU model run or competition submission. A short CPU browser diagnostic
reproduced the Breakout perception/launch problem; it is not a new quality score.

## Three different evaluations

1. **Our development games:** CC0 Breakout, Pong and Snake, plus two Snake
   variants. These are not the four official GGA practice games. The strongest
   repeated evidence is frozen V4: five game variants × two seeds × three arms
   × three repeats = 90 episodes, 45 seconds each, 20 FPS and 5 Hz control.
   All arms have automatic launch helpers disabled. V4 does not include the
   original Qwen actor/coach baseline or a controller-only arm.
2. **Our official Kaggle result:** V5 version 2, submission 60647540, public
   score 0.255, no reported serving error. This player is the simpler functions
   arm, with inherited start routing and four scripted practice solvers. It is
   not the budgeted arm. No per-game official results have been obtained.
3. **The organizers' public model benchmark:** [raw results](https://generalistgaming.org/data/results.json)
   label themselves initial release, updated 2026-11-21. Best reported LLM run:
   GPT-6.2 Astra / medium, 0.3323. Best listed decision-model run: Jev 1.14,
   0.0595; human reference entry 0.701. This averages 32 games, with LLMs in
   the Prime Agent harness. It is not a direct comparison with our 16-game
   Kaggle public score. CLEF and DeepSeek V4.1-Flash-1214 are not listed.
   Faster selection alone is not demonstrated to solve the benchmark.

Kaggle's [evaluation description](https://www.kaggle.com/competitions/generalist-gaming-agent/overview/evaluation)
defines its public score as the mean of 16 games, including the four practice
games; the other 16 determine the private score. Its prose describes a human
baseline, while the benchmark website describes an optimal/reference scale.
The actual attached scorer uses configured per-game references and floors.
Neither number is a fraction of games won or an isolated measure of CLEF skill.

**Important conditional accounting:** four practice solvers scoring 1 each
would contribute 4 / 16 = 0.250 by themselves. If that happened in our run, the
remaining 12 public games would average approximately
`(16 × 0.255 − 4) / 12 = 0.0067`. We have not measured those four scores, so
this is not a reconstruction of hidden results. It shows why the aggregate
0.255 cannot establish a substantial general-agent contribution.

## The repeated development results

Means across six episodes per game/arm: two seeds, three repeats. Breakout
progress is bricks cleared, Pong is returns, Snake is best apples in one life.
These quantities are never averaged across game identities. Exact seed-paired
means, sample SDs and ranges remain in [the frozen report](../repairs_v4/repeated_gpu/version1/RESULTS.md).

| Game | Prompt mean progress | Functions mean progress | Budgeted mean progress | Interpretation |
| --- | ---: | ---: | ---: | --- |
| Breakout | 0.00 | 0.17 | 0.00 | Almost no useful play; one brick total in 18 episodes |
| Pong | 2.00 | 3.67 | 3.17 | Clear descriptive advantage for functions in this small suite |
| Snake | 0.17 | 1.00 | 1.17 | Some collection, low and variable progress |
| Reversed Snake | 0.33 | 0.17 | 1.00 | Budgeted is promising here, still low and variable |
| Lethal-edge Snake | 1.83 | 1.50 | 1.83 | Roughly 7–8 deaths per episode; no stable boundary navigation |

The function arm's Pong totals are **22 returns and 3 misses**, versus prompt
12/26 and budgeted 19/9. The observed return fractions are 88.0%, 31.6% and
67.9%, respectively. These are post-hoc fractions of observed events, not
the original metric, a calibrated future success probability, game completion,
or evidence of adaptation to unseen Pong variants. Only 25 completed defensive
events support the function arm's 88%; episode boundaries censor unfinished play.

## Why the saved percentages mislead

The development scorer defines:

- Breakout: `bricks_cleared / 112`.
- Pong: `min(returns / 20, 1)`.
- Snake: `min(best_apples_in_one_life / 10, 1)`.

Only Breakout is literally a fraction of a finite objective. Pong's denominator
20 and Snake's denominator 10 are engineering targets, not measured human
references. Function Pong's mean proxy 0.1833 therefore coexists with 88% of
observed balls returned. A sustained rally in this implementation takes about
13 seconds per round trip at 20 FPS; 45 seconds is too short for 20 normal
rally returns. Calling 0.1833 "18% competent" would be wrong.

The early pilot used 60 FPS for 60 seconds, whereas V4 used 20 FPS for 45 seconds.
These sample games advance fixed physics increments per animation frame, so
reducing FPS also slows the simulated game. The older configured-skill result
(15/19 Breakout bricks) and Qwen-assisted result (12/11 bricks; 13/13 Pong
returns) are useful historical observations, not a controlled CLEF ablation.
Known colors/controls and shared launch assistance also differ. Do not compare
their raw totals directly to V4. The cross-game `mean_proxy_index` in earlier
files is not an official or calibrated generalist score.

## Concrete failures supported by traces

### Breakout: calibration and a launch deadlock

The game draws ball and walls as CSS `lightgrey`, RGB **211/211/211**. Three
of six function-arm final plans use RGB 255/255/255 with tolerance 40. The
runtime compares maximum per-channel distance: 44 exceeds 40, so those queries
exclude the ball. The saved seed 1 / repeat 0 trace explicitly finds a cyan
paddle and zero white targets while repeatedly selecting `launch_ball`.
Other final plans use tolerances 50 or 60, so this mismatch is not the sole
explanation for every failed episode. Loose size filters also risk matching
walls. Tracking and intercept quality remain unmeasured once calibration works.

The sample intentionally does **not draw the ball when stopped**. A budgeted
launch option requiring a visible stationary ball can therefore never enable
the very action needed to reveal it. This is a real game-mechanics mismatch,
not a valid safety guarantee. Even a correctly calibrated grey detector cannot
satisfy that pre-launch guard.

The CPU diagnostic [JSON](breakout-perception-diagnostic.json) and screenshots
reproduce both facts with the actual controller runtime: before launch no
small grey blob and guard false; after Space, no small white/tolerance-40 blob
but a small grey/tolerance-20 blob. No policy received game-state variables.

Budgeted Breakout has **1,667 guard rejections**, **814 / 1,350 ticks with no
available tool**, and only **28 function executions** across six episodes.
Guard checks have multiple candidates per tick; their count is not a percentage
of ticks. Fewer deaths (17 versus function arm's 37) with zero progress is not
better play. More guards reduced activity without solving the game.

### Snake: the tools do not fit the board

The board is 25 × 25; bounded `grid_path` accepts at most 12 per axis. The
function arm records **18 plan activation rejections** for out-of-range columns
across the three Snake variants. Other failures include undefined `P`, unknown
parameters, generated forbidden while-loops, and wrong runtime method calls.
The model can describe a plausible strategy yet fail to create executable
tools. Repeated self-reported review text is not evidence it corrected anything.
Zero deaths on wrapping Snake can coexist with zero apples and should not be
reported as successful survival/navigation.

### Interface complexity and latency

| Arm | Coach requests | Coach reply errors | Additional activation rejections | CLEF requests | Median episode CLEF latency |
| --- | ---: | ---: | ---: | ---: | ---: |
| Prompt | 120 | 19 | 0 | 5,369 | 128.2 ms |
| Functions | 115 | 9 | 20 | 4,777 | 128.9 ms |
| Budgeted | 94 | 16 | 3 | 3,544 | 280.3 ms |

Three function coach requests and two budgeted requests were pending at episode
end; counts are not interchangeable denominators. All prompt reply errors were
invalid/duplicate option names. Function activation rejections are separate from
reply errors: a JSON response marked accepted need not install successfully.
Budgeted reply errors include six missing-contract cases, four invalid-code
cases and three illegal one-shot leases. It reduced request counts, not
demonstrably latency or energy. Median completed coach latencies were 4.82,
6.03 and 9.94 seconds. These are substantial fractions of a 45-second episode.

The median-of-episode CLEF figures hide game differences: function Pong is
331.8 ms, versus prompt Pong 120.2 ms and budgeted Pong 112.1 ms. End-to-end
control scheduling nevertheless remained approximately 4.98 Hz, with maximum
tick gaps 0.202 s and game rates 19.98–20.02 FPS. This confirms nonblocking
plumbing, not a new model decision every tick or good action selection.

The legacy feedback file preserves only eight recent runtime events and final
function observations. We cannot reconstruct every intermediate mistake or
the entire action trajectory. Choice labels indicate selection, not necessarily
a successfully executed function. Current logging is sufficient to identify
specific bugs, not to causally explain all losses or official performance.

## What to do before another architectural change

1. Fix perceptual calibration and stationary-ball launch assumptions in an
   isolated diagnostic branch; retain these frozen results. Compare the same
   original and repaired configurations with helpers off.
2. Add timestamped screenshot/action/plan/perception traces and distinguish
   proposed, selected, executed, unavailable and timed-out actions. Record
   complete bounded diagnostics separately from the model's concise feedback.
3. Benchmark idle, controller-only and Qwen+CLEF under identical mechanics,
   colors/controls information, duration, seeds and model budgets. A competent
   direct controller provides a reference for the environment's difficulty.
4. Test the hybrid on an official practice game **with its scripted solver
   disabled**. No such isolated official-practice result has been established.

The attached public registry makes 70–80% targets precise: Asteroid Capitalist
4,032–4,608 dollars; Blarglike 632–722 raw score; Cavebots 420–480 seconds;
Off Line 547–625 raw score. These are configured normalized-reference targets,
not percentages of game completion. See [the extracted metric definitions](official-practice-metrics.json).
Off Line is a plausible subsequent reactive-control test (line following,
healing and obstacle avoidance); its suitability and starting performance have
not been measured for this hybrid. Breakout remains a useful debugging fixture,
not proof of GGA progress.

Machine-readable aggregates: [v4-audit.json](v4-audit.json). Context snapshot:
[official-site-context.json](official-site-context.json). No claims of statistical
significance, 70–80% general competence, or improvement over the original 0.429
agent follow from this audit.
