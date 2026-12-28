# V3 matched real-model results

Actual Qwen supervisor + pinned CLEF head, Kaggle RTX Pro 6000. 45 seconds per episode, seeds 0/1, 20 FPS / target 5 Hz. All automatic launch helpers OFF. Development progress is not a Kaggle score.

Cells are **progress / failures**, in seed order. Units differ by game.

| Game | prompt | functions | budgeted |
| --- | --- | --- | --- |
| breakout | 0 / 7; 0 / 5 | 0 / 7; 0 / 7 | 2 / 2; 0 / 2 |
| pong | 2 / 4; 1 / 7 | 4 / 0; 4 / 0 | 3 / 1; 2 / 4 |
| snake | 0 / 0; 3 / 0 | 3 / 1; 1 / 0 | 0 / 0; 1 / 0 |
| snake_edges | 2 / 5; 2 / 5 | 2 / 5; 1 / 11 | 1 / 12; 1 / 7 |
| snake_reverse | 1 / 0; 0 / 0 | 0 / 0; 0 / 0 | 0 / 0; 0 / 0 |

Breakout progress is bricks, Pong is returns, Snake is best apples in one life.

## Paired directional outcomes

Progress is the primary outcome. Fewer failures are secondary: an agent that never launches and makes zero progress must not be called better for avoiding deaths. Counts are descriptive; two seeds/five related examples do not establish significance or generalization.

- Budgeted versus prompt: 3 progress_gain, 4 progress_loss, 3 equal_progress, 0 fewer_failures_at_equal_positive_progress, 3 zero_progress_both.
- Budgeted versus functions: 1 progress_gain, 4 progress_loss, 5 equal_progress, 1 fewer_failures_at_equal_positive_progress, 3 zero_progress_both.

## Cost, latency and execution

| Arm | Coach calls | Failed replies / plans | CLEF calls | Median episode CLEF latency (ms) | Largest tick gap (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| prompt | 40 | 4 | 1820 | 126.9 | 0.202 |
| functions | 40 | 8 | 1626 | 130.9 | 0.202 |
| budgeted | 31 | 11 | 1007 | 304.2 | 0.202 |

Budgeted runtime counters (candidate checks and executions have different denominators):

```json
{
  "command_executions": 366,
  "guard_rejections": 680,
  "function_executions": 618,
  "leases_granted": 312,
  "lease_ticks": 305,
  "lease_expirations": 303,
  "lease_aborts": 1,
  "wait_choices": 313
}
```

Failed replies/plans combine reply-validation/transport errors and plan-activation rejections. V3 performs parameter checks earlier, so API error counts alone are not comparable. Reported CLEF latency is the median of per-episode medians, not a pooled latency. Coach/decision warmup is excluded. Each variant shares the same maximum coach allowance; V3 may use fewer calls. Components changed together, so their individual causal effects remain unknown.

No official submission was made; the reported 0.429 starting score has not been reproduced or exceeded by this local-game evaluation.

