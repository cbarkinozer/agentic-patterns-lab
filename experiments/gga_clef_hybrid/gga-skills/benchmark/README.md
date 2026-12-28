# Live development benchmark

Start with `../gga-kaggle-benchmark.ipynb` on the competition's Kaggle GPU.
It embeds the games and harness, preserves the original model startup stack,
and calls that local model. It needs no remote API key and keeps internet off.
GPU access and quota depend on your Kaggle account. Attach the same model,
drafter, wheelhouse, serving-cache and competition inputs as the original.
Do not copy the original notebook's `docker_image` or `dockerImageVersionId`
pins: the pinned image produced CPU-only PyTorch and missing NVIDIA userspace
libraries despite selecting the GPU. A separate unpinned RTX Pro 6000 check
passed `nvidia-smi`, CUDA initialization and a GPU matrix multiplication.
The builder removes that image pin and adds an early GPU check.

The browser never pauses for model calls. Games target 60 animation frames/sec;
the pixel controller targets 5 observations/sec. One asynchronous coach request
can be outstanding while the controller continues playing. Old replies are
discarded. Calls have a timeout and budget. Errors leave the existing controller
running; there is no paid model fallback or immediate retry loop.

## Public examples and scoring

Three CC0 examples by Steven Lambert (`straker`) are included with their original
README/license text and pinned source provenance in `sources.json`.

| Game | Raw progress | Local proxy |
| --- | --- | --- |
| Breakout | Bricks cleared; ball losses | Cleared / initial brick count |
| Pong | Right paddle returns; misses | Returns / 20, capped at 1 |
| Snake | Best apples eaten in one life; resets | Best apples / 10, capped at 1 |

These targets are engineering choices, not human reference scores. This is not a
Kaggle score predictor. Report raw values, episode lengths and per-game outcomes
alongside any mean. Seeds control randomized initial conditions; asynchronous
wall-time play still has timing variation. The scorer alone reads game state;
the agent sees canvas pixels, brief, recent actions and controller diagnostics.
The fixed Pong opponent belongs to the environment and reads the ball state.

Modes:

- `idle`: no input.
- `skills`: hand-configured paddle skill for Breakout/Pong; no Snake skill.
- `mock`: the same skills with an artificial slow coach to test concurrency.
- `coach`: model receives screenshots and can select/configure skills, edit a
  controller, or request a short action. The previous controller keeps playing.
- `clef`: actual CLEF choice head selects immediate keyboard inputs.
- `hybrid`: the main LLM configures instructions and a function menu; CLEF
  chooses the next behavior, which executes on current pixels. Use
  `--hybrid-variant prompt` to forbid functions for an ablation, or `functions`
  to enable them. See [HYBRID.md](../clef/HYBRID.md) for setup and limitations.

Hand-configured examples are development cases, not unseen-game evaluation.
Hold out additional game implementations before claiming generalization. This
harness uses a compact JSON coach, not the original full competition-agent
protocol; the three modes are not a controlled ablation of that entire agent.

## Local use

Install NumPy, Pillow and Playwright in a virtual environment, then run
`playwright install chromium`. From this directory:

```sh
python run.py --mode skills --seconds 60 --seeds 0 1 --output results/skills
python run.py --mode idle --seconds 60 --seeds 0 1 --output results/idle
python run.py --mode mock --games breakout --seconds 12 --max-calls 1 --mock-delay 4 --output results/mock
```

For a running local OpenAI-compatible vision server:

```sh
python run.py --mode coach --backend local --model flashnext --api-base http://127.0.0.1:8001/v1
```

For the explicitly requested OpenRouter endpoint, set `OPENROUTER_API_KEY` in your
shell and run `python run.py --mode coach`. The default is exactly
`qwen/qwen3.8-27b:free`; the harness checks live availability, image support and
zero token prices first. It refuses to substitute a different model. No key is
saved in source or results. This endpoint was absent from the live catalog when
checked during implementation, so no model-assisted OpenRouter run was made.

OpenRouter documents 20 requests/minute for `:free` variants and 50/day if less
than $10 of credits have been purchased, or 1,000/day after at least $10 purchased.
This harness defaults to one request every 20 seconds and at most three per
episode. Other applications on the account and provider availability can still
cause rate limiting. See https://openrouter.ai/docs/api-reference/limits.

Screenshots and `results.json` go to the chosen output directory. They include
controller rate, game frame rate, largest tick gap, pending-coach tick count,
raw progress and request status. No model reasoning is logged.

Rebuild the standalone Kaggle benchmark after changing code:

```sh
python build_kaggle.py
```
