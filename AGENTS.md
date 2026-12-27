* Commit at necessary points, push your commits yourself but do NOT commit agent name as author.
* Take notes on AGENT_README.md (not README.md, which is the human-facing overview) about our hypothesis, findings and our conclusions.
## Safety gate (safe-fast-python skill, adopted 2026-12-28)
- After every code change run `uv run python scripts/gate.py` and fix what it reports
  (ruff, basedpyright, dynamic-feature check, pytest; CrossHair once contract modules are
  listed). Do not finish with a failing gate.
- Ratchet mode: findings that existed on 2026-12-28 are recorded (ruff `ignore` list marked
  "ratchet" and `.basedpyright/baseline.json`); only NEW findings fail. When you fix old ones,
  shrink the list / run `uv run basedpyright --writebaseline`. Never add to them to pass.
- Never weaken a check to make it pass: no new `# type: ignore`, `Any`, `# noqa`,
  `# dynamic-ok`, skipped tests or loosened asserts without a written reason on the same
  line, and say so in your report.
- Contracts (docstring `pre:`/`post:`/`intent:` lines in `[tool.safe-python]
  contract_modules`) are the spec: changing one needs explicit user approval.
- Lab-specific: cleanup of harness/pattern code must keep every generated prompt
  byte-identical (check with the mock provider), or it breaks comparability with past runs.
