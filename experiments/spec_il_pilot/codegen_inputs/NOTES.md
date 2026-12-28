# Code-generation inputs (2026-12-28)

- `paragraphs/`: `scripts/render_paragraphs.py` renders each template spec as plain
  prose, deterministically, so C0/C1 get exactly the template's facts with no template
  (labels, bullets and numbering removed). The user's agent was not used for this.
- `hidden/`: hidden tests, written by Claude from the reference code, with values
  different from the spec examples, using only the interface the spec states. All 30
  strict-pass against the reference (`scripts/score_oracle_il.py ... hidden`).

Spec gaps (behaviour the spec leaves open, so it is NOT tested):
- get_deleted_tallies: how the session is queried; only error/cleanup rules tested.
- stubs: the branch with .pyi files on disk (prek install/run).
- save: ndarray values (no `_item_` marker); only non-array values checked.
- Lazy imports (discover_and_register_transcript, _render_config_health) are tested
  through `module:` dependencies, which assume the sandbox's import flattening.
