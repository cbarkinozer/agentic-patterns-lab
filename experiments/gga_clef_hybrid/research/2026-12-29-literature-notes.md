# Research context and next experiments — 29 December 2026

Curated from the user's research summary and a primary-source review. This is
a research map, not a replicated leaderboard or a commitment to combine every
component. “Verified” below means the source states it; external results remain
the authors' reported measurements. No new model evaluation was run for this note.

## Keep the evaluations separate

| Evaluation | Scope | How we will use it |
| --- | --- | --- |
| Kaggle GGA | 32 games; four practice games available | Deployment constraints and official score |
| Older GG Agents website results | November 21 snapshot, 32-game normalized scores | Historical context, not live Kaggle standings |
| New GG Agents research | 100 private games; primary ranking by Elo | Generalization and harness evidence |
| AFK-Bench | 120 tasks across hostile, benign and turn-based games | Continuous execution and recovery |
| GameWorld | 34 games, 170 tasks | Candidate reproducible evaluation environment |
| PlayerBench / OmniGameArena | Additional task and transfer suites | Inspect interfaces and protocols before choosing |

The [December 27 GG Agents paper](https://arxiv.org/html/2612.43281v1)
evaluates 30 models on 100 private games disjoint from the easier Kaggle set.
GPT-6.3 Astra leads; Decider v1.2 and NitroGen lead their respective decision/VLA
categories. The paper reports a >630 Elo gap to the top VLM and no demonstrated
benefit from cross-game persistent artifacts. VLMs can run Python controllers
through Prime Agent; direct decision models use a 255-action loop. These are
different model–harness systems, not a controlled comparison of parameter counts.

Our **0.255** is a Kaggle public score over 16 games with inherited practice
solvers; it must not be ranked against either external research table. See
[our measured audit](../runs/benchmark_audit_2026-12-29/FINDINGS.md).

## The two most relevant methodological references

**[AutoPILOT](https://autopilot-harness.github.io/):** allows primitive actions,
macros and generated closed-loop Python controllers. Its reported gains support
continuous execution between expensive model calls. They do not establish that
an additional neural selector improves a controller. Preserve a controller-only
reference arm when testing our neural actor. The project page reviewed earlier
still marked evaluation code as forthcoming; recheck before integration.

**[TORSI / RealtimeBench](https://arxiv.org/html/2610.20665v1):** a teacher tests
corrections in paused practice between attempts and writes guidance for a fast
student. Validation chooses updates; the teacher is not called during student
gameplay. Reported progress improves from 13.51 to 24.19 after two rounds.
Crucially, actors receive structured state, not raw screenshots. Transfer to
visual games or live teacher interventions is our hypothesis, not its finding.
Its “offline” optimization means between attempts; Kaggle “offline” means no
network. Those restrictions are distinct. Hidden Kaggle games do not provide
the same paused teacher-practice access.

**[Continual Harness](https://arxiv.org/abs/2605.09998):** studies within-run
adaptation of prompts, skills and memory, with Pokemon-focused experiments.
This motivates a bounded experience store; it does not override the negative
cross-game result in the newer GG Agents evaluation. Within-game recovery,
between-attempt improvement and cross-game transfer require separate tests.

## Candidate actors and integration fit

| Candidate | Why inspect it | What is not established |
| --- | --- | --- |
| GameScaling-0.8B/2B-S3 | Game-trained visual keyboard/mouse policy, with instructions and history | Performance on our official practice games; benefit from teacher edits |
| Liquid d1-2B | Typed visual decisions and multiple action questions | Zero-shot gaming quality and our end-to-end latency |
| Liquid d1-omni-600M | Smaller visual decision challenger | Gameplay competence; own card does not report inference latency |
| Game2Player-4B | Game-trained, instruction-conditioned action generation | Comparison under the same live-clock harness and budget |
| Open Pixel2Play | Small policies, instruction input and training pipeline | Browser/Kaggle adapter and effectiveness of changing guidance |
| NitroGen | Gameplay-specific policy reference | Drop-in keyboard/mouse and teacher-text conditioning |
| CLEF-Flash | Existing implemented reference | Whether its extra selection layer is beneficial |
| Lumine 2 | Memory and serving architecture reference | Practical fit and behavior on our chosen game |

[GameScaling's repository](https://github.com/THUSI-Lab/GameScaling) documents
S3 as a diverse-game mixture, while S1 is Minecraft-only. It emits a 200 ms
chunk with six approximately 33 ms button groups and mouse displacement. Keep
its checkpoint chat template and parsing contract; preserve held buttons across
chunks. It is generative, with reasoning optional, not a zero-token classifier.
The repository releases inference/evaluation code, not training code or gameplay
data. Its linked showcase clips are explicitly described as time-paused
rollouts, so they do not establish our real-time latency.

Direct checkpoint: [GameScaling-2B-S3](https://huggingface.co/THUSI-Lab/GameScaling-2B-S3).
Our 20 FPS GGA executor cannot assume native 33 ms substeps map exactly to its
50 ms frame grid. Test action translation, taps, holds, release timing and mouse
displacements before comparing model quality.

[Open P2P](https://github.com/elefant-ai/open-p2p) documents 150M–1.2B models,
image/text inputs, keyboard/mouse outputs and a training pipeline. Linux offline
inference is supported, while the supplied live integration uses Windows/Recap.
Text mode is chosen at startup. This is an adapter task, not a ready browser
benchmark baseline. Check text-guidance behavior before investing in training.

[Game2Player-4B](https://huggingface.co/game2player/Game2Player-4B) generates
computer-use tool calls from screenshots, instructions and recent history.
Do not compare its output-token costs with decision-head calls as if their
interfaces were identical. The supplied user summary's full PlayerBench counts
and per-model table have not been independently audited here.

[NitroGen's inspected checkpoint](https://huggingface.co/nvidia/NitroGen)
is **493M**, rather than approximately 1B. It maps images to gamepad actions;
teacher-text conditioning is not part of its documented input interface.

[Lumine 2](https://arxiv.org/abs/2612.02332) reports long-session AAA gameplay
using recent and episodic visual history with specialized serving. Treat its
long-game accomplishments as author reports, not evidence of performance on
our browser games. Model/data release usability and licensing need inspection
before integration; they have not been tested here.

For [d1-2B](https://huggingface.co/LiquidAI/d1-2B), the headline 5.7 ms H100
number is not our screenshot-to-action latency; the card separately reports
12.3 ms for a 384 px picture under its warm compiled setup. Measure capture,
preprocessing, history, inference and action scheduling together on Kaggle.
The [600M card](https://huggingface.co/LiquidAI/d1-omni-600M) makes no latency
claim. Neither checkpoint inherits the old benchmark's d1.2 API score by name.

## Architectural implication: one owner of the inputs

Our proposed combination remains a hypothesis. A neural actor, a generated
controller and a macro must not independently write to the same keyboard or
mouse. Use one executor and an explicit active policy mode:

```text
Screenshots + brief + recent actions
                 |
        active policy mode
       /         |         \
small actor   controller   macro
       \         |         /
           one executor
                 |
       visible outcomes / trace
                 |
    asynchronous strategist, when needed
```

The strategist may update concise guidance or propose a versioned policy-mode
change. It should not overwrite a newer action with an old response. Keep
button state continuous; cancel obsolete actions on handoff and apply a
bounded watchdog. “Stuck” should use visible outcomes and repeated behavior,
not model confidence alone. Save complete diagnostic traces separately from
the small context sent to the model.

Avoid introducing all three execution modes in the first trial. First compare
a small visual actor with the controller-only reference. Add mode switching
only when the simpler arms can be measured and diagnosed reliably.

## Revised experiment priorities — proposed, not launched

1. Freeze one game's metric, seeds, episode duration and action semantics.
   Disable any inherited scripted solver when measuring the new architecture.
   Resolve the known Breakout calibration/launch issue before interpreting its
   scores; do not change the published scored notebook.
2. Screen **GameScaling-2B-S3 and d1-2B** as complementary first candidates:
   game-specific training versus typed decision selection. Then try 0.8B/600M
   challengers if the first pair is promising. Keep the existing CLEF/reference
   configuration rather than launching the entire shortlist.
3. For the selected actor, compare brief-only, initial teacher guidance and
   event-triggered teacher guidance. Separately test between-attempt,
   validation-gated instruction revision inspired by TORSI. This isolates
   online intervention from offline prompt optimization.
4. Use three repeats per fixed development seed, then untouched seeds and
   mechanic variants. Report native progress, failure/recovery, end-to-end
   p50/p95 latency, action validity, model interventions and memory. Compare
   latency with and without teacher GPU co-residency.
5. Consider behavior cloning only after validating the observation/action
   adapter and establishing a useful teacher/reference trajectory source.
   Weight training, prompt changes and reusable-script retrieval are separate
   interventions and need separate ablations.

All GPU inference stays on Kaggle/Colab. This note starts no GPU jobs, training,
downloads of model weights, automatic publication or competition submissions.
Open weights, source availability, training-data access and permission to
redistribute game assets must remain distinct in our documentation.

## Additional sources retained from the user summary

- [GameWorld](https://arxiv.org/abs/2604.07429): abstract confirms 34 games and
  170 state-verifiable tasks; choose a consistent computer-use interface.
- [Prime Agent](https://github.com/PrimeIntellect-ai/prime-agent): persistent
  agent harness reference; reusing it is different from having implemented our
  own persistent memory or demonstrated cross-game learning.
- [Game2Player / PlayerBench](https://github.com/game2player/Game2Player):
  inspect task availability, exclusions and live-clock settings before use.
- [AutoPILOT paper](https://arxiv.org/abs/2611.28202): retain alongside its
  project page for a deeper protocol review.
- [OmniGameArena](https://github.com/THUSI-Lab/GameScaling/tree/main/evaluation):
  follow its evaluation integration and upstream asset instructions.

The full numeric model tables in the supplied summary are not copied as a new
verified leaderboard. Dates, checkpoint identities, action interfaces, clock
settings and metric definitions must accompany any later comparison.
