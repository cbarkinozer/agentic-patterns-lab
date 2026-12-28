# GGA reusable controller skills

Upload `gga-agent-skills.ipynb` to Kaggle and attach the same competition, model,
drafter, wheelhouse and serving-cache inputs as the original notebook. Run cells
in order. The skill library is embedded; no extra skill dataset is necessary.
The original downloaded notebook is preserved.

The new [LLM supervisor + CLEF player architecture](clef/HYBRID.md) is available
in the development harness with `--mode hybrid`. The main model owns the
instructions and function menu; CLEF owns immediate choices. Function outputs
are recomputed on current pixels before execution. The actual co-resident GPU
pilot and the GGA protocol adapter now run. Results are mixed, and official
competition improvement remains unmeasured. See the archive's
`runs/co_resident_v2/RESULTS.md`; local integration tests use mocked models.

The thinking coach sees a compact skill catalog and the source of two relevant
templates. Retrieval uses keyword overlap with the brief and coach notes, with
the active skill included. The coach selects the actual skill; retrieval does
not automatically start a controller.

Example reply fields:

```text
MODE: live
SKILL: {"name":"paddle_follow","params":{"player_rgb":[240,240,240],"target_rgb":[255,255,0],"negative":"ArrowLeft","positive":"ArrowRight"}}
CODE: skill
```

The coach must establish colours and controls from observations. Default colours
are placeholders. Controllers use the original 0–999 cropped-view coordinates.
`CODE: keep` renews the current controller; `CODE: none` stops it. The existing
`CODE:` Python interface remains available to edit a template or invent a new
controller. Complete edited code must include its `P` parameter dictionary.

Included skills:

| Name | Assumptions and decisions |
| --- | --- |
| `aim_retreat` | Screen-axis movement; aim at nearest coloured target; approach or retreat by distance; avoid moving further into screen edges. |
| `dodge` | Screen-axis movement; choose among four short moves and staying by minimum distance to visible threats. No obstacle/path model. |
| `paddle_follow` | Follow a coloured target on a configured axis, using tracked velocity when available and a deadband. No bounce simulation. |
| `merge_cycle` | Unlimited-move 2048-like games only; alternate corner directions with periodic escape. No board search. |
| `collect_goal` | Approach visible resources/goals in open space; return control if position stalls. |
| `lane_avoid` | Choose among three calibrated lanes by visible hazard clearance. |
| `flap_band` | Tap with a cooldown to maintain a configured altitude; varying gaps need target updates. |
| `platform_jump` | Move right and jump at visible obstacles; gaps and precision landings need custom planning. |
| `grid_path` | Bounded BFS on a calibrated visible grid, up to 12×12 cells, around rectangular wall blobs. |
| `click_target` | Click configured visible targets with a cooldown; purchases and economics require planning. |

The [32-archetype approach index](APPROACHES.md) covers the proposed ten genres,
including familiar mechanics such as Snake, Sokoban, Tetris, Pong and Breakout.
These are original templates and planning guidance, not copied game solvers.
Some recipes have no executable starter: Sokoban needs push search, Tetris needs
board extraction and placement evaluation, and strategy games need budget/state
models. Naming a genre does not implement those missing capabilities.

After observing play, the coach can record a review alongside its next action:

```text
SKILL_REVIEW: {"decision":"tune","evidence":"Ball passed below the paddle twice; tracking lagged"}
SKILL: {"name":"paddle_follow","params":{"lead_s":0.3}}
CODE: skill
```

Supply the full calibrated parameter configuration when tuning: omitted fields
use library defaults, rather than the previous activation's values. `keep`,
`tune`, `edit`, `switch` and `stop` reviews record the coach's interpretation of
actual observations. Reviews alone do not execute changes. Eight recent reviews
are retained per game. Edited controllers retain their parent skill and their
current source is shown to the coach so it can edit them again. This is in-game
adaptation, not persistent training or a measured accuracy estimator. Screenshots
and visible score changes must support claims of improvement.

The first three release inputs when required objects disappear and return `DONE`
after a configurable number of missing observations. All use the original
compiler, recent-frame dry run, runtime budget, scene-change guard and actor
fallback. Dry runs check execution, not whether actions will score well.
Skill activations, rejections and handbacks appear in `SKILL_RUNTIME` for the
coach; object-query traces remain in the original `CONTROLLER` feedback.
Events reset between games. These diagnostics are not reward measurements.

This version uses deterministic decisions inside skills. It does not train or
load FastDecisionModel. A learned selector would require game trajectories,
candidate skill labels or outcome targets, and held-out-game evaluation.

## Validation

Local tests use the original notebook's controller compiler, parser, pixel API,
dry-run activation and controller lifecycle. Model serving and competition
transport are stubbed. Notebook Python cells are syntax checked and saved
outputs are cleared. Separate GPU experiments and their limits are documented in
[KAGGLE_RESULTS.md](benchmark/KAGGLE_RESULTS.md). The expanded ten-skill library
has local integration coverage; those GPU experiments used the earlier four-skill
library. Live competition gameplay and the expanded catalog's generalization
have not been measured.

To reproduce (Python with NumPy and Pillow):

```sh
python3 test_skills.py
python3 build_notebook.py
```

The source notebook reports 0.429; this version has no measured leaderboard score
or speed improvement. Retained sample-game solvers bypass the new skill layer.
For a general-agent evaluation, instantiate `StartStepAgent()` instead of the
final `Agent()` router in a separate local evaluation harness. Compare original
and modified versions on the same games, seeds, hardware and time budget, and
hold entire game identities out of training if adding a learned selector.

The builder preserves original source and attribution. Edit `skill_library.py`
and rerun `build_notebook.py` to update the standalone notebook.
