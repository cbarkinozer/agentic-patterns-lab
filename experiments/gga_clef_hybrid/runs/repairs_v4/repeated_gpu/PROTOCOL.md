# Frozen V4 repeated experiment

Private Kaggle kernel: https://www.kaggle.com/code/cbarkinozer/gga-repairs-v4-repeated

Three repeats of each fixed game/seed/arm: 5 games × 2 seeds × 3 arms × 3 repeats = 90 episodes. Each episode lasts 45 seconds, 20 FPS, target 5 Hz control. Expected measured play time is 67.5 minutes, plus model startup and episode overhead. Both actual models run on Kaggle; no local GPU inference.

Arm order rotates across the six repeat/seed blocks. Each fixed seed sees all three arm positions across repeats. Game order is fixed. Launch helpers are disabled across arms; optional schema transport remains disabled until endpoint support is verified. Warmup is outside measured episodes. Per-repeat output directories prevent screenshot overwrites. The frozen notebook and manifest hashes identify this configuration.

Download only repeated-experiment.json, gpu-preflight.json and logs; do not download cached model weights. Run `python -m benchmark.summarize_repeated RESULTS.json RESULTS.md` from gga-skills. The summarizer requires matched repeat identities and reports per-game/seed means, sample SDs, ranges and paired progress differences. It rejects duplicates and incomplete matching.

This estimates end-to-end variance, including real-time scheduling; it is not Pass@3. Three repeats offer limited precision. Native browser timing differs from the official gateway. Comparing the repaired bundle with prompt and legacy functions does not isolate its individual changes or causally establish improvement over frozen V3. Official startup compliance remains unresolved. No official competition submission.
