"""Safety gate: run every check, report all failures, exit non-zero if any fail.

Fast (default, run after every change):
  ruff check, ruff format --check, basedpyright, check_dynamic, pytest,
  CrossHair on [tool.safe-python] contract_modules.
--full (before finishing a task / in CI): also mutmut on the configured
  source_paths, reporting surviving mutants.

Run from the project root:  uv run python scripts/gate.py [--full]
Each tool is run through `uv run` when a uv.lock exists, else directly.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path
from typing import Any, cast

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent


Result = tuple[str, bool, float, str]


def load_config() -> dict[str, Any]:
    pyproject = ROOT / "pyproject.toml"
    if not pyproject.exists():
        return {}
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    return cast("dict[str, Any]", data.get("tool", {}))


def cmd(*args: str) -> list[str]:
    if (ROOT / "uv.lock").exists() and shutil.which("uv"):
        return ["uv", "run", "--quiet", *args]
    return list(args)


def run(name: str, argv: list[str], results: list[Result]) -> bool:
    start = time.perf_counter()
    try:
        # fixed tool argv built in this file, no user input
        proc = subprocess.run(  # noqa: S603
            argv, cwd=ROOT, capture_output=True, text=True, check=False
        )
        ok, out = proc.returncode == 0, (proc.stdout + proc.stderr).strip()
    except FileNotFoundError as exc:
        ok, out = False, f"not installed: {exc.filename} (see references/config.md)"
    elapsed = time.perf_counter() - start
    results.append((name, ok, elapsed, out))
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {name} ({elapsed:.1f}s)", flush=True)
    if not ok:
        tail = "\n".join(out.splitlines()[-40:])
        print("    " + tail.replace("\n", "\n    "), flush=True)
    return ok


def main(argv: list[str]) -> int:
    full = "--full" in argv
    tool = load_config()
    sp = cast("dict[str, Any]", tool.get("safe-python", {}))
    contract_modules = [str(m) for m in cast("list[Any]", sp.get("contract_modules", []))]
    timeout = str(cast("int", sp.get("crosshair_per_condition_timeout", 10)))
    # Checks switched off during a gradual rollout, by name, e.g. ["ruff format"].
    skip = {str(x) for x in cast("list[Any]", sp.get("skip", []))}
    results: list[Result] = []

    def step(name: str, argv: list[str]) -> None:
        if name in skip:
            print(f"[SKIP] {name} (in [tool.safe-python] skip)")
        else:
            run(name, argv, results)

    step("ruff check", cmd("ruff", "check", "."))
    step("ruff format", cmd("ruff", "format", "--check", "."))
    step("basedpyright", cmd("basedpyright"))
    step("check_dynamic", cmd("python", str(HERE / "check_dynamic.py")))
    if (ROOT / "tests").exists():
        step("pytest", cmd("pytest"))
    if "crosshair" in skip:
        print("[SKIP] crosshair (in [tool.safe-python] skip)")
    elif contract_modules:
        missing = [m for m in contract_modules if not (ROOT / m).exists()]
        if missing:
            results.append(("crosshair", False, 0.0, f"missing contract modules: {missing}"))
            print(f"[FAIL] crosshair: missing contract modules {missing}")
        else:
            run("crosshair", cmd("crosshair", "check", "--analysis_kind=PEP316,asserts",
                                 f"--per_condition_timeout={timeout}", *contract_modules),
                results)
    else:
        print("[SKIP] crosshair (no [tool.safe-python] contract_modules)")

    if full:
        if "mutmut" in tool:
            if run("mutmut run", cmd("mutmut", "run"), results):
                proc = subprocess.run(  # noqa: S603 -- fixed tool argv
                    cmd("mutmut", "results"), cwd=ROOT, capture_output=True, text=True,
                    check=False,
                )
                survived = [ln.strip() for ln in proc.stdout.splitlines() if "survived" in ln]
                if survived:
                    print(f"[WARN] mutmut: {len(survived)} surviving mutant(s) -> untested "
                          "behaviour; add tests (see `mutmut show <name>`):")
                    for ln in survived[:20]:
                        print(f"    {ln}")
        else:
            print("[SKIP] mutmut (no [tool.mutmut] in pyproject.toml)")

    failed = [name for name, ok, _, _ in results if not ok]
    print(f"\ngate: {len(results) - len(failed)}/{len(results)} passed"
          + (f"; FAILED: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
