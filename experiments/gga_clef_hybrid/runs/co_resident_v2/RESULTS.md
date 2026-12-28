# Actual Qwen + CLEF local-game experiment

Development games only; these numbers are not comparable with the reported 0.429 leaderboard score. The initial screening has one seed and 30 seconds per episode. All modes use the same game implementation and initial seed.

| Mode | Game | Progress | Failures | CLEF median ms | Coach accepted / errors | Applied plan versions |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| direct | breakout | 0 | 4 | 114.3 | 0 / 0 | 0 |
| direct | pong | 2 | 2 | 110.9 | 0 / 0 | 0 |
| direct | snake | 1 | 1 | 121.5 | 0 / 0 | 0 |
| direct | snake_reverse | 0 | 0 | 121.6 | 0 / 0 | 0 |
| direct | snake_edges | 1 | 5 | 121.1 | 0 / 0 | 0 |
| prompt | breakout | 0 | 4 | 121.1 | 3 / 0 | 3 |
| prompt | pong | 3 | 0 | 119.5 | 3 / 0 | 3 |
| prompt | snake | 0 | 0 | 132.0 | 3 / 0 | 3 |
| prompt | snake_reverse | 2 | 0 | 132.3 | 3 / 0 | 3 |
| prompt | snake_edges | 2 | 4 | 125.9 | 2 / 1 | 2 |
| functions | breakout | 0 | 4 | 124.3 | 3 / 0 | 3 |
| functions | pong | 3 | 0 | 339.6 | 3 / 0 | 3 |
| functions | snake | 0 | 0 | 126.1 | 3 / 0 | 2 |
| functions | snake_reverse | 1 | 0 | 126.6 | 3 / 0 | 1 |
| functions | snake_edges | 2 | 1 | 142.1 | 3 / 0 | 2 |

Progress means bricks cleared in Breakout, paddle returns in Pong, and best apples in one life in Snake. Do not average these raw counts across games. Compare progress jointly with failures and latency.

The direct condition is CLEF with its raw action menu. Prompt supplies supervisor instructions and command choices. Functions allows supervisor-authored/configured code in the CLEF menu. These conditions test the proposed architecture, not the complete original 0.429 agent.

The measured median game rate is approximately 20 FPS, with a 5 Hz target input loop. The competition uses 20 FPS and 5 Hz decisions. Repeat with multiple seeds and longer episodes before choosing an official submission. The Qwen server disables its MTP drafter and caps KV tokens to fit alongside CLEF; this changes its latency.


## Interpretation and implementation findings

This single 30-second, seed-0 screening supports further investigation, not a
leaderboard or generalization claim. Prompting helped Pong and reversed-key
Snake here; it did not help standard Snake. Function-enabled control matched
prompting's two apples on lethal-edge Snake with fewer failures (1 versus 4),
but collected fewer apples on reversed-key Snake (1 versus 2). Breakout remained
unsolved in every condition. There is no uniform winner.

All 15 function-condition coach API replies parsed, but four plans failed
activation: three supplied out-of-range grid dimensions (these Snake boards are
25×25; the helper's bounded BFS permits at most 12 per axis), and one requested
an unknown `snake` skill. Existing plans
were preserved and these errors were returned to the supervisor. Prompt-only
had one invalid/duplicate option-name error (14/15 replies accepted). This is
evidence that tool-contract communication needs improvement, not justification
to remove the execution bounds.

CLEF selected `track_ball` 14 times in Breakout, but selected `launch` 75 times;
it selected `track_ball` 68 times in Pong. Merely giving a useful function did
not ensure useful routing. Gating launch on a stopped ball is an obvious next
experiment. Function-enabled Pong's median inference was 339.6 ms, versus
110.9 ms direct and 119.5 ms prompt-only. Longer context and shared GPU execution
need separate profiling; the data do not isolate the cause. The control loop
still stayed near 4.98 Hz with a maximum tick gap of 0.202 s in every episode.

Supervisor median request latency: prompt-only 5.020 s, functions 5.621 s.
Superseded decisions were discarded (14 prompt-only, 11 function-enabled).
The normal commit successfully loaded the competition adapter and wrote its
placeholder submission file. That file has NOT been submitted or scored.

Recommended next step: expose parameter bounds and function applicability in
machine-readable contracts, improve action preconditions/feedback, then rerun
paired multi-seed tests and compare the complete original agent. Do not claim
that the reported 0.429 baseline has been matched or exceeded.
