# LLM supervisor + CLEF player + executable functions

Implemented in `hybrid.py`, `decision_backend.py` and the benchmark's `hybrid`
mode. The competition protocol adapter is implemented and loads in a normal
commit. **V5 version 2 scored 0.255 public**, submission 60647540. Improvement
over the source notebook's reported 0.429 has not been demonstrated; the baseline
was not reproduced under matched conditions. See the [public reading guide](../../public/README.md).

```mermaid
flowchart LR
    Images[Live screenshots] --> Coach[Main LLM: rules, strategy, code]
    Coach --> Plan[Versioned instructions and function menu]
    Images --> Functions[Function previews on current pixels]
    Plan --> Functions
    Plan --> CLEF[CLEF: immediate choice]
    Functions --> CLEF
    Images --> CLEF
    CLEF --> Execute[Run selected function on newest pixels]
    Execute --> Input[Keyboard and mouse input]
    Execute --> Feedback[Runtime errors and recent choices]
    Feedback --> Coach
```

The supervisor initially selects and configures skills or writes short functions.
It supplies a game-specific instruction and a menu of at most eight choices.
CLEF selects a choice using two images and current function outputs. The
supervisor can replace the instruction, options, parameters and code later,
using visible gameplay and runtime diagnostics. It cannot directly override the
player with an `action` field in this mode.

Each option is either a library `skill`, custom `code` with `control(s)`, or an
immediate `command`. A release/wait option is always available. Functions can
combine calculation, perception and input generation; helpers do not have to
be complete game solvers. CLEF decides which behavior to use now.

Example supervisor response (colours are specific to the public Breakout sample):

```json
{
  "plan": {
    "instructions": "Move the cyan paddle to return the ball. Launch only when the ball is stopped. Prefer follow_ball during play; wait when observations are uncertain.",
    "options": [
      {
        "name": "follow_ball",
        "description": "Track the visible ball with the paddle",
        "skill": {
          "name": "paddle_follow",
          "params": {
            "player_rgb": [0, 255, 255],
            "target_rgb": [211, 211, 211],
            "tol": 20,
            "target_max_w": 40,
            "target_max_h": 40
          }
        }
      },
      {"name": "launch", "description": "Launch a stopped ball", "command": "tap Space"}
    ]
  },
  "review": {"decision": "switch", "evidence": "Visible ball and paddle match this mechanic; success has not yet been established."}
}
```

Omitting `plan` keeps it. `plan:null` clears functions and restores the raw
keyboard menu. A supplied plan replaces all options atomically. Every function
must compile and, when frames exist, pass the original recent-frame trial;
otherwise the previous plan is kept and the rejection is returned to the coach.
Compiler/trial success checks execution, not strategic correctness.

Previews use isolated memory and freshly compiled globals. They do not consume
the live function's cooldown or commit actions. CLEF's selected function runs
again against current pixels. If it is now unavailable, input is released.
Use deterministic functions with mutable state in `s.mem`; globals are not a
supported memory interface. Unchanged function source retains its committed
memory across plan updates. Changed source starts fresh. Reviews reset for each
game and are bounded to eight entries. They are self-reported observations,
not verified rewards or calibrated accuracy.

There is one outstanding CLEF request and one outstanding supervisor request.
Both run in workers. Superseded plan decisions and stale decisions are discarded.
An input lease releases held controls if decisions stop arriving. Keyboard and
mouse holds are supported, including simultaneous movement and aiming/firing.
The evaluator reads game state only after play; neither model receives it.

## Running and comparing

Provide the downloaded CLEF release locally and a running, image-capable main
LLM at an OpenAI-compatible endpoint. The supervisor model is not loaded or
silently replaced by this harness. Choose its actual served model name.

```sh
python benchmark/run.py --mode clef --clef-path /path/to/clef-flash --seconds 60 --seeds 0 1 --output benchmark/results/clef-direct
python benchmark/run.py --mode hybrid --hybrid-variant prompt --clef-path /path/to/clef-flash --backend local --api-base http://127.0.0.1:8001/v1 --model SERVED_MODEL_NAME --seconds 60 --seeds 0 1 --output benchmark/results/clef-supervised
python benchmark/run.py --mode hybrid --hybrid-variant functions --clef-path /path/to/clef-flash --backend local --api-base http://127.0.0.1:8001/v1 --model SERVED_MODEL_NAME --seconds 60 --seeds 0 1 --output benchmark/results/clef-functions
```

The prompt-only variant rejects skill/code options, so the function contribution
can be tested separately. Use the same games, seeds, episode lengths, supervisor
budgets and hardware. Reversed-control and lethal-edge Snake variants are now
included. More held-out game identities are needed before testing generalization.

The actual co-resident v2 experiment completed with both models on one RTX Pro
6000, occupying 92,907 / 97,887 MiB after loading. Qwen disables its MTP drafter
and caps KV tokens to fit beside CLEF. Fifteen 30-second episodes compared the
three modes on five examples at 20 FPS / 5 Hz. Results were mixed; see the
experiment archive's `runs/co_resident_v2/RESULTS.md`. That screening has no
official score of its own; V5's later 0.255 result is separate. The earlier generated CLEF smoke notebook still defaults to the
separate direct-action experiment. Use Kaggle/Colab for actual models; do not
use the occupied Mac Mini GPU.

## Local validation

`test_hybrid.py` exercises real controller compilation/execution with mocked
model responses: atomic plan replacement, fresh-frame execution, isolated
preview memory, version invalidation, source feedback and prompt-only constraints.
`smoke_hybrid.py` runs a live browser game for five seconds with **both models
mocked**, applying an initial library function and then a code revision while
the game keeps running. Its output is under
`benchmark/results/hybrid-mocked-live/results.json`; this is a plumbing check,
not a CLEF or supervisor quality measurement.

```sh
python -m unittest discover -s clef -p 'test_*.py' -v
python clef/smoke_hybrid.py
```
