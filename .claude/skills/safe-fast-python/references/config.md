# Level 1 configuration

Tested 2026-12-28 with ruff (uvx latest), basedpyright 1.40, mutmut 3.10,
hypothesis, crosshair-tool 0.0.118, Python 3.12. Check versions if much later.

## Dev dependencies

```bash
uv add --dev ruff basedpyright pytest hypothesis mutmut crosshair-tool
```

(No uv? `pip install` the same names into the project's venv.)

## pyproject.toml blocks

```toml
[tool.ruff]
line-length = 100
extend-exclude = ["mutants"]   # mutmut's working copy

[tool.ruff.lint]
# E/F/W basics, I imports, B bugbear, UP pyupgrade, S bandit (security),
# SIM simplify, RUF ruff-specific, PTH pathlib, ANN annotations.
select = ["E", "F", "W", "I", "B", "UP", "S", "SIM", "RUF", "PTH", "ANN"]
ignore = []

[tool.ruff.lint.per-file-ignores]
# asserts are the point of tests and contracts
"tests/**" = ["S101", "ANN"]
# only for modules using assert-style contracts, e.g.:
# "src/app/pricing.py" = ["S101"]

[tool.basedpyright]
typeCheckingMode = "strict"
exclude = ["mutants", ".venv", "**/__pycache__"]
# reportAny etc. come with "all"; strict is the sensible default.
# For gradual rollout on existing code, use "standard" globally and list strict
# paths instead:
# typeCheckingMode = "standard"
# strict = ["src/app/domain", "src/app/pricing.py"]

[tool.pytest.ini_options]
addopts = "-q"
testpaths = ["tests"]
norecursedirs = ["mutants", ".venv", "build", "dist"]   # mutmut copies tests into mutants/

[tool.mutmut]
# mutmut 3: the key is source_paths (paths_to_mutate is deprecated).
source_paths = ["src/app"]

[tool.safe-python]
# Level 2 modules: checked by CrossHair in the gate. Paths relative to the root.
contract_modules = []
# Seconds CrossHair may spend per function (default 10).
crosshair_per_condition_timeout = 10
# Checks switched off during a gradual rollout, by name: "ruff check",
# "ruff format", "basedpyright", "check_dynamic", "pytest", "crosshair".
skip = []
```

## Adopting on an existing codebase (ratchet)

Goal: new code meets the bar today, old code catches up over time, and the
gate never fails on errors nobody introduced.

- **basedpyright baseline:** `uv run basedpyright --writebaseline` records the
  current errors in `.basedpyright/baseline.json` (commit it). Later runs fail
  only on new errors; fixed errors drop out when you rewrite the baseline.
  Start in `"standard"` mode and list `strict = [...]` paths for new modules.
- **ruff:** it has no baseline. Put the rules that currently fail in `ignore`
  with a `# ratchet` comment and remove them one by one as they get fixed
  (`ruff check --statistics` shows the counts).
- **ruff format:** reformatting a whole repo is a big diff; put
  `"ruff format"` in `skip` until a quiet moment, then format in one commit.

Notes:
- `ruff` S101 (use of assert) is ignored only for tests and contract modules;
  elsewhere an assert is usually a disguised runtime check that vanishes under
  `python -O`.
- ruff's `S307`/`S102` flag `eval`/`exec`. ruff has **no rule** that bans
  `setattr`/`getattr` with computed names (`B009`/`B010` only cover constant
  names, and `banned-api` on `builtins.setattr` does not fire) — that is what
  `scripts/check_dynamic.py` covers.
- mutmut 3 does not mutate decorated functions. Keep core logic in plain
  functions (another reason contracts are asserts, not decorators).
- Add `mutants/` to `.gitignore` (mutmut's working copy). Without the
  `extend-exclude` / `exclude` / `norecursedirs` lines above, ruff, basedpyright
  and pytest pick up that copy and fail with confusing errors.
- mutmut needs tests that import the package the normal way (`from app.x import
  y`) with a `src/` layout or an installed package.

## pre-commit (optional, runs the fast gate on commit)

`.pre-commit-config.yaml`:

```yaml
repos:
  - repo: local
    hooks:
      - id: safety-gate
        name: safety gate (fast)
        entry: uv run python scripts/gate.py
        language: system
        pass_filenames: false
```

## CI (GitHub Actions sketch)

```yaml
- uses: astral-sh/setup-uv@v6
- run: uv sync --dev
- run: uv run python scripts/gate.py --full
```
