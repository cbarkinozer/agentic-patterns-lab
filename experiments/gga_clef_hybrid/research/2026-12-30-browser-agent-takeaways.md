# Takeaways from the user's browser-agent discussion (30 Dec 2026)

Source: a summary the user pasted. Its performance and training figures are not
verified here. Checked on the Hugging Face API: `LumineResearch/Lumine2` and
`Lumine2-EN` exist, Apache-2.0, Qwen3.5-9B base, about 9.65B parameters.
Lumine 2 was already listed in 2026-12-29-literature-notes.md.

## Worth acting on
1. **Time in the input.** Our players see one frame and no history, so they cannot
   know direction or speed. Give the last few frames (or a motion overlay) and
   the last actions with their effect. Test as one change.
2. **Action chunking.** One decision returning a short timed sequence reduces the
   cost of latency, which matters because the real game does not wait.
3. **Adaptive thinking.** Ask the teacher when stuck or surprised, not only on a
   fixed period.
4. **Memory across attempts.** Keep what was tried and how it ended.
5. **Metrics:** add stuck frequency and recovery after death to the score.
6. **Held-out games** from outside the competition, never developed against.

## Constraints to keep in mind
- The competition is offline and the game keeps running, so hosted models
  (frontier teacher, Jev) can only measure a ceiling; the entry needs local open
  models. Paused mode is a diagnostic, not the official timing.
- Code-written controllers at run time are allowed by the user's intent only if
  generic; competition rules on this are unchecked.

## Not decided
Lumine 2 as an off-the-shelf reference player: at 16 bits its weights exceed one
T4, so it needs quantising or both GPUs, and its speed there is unknown.
