# V4 repeated development results

Cells: mean / sample SD / range. These are real-time end-to-end repeats, not Pass@3 or an official Kaggle score.

| Game / seed | Metric | Prompt | Functions | Budgeted |
| --- | --- | --- | --- | --- |
| breakout / 0 | progress | 0.000 / 0.000 / 0–0 | 0.333 / 0.577 / 0–1 | 0.000 / 0.000 / 0–0 |
| breakout / 0 | failures | 5.667 / 1.155 / 5–7 | 5.333 / 1.155 / 4–6 | 3.667 / 2.887 / 2–7 |
| breakout / 1 | progress | 0.000 / 0.000 / 0–0 | 0.000 / 0.000 / 0–0 | 0.000 / 0.000 / 0–0 |
| breakout / 1 | failures | 7.000 / 0.000 / 7–7 | 7.000 / 0.000 / 7–7 | 2.000 / 0.000 / 2–2 |
| pong / 0 | progress | 2.000 / 1.000 / 1–3 | 3.667 / 0.577 / 3–4 | 3.333 / 0.577 / 3–4 |
| pong / 0 | failures | 4.667 / 2.082 / 3–7 | 0.333 / 0.577 / 0–1 | 1.333 / 1.528 / 0–3 |
| pong / 1 | progress | 2.000 / 0.000 / 2–2 | 3.667 / 0.577 / 3–4 | 3.000 / 1.000 / 2–4 |
| pong / 1 | failures | 4.000 / 0.000 / 4–4 | 0.667 / 1.155 / 0–2 | 1.667 / 2.082 / 0–4 |
| snake / 0 | progress | 0.000 / 0.000 / 0–0 | 0.667 / 0.577 / 0–1 | 1.333 / 1.155 / 0–2 |
| snake / 0 | failures | 0.000 / 0.000 / 0–0 | 0.333 / 0.577 / 0–1 | 0.000 / 0.000 / 0–0 |
| snake / 1 | progress | 0.333 / 0.577 / 0–1 | 1.333 / 1.155 / 0–2 | 1.000 / 1.732 / 0–3 |
| snake / 1 | failures | 0.000 / 0.000 / 0–0 | 0.333 / 0.577 / 0–1 | 0.000 / 0.000 / 0–0 |
| snake_edges / 0 | progress | 1.667 / 0.577 / 1–2 | 2.000 / 1.000 / 1–3 | 1.667 / 0.577 / 1–2 |
| snake_edges / 0 | failures | 6.667 / 2.517 / 4–9 | 7.667 / 3.512 / 4–11 | 8.000 / 3.606 / 5–12 |
| snake_edges / 1 | progress | 2.000 / 1.732 / 1–4 | 1.000 / 0.000 / 1–1 | 2.000 / 0.000 / 2–2 |
| snake_edges / 1 | failures | 9.333 / 4.726 / 4–13 | 7.000 / 2.000 / 5–9 | 8.333 / 2.082 / 6–10 |
| snake_reverse / 0 | progress | 0.000 / 0.000 / 0–0 | 0.333 / 0.577 / 0–1 | 1.333 / 1.155 / 0–2 |
| snake_reverse / 0 | failures | 0.000 / 0.000 / 0–0 | 0.000 / 0.000 / 0–0 | 0.000 / 0.000 / 0–0 |
| snake_reverse / 1 | progress | 0.667 / 1.155 / 0–2 | 0.000 / 0.000 / 0–0 | 0.667 / 1.155 / 0–2 |
| snake_reverse / 1 | failures | 0.000 / 0.000 / 0–0 | 0.000 / 0.000 / 0–0 | 0.000 / 0.000 / 0–0 |

| Game / seed | Paired budgeted − prompt progress | Paired budgeted − functions progress |
| --- | --- | --- |
| breakout / 0 | 0.000 / 0.000 / 0–0 | -0.333 / 0.577 / -1–0 |
| breakout / 1 | 0.000 / 0.000 / 0–0 | 0.000 / 0.000 / 0–0 |
| pong / 0 | 1.333 / 1.528 / 0–3 | -0.333 / 1.155 / -1–1 |
| pong / 1 | 1.000 / 1.000 / 0–2 | -0.667 / 1.155 / -2–0 |
| snake / 0 | 1.333 / 1.155 / 0–2 | 0.667 / 1.528 / -1–2 |
| snake / 1 | 0.667 / 2.082 / -1–3 | -0.333 / 1.528 / -2–1 |
| snake_edges / 0 | 0.000 / 1.000 / -1–1 | -0.333 / 0.577 / -1–0 |
| snake_edges / 1 | 0.000 / 1.732 / -2–1 | 1.000 / 0.000 / 1–1 |
| snake_reverse / 0 | 1.333 / 1.155 / 0–2 | 1.000 / 1.732 / -1–2 |
| snake_reverse / 1 | 0.000 / 0.000 / 0–0 | 0.667 / 1.155 / 0–2 |

Progress is primary; fewer deaths with zero progress do not establish improvement. No raw score pooling across games. Pairing uses the frozen game/seed/repeat; model and scheduler randomness are not controlled. Three repeats provide limited precision. This comparison does not isolate individual repairs or establish a V3-to-V4 causal effect.
