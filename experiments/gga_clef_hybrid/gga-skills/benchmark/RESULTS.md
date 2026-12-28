# Local development results

Two seeds per game, 15 seconds per episode. No model calls were made.

| Game | Idle raw progress (seeds 0, 1) | Configured skills raw progress (seeds 0, 1) |
| --- | --- | --- |
| breakout | [0, 0] | [5, 5] |
| pong | [0, 0] | [3, 3] |
| snake | [0, 0] | [0, 0] |

The delayed mock coach took 4.019 seconds. The controller completed 20 ticks while that request was pending; its largest tick gap was 0.201 seconds. Game rendering continued near 59.95 Hz.

All 18 unit/integration checks passed. The browser experiments verify real-time execution and rudimentary skill behavior only. Colours and controls were hand configured for these examples. Snake has no corresponding skill and made no progress. The brief episodes and three development games do not measure hidden-game generalization. The mock coach is not an LLM.

No OpenRouter inference was run: no key was configured and the requested free endpoint was absent from the live catalog. No Kaggle GPU run was launched: Kaggle credentials were not configured. The self-contained Kaggle benchmark notebook is prepared for that next experiment.

Machine-readable reports: `results/idle-v2/results.json`, `results/skills-v2/results.json`, `results/mock-v2/results.json`.
