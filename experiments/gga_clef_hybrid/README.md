# Real-time supervisor–player experiment

An isolated agentic-pattern experiment for the Generalist Gaming Agent
competition. A large LLM manages strategy and executable tools; CLEF-Flash
selects actions while the game keeps running. The existing unit-test-generation
experiments are unchanged.

**Official public score: 0.255**, submission 60647540, V5 notebook version 2.
This has not demonstrated an improvement over the starting notebook's reported
0.429, which we have not reproduced under matched conditions.
Start with the [concise public explanation and readable code](public/README.md)
or the [Kaggle notebook](https://www.kaggle.com/code/cbarkinozer/gga-qwen-clef-function-player-0-255).

Research context, hypotheses, findings and open questions are in
[AGENT_README.md](AGENT_README.md). Implementation details are in
[gga-skills/clef/HYBRID.md](gga-skills/clef/HYBRID.md).

## What is here

- `gga-agent-0-429.ipynb`: unchanged public starting notebook supplied by the user;
  its original authorship and credits are retained.
- `gga-skills/`: skill catalog, hybrid player, supervisor protocol, competition
  adapter, notebook builders, public example games and local tests.
- `runs/co_resident_v2/`: exact notebook and metadata uploaded for the live GPU
  experiment, frozen separately from later source edits.
- `provenance.json`: source hashes, model revision and experiment configuration.
- Earlier raw GPU results remain at the paths referenced by
  [KAGGLE_RESULTS.md](gga-skills/benchmark/KAGGLE_RESULTS.md).

Small-game progress counts must not be converted into a Kaggle score. Earlier
screenings and the [V3 budget-aware follow-up](gga-skills/clef/BUDGETED.md) are
complete. The [repeated V4 study](runs/repairs_v4/repeated_gpu/version1/RESULTS.md)
found no consistent advantage for the budgeted extension. The scored V5 uses
the simpler function player; its [official outcome](runs/startup_v5/version2/OUTCOME.md)
and receipt are archived separately.

## Local validation

Use an isolated Python 3.11 environment. The pinned dependencies below are for
the local harness/tests, not the CUDA model environment.
Real model runs use the configured Kaggle/Colab GPU environment; the Mac Mini
GPU is occupied and must not be used for model inference for this experiment.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-local.txt
.venv/bin/python -m playwright install chromium
cd gga-skills
../.venv/bin/python test_skills.py
../.venv/bin/python -m unittest discover -s clef -p 'test_*.py' -v
../.venv/bin/python -m unittest discover -s benchmark -p 'test_*.py' -v
../.venv/bin/python clef/smoke_hybrid.py
```

The live-browser smoke uses **mocked models** and is not a model-quality test.
The repository gate already excludes `experiments/`; run these experiment tests
separately as well as the required root `uv run python scripts/gate.py`.

For real model runs, use the pinned public CLEF release and a running vision LLM
endpoint, or the private Kaggle workflow described in the implementation docs.
Weights, wheel bundles, credentials and downloaded competition framework files
are not archived here. Model loading uses the release's actual trained choice
head, not `generate()` or a newly initialized head. CLEF is Apache-2.0; browser
example sources and CC0 attribution are included alongside each game.

## Comparison before submission

Compare direct CLEF, supervisor prompts/command choices, and supervisor-defined
functions on the same games, seeds and timing. The suite includes original
Breakout/Pong/Snake examples plus reversed-control and lethal-edge Snake
variants. A promising short run needs longer multi-seed checks and a comparison
with the complete starting agent before spending an official submission.

Kaggle notebook commits do not consume a competition submission. V4's official
submission failed at inference serving. V5 version 2 completed and scored 0.255;
the public reading edition preserves its executable cells unchanged.

The completed [V3 comparison](runs/budgeted_v3/version2/RESULTS.md) reduced
model calls but did not show a general progress improvement. It is exploratory:
two different seeds do not measure repeat variance at a fixed seed. Confirmation
requires at least three independent repeats per fixed game/seed/configuration.
