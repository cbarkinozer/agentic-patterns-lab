# CLEF-Flash visual action backend

This uses `Cloudflare/clef-flash` at revision
`22b75507981345858dd152fbd9a6f8c0c4068b0a`, including its trained joint schema
head and vision encoder. It calls the release's `systemone` function; it does
not use text generation or a freshly initialized decision head.

The first experiment asks a single choice question over six immediate inputs:
left, right, up, down, Space and release/wait. The model receives two canvas
screenshots, the controls/goal brief and its previous action. Images are resized
to a maximum side of 384. One background inference request can be outstanding;
the game and controller loop keep running while it computes. Replies over two
seconds old are discarded. Three inference errors disable the model and release
input. Probabilities are not treated as expected game rewards.

This smoke test runs each of the three public CC0 example games for 30 seconds
with one seed. It tests actual model loading, visual decisions, latency and
nonblocking control. It is not the full thinker + learned skill selection
architecture, an unseen-game evaluation, or an official Kaggle score. Do not
compare its raw totals directly with 60-second baseline totals. The Breakout
launch helper is shared with the other active benchmark modes.

Kaggle does not permit internet on this competition's RTX Pro 6000 accelerator.
The deployment therefore has two jobs:

1. `cache_model.py` runs on CPU with internet, downloading the public pinned
   release (about 19 GB) and Python wheels. It saves model source/license too.
2. `gga-clef-benchmark.ipynb` mounts that job's outputs and the competition kit,
   then runs on the GPU entirely offline. It uses the current GPU container
   image, avoiding the inherited CPU image pin diagnosed in the Qwen baseline.

`build_kaggle.py` embeds the harness, game examples and controller parser into
the standalone notebook. `test_decision.py` checks request shape, action mapping,
nonblocking/stale behavior and error handback with a mocked model. Those tests
do not establish model quality or GPU latency; the Kaggle run must measure them.

Model source and license: https://huggingface.co/Cloudflare/clef-flash

The [hybrid architecture](HYBRID.md) now implements supervisor-owned instructions
and function menus, CLEF choices, fresh-frame function execution, versioned
updates and feedback. It can be run with `benchmark/run.py --mode hybrid` and
an existing supervisor endpoint. Its local tests use mocked models; the GPU
results above remain the earlier direct-action smoke experiment. The separate
actual Qwen + CLEF pilot is archived under `runs/co_resident_v2/` and completed
15 matched public/custom episodes with mixed results. No official score exists.
