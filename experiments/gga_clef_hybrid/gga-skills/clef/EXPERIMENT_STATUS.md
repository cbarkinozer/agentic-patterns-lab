# Private hybrid experiment status

User preference: test public examples and custom rule variants before consuming
an official submission. Keep notebooks private; no publication. The reported
source score of 0.429 is a reference, not an independently reproduced baseline.

Private notebook: https://www.kaggle.com/code/cbarkinozer/gga-hybrid-local-experiment

- Version 1: Qwen setup failed before gameplay. Four Mamba state slots could not
  serve even one request: the server requires five slots/request in this setup.
  Original manager automatically retries until its startup deadline. No gameplay
  conclusion can be drawn. No official submission was made.
- Version 2: state cache increased to eight slots. Qwen remains the original
  4-bit model, with its MTP drafter disabled and total KV tokens capped at 32768.
  Uses actual CLEF-Flash with its trained head, and the offline pinned cache.
  It warms CLEF outside episodes and runs at 20 FPS / 5 Hz. Completed; all 15 episodes finished.

Five games: public CC0 Breakout, Pong, Snake; custom reversed-key Snake and
lethal-edge Snake. The custom mechanics pass live-browser environment tests.
Each condition runs 30 seconds, seed 0: direct CLEF, supervisor prompts and
commands, supervisor function menu. This is a first screening, not sufficient
evidence of leaderboard improvement. Hidden Kaggle games are unavailable locally.

Version 2 completed successfully. The repository archive has the raw results and interpretation under `runs/co_resident_v2/`. Downloaded `hybrid-experiment.json` and logs are retained locally. Summarize with
`python benchmark/summarize_hybrid.py INPUT_JSON OUTPUT_MD`. Compare progress,
failures, inference latency, accepted coach responses and installed plans. Do
not convert raw sample counts or mean proxies into a predicted Kaggle score.

`build_submission(seconds=60, seeds=(0,1,2), game_fps=20)` can build a longer
follow-up. It rotates condition order across seeds. Later local source changes
(bounded pixel-query diagnostics, cleanup/draining and configurable suite) do
not alter already uploaded versions. Keep track of each frozen version's code.

The competition protocol adapter is implemented and locally tested against the
original runtime. The generated notebook preserves original sample solvers and
attribution. In a normal commit its final inference server only creates the
placeholder artifact. Committing the notebook is not a competition submission.
The official run takes about six hours and the account permits one submission
per day; current official submission count is zero.
