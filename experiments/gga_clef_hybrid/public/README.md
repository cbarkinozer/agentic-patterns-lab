# Qwen thinks. CLEF chooses. Functions act.

**GGA public score: 0.255. An experiment, not a demonstrated improvement.**

[Open the Kaggle notebook](https://www.kaggle.com/code/cbarkinozer/gga-qwen-clef-function-player-0-255)

The instinct is simple: a game keeps moving while an LLM thinks. Let a
supervisor develop and repair a small menu of executable behaviors. Let a
decision model choose which behavior to use now. Run its function against the
latest pixels before sending keyboard or mouse input.

| Role | Implementation |
| :--- | :--- |
| Strategy and tool creation | Qwen supervisor, with reusable skills and editable Python controllers |
| Immediate selection | Cloudflare CLEF-Flash's released trained decision head |
| Execution | Deterministic functions, previewed and then rerun on current observations |

This separates expensive reasoning from repeated execution. Whether that
separation produces better or faster play remains an empirical question.
Custom games can break familiar assumptions; templates are starting points,
not a list of solved games.

## Evidence

One official submission, **60647540**, scored **0.255** using notebook version
**2**. The source notebook reports **0.429**. We did not reproduce that baseline
under matched conditions, so the comparison cannot isolate CLEF's effect. The
hybrid has not demonstrated an improvement, and the gap is substantial.

The four public practice games retain upstream scripted solvers. The aggregate
score therefore includes inherited behavior; it is not a CLEF-only score.
A separate [90-episode study](../runs/repairs_v4/repeated_gpu/version1/RESULTS.md)
found no consistent advantage for our budget-aware extension over the simpler
function player. That extension is not the scored configuration.

The early server started in **97.5 seconds** in the scored version's development
run. Both models took **32.9 minutes** to become ready; fallback probes cover
that interval. Endpoint smoke tests establish functionality, not good gameplay
or the official rerun's timing. No latency, energy or generalization improvement
has been established.

## Code and reproduction

The public reading edition changes explanations and collapsed-cell metadata.
**All 26 executable cells match scored version 2 exactly.** The full notebook
retains the inherited infrastructure so it can actually run; it is not a
50-line replacement for the serving stack.

Start reading the extracted, unchanged core in:

- [competition_agent.py](src/clef/competition_agent.py): supervisor → player → input.
- [hybrid.py](src/clef/hybrid.py): menus, previews, validation and fresh-frame execution.
- [decision_backend.py](src/clef/decision_backend.py): CLEF's typed action choices.
- [startup.py](src/clef/startup.py): background loading and fallback handoff.

`src/` is a readable view of the embedded package, not a standalone replacement
for the complete notebook. Copy the Kaggle notebook with its attached sources,
use RTX Pro 6000 and run all cells. Internet remains off for evaluation. Ordinary
Save & Run creates a placeholder; official submission triggers scored play.
The CLEF revision is pinned; Kaggle runtime and upstream cache changes can still
affect reproduction. A repeat score is not guaranteed.

Rebuild the reading edition locally with
`python -m clef.build_public_notebook` from `../gga-skills/`.

## Credit

Built on [ozertuu's GGA Agent 0.429+](https://www.kaggle.com/code/ozertuu/gga-agent-0-429),
with the QwenFN runtime, background-coach lineage, serving stack and public
sample solvers credited in the notebook. The original already used an
actor–coach design and generated controllers. We do not claim those ideas or
the models as ours, or claim priority for the general architecture.

Our contribution is the CLEF-based selection over supervisor-defined
skills/functions, its integration and the reported experiments.
[Cloudflare supplies CLEF-Flash](https://huggingface.co/Cloudflare/clef-flash).
Original comments, upstream attribution and third-party licenses/notices are
retained. This publication does not relicense upstream code or model weights.

A matched original baseline and controller-only ablation are the next useful
tests. Future gains are a hypothesis, not a result.
