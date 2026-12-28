"""Subprocess-based pytest sandbox for scoring generated test modules.

Written from scratch -- no code or logic is reused from the paper's own
evaluation harness, only the dataset's `reference_module` field and the
Execution Pass@1 definition (does the generated test run and pass).

Not Docker: a lightweight subprocess with a timeout and basic resource limits,
per the project's sandbox decision (sufficient isolation for this lab stage).

Key wrinkle this must handle: every task's `reference_module` wraps the focal
function inside `class Solution:` as a method, but the context card shown to
the model always presents it as a free function. Models therefore guess at
how to import/call it (seen so far: `from my_module import func_name`, and
one case with no import at all, calling the function as if already in
scope). The sandbox resolves the real function dynamically at import time
inside `_reference.py` (works whether it's a bare function or a Solution
method) and neutralizes whatever import line the model wrote for it, so
scoring reflects test-writing quality, not import-guessing luck.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import re
import resource
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

SANDBOX_TIMEOUT_SECONDS = 120  # matches the paper's sandbox timeout

_REFERENCE_RESOLVER_TEMPLATE = '''

# --- sandbox-injected: resolve {func_name} whether it's a bare function or a
# class method. Classes defined in `_reference` itself come first (`Solution`, the
# TestEval-style wrapper, before others; with the wrapper removed, the unit's real
# class), imported classes only as a fallback -- a stdlib/base class that happens to
# have the same method name (e.g. BufferedIOBase.close) must not win. Private
# `__name` methods are name-mangled inside the class, so `_<Class>__name` is tried too. ---
if "{func_name}" not in globals() or not callable(globals().get("{func_name}")):
    import inspect as _sandbox_inspect
    _sandbox_classes = [o for o in list(globals().values()) if _sandbox_inspect.isclass(o)]
    _sandbox_classes.sort(key=lambda c: (getattr(c, "__module__", "") != __name__, c.__name__ != "Solution"))
    for _sandbox_obj in _sandbox_classes:
        _sandbox_attr = "{func_name}"
        if not hasattr(_sandbox_obj, _sandbox_attr) and _sandbox_attr.startswith("__") \
                and not _sandbox_attr.endswith("__"):
            _sandbox_attr = "_" + _sandbox_obj.__name__.lstrip("_") + _sandbox_attr
        if not hasattr(_sandbox_obj, _sandbox_attr):
            continue
        try:
            _sandbox_instance = _sandbox_obj()
        except TypeError:
            continue
        globals()["{func_name}"] = getattr(_sandbox_instance, _sandbox_attr)
        break
'''
# `reference_module` source for L1-L3 tasks often imports sibling modules from
# the original repo (e.g. `from .bounded_uuid_set import BoundedUUIDSet`) that
# we don't have -- that's inherent to how dependency levels are defined, not
# specific to one task. A last-resort import finder substitutes an opaque
# mock module/object for anything genuinely unresolvable, so the reference
# module can still execute. This is a best-effort approximation: it's exactly
# right when the focal function doesn't actually touch the missing dependency
# at runtime (e.g. it was only imported for a type annotation), and a real
# (flagged, not hidden) limitation if the focal function's logic genuinely
# depends on the missing dependency's real behavior.
_MOCK_FALLBACK_BOOTSTRAP = '''
import sys as _sandbox_sys
import types as _sandbox_types
import importlib.abc as _sandbox_importlib_abc
import importlib.machinery as _sandbox_importlib_machinery
from unittest.mock import MagicMock as _SandboxMagicMock


class _SandboxMockModule(_sandbox_types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        return _SandboxMagicMock()


class _SandboxMockLoader(_sandbox_importlib_abc.Loader):
    def create_module(self, spec):
        return _SandboxMockModule(spec.name)

    def exec_module(self, module):
        pass


def _sandbox_import_requested_by_reference():
    # Mock only imports that `_reference` (the dataset's code) triggers, directly
    # or transitively (e.g. numpy's mypy plugin pulling in an absent `mypy`), at
    # import time or lazily inside the focal function. An import the generated
    # test itself makes gets a real ImportError instead of a silent MagicMock.
    frame = _sandbox_sys._getframe(2)
    while frame is not None:
        if frame.f_globals.get("__name__") == "_reference":
            return True
        frame = frame.f_back
    return False


class _SandboxFallbackFinder(_sandbox_importlib_abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        top = fullname.partition(".")[0]
        if not (isinstance(_sandbox_sys.modules.get(top), _SandboxMockModule)
                or _sandbox_import_requested_by_reference()):
            return None
        spec = _sandbox_importlib_machinery.ModuleSpec(fullname, _SandboxMockLoader())
        # Mark as a package (even though there's nothing real at this path) so a
        # deeper submodule import (e.g. `redis.exceptions` after `redis` itself
        # got mocked) is treated as "look for this submodule" rather than an
        # immediate "parent is not a package" error that never reaches a finder.
        spec.submodule_search_locations = []
        return spec


_sandbox_sys.meta_path.append(_SandboxFallbackFinder())
'''

# Relative imports (`from .sibling import X`) fail at a syntactic level
# (unknown parent package) before any finder -- including our fallback one --
# is even consulted. Flattening to an absolute dotted name first lets the
# fallback finder catch it like any other unresolvable module.
_RELATIVE_IMPORT_RE = re.compile(r"^(\s*from\s+)\.+(\S*)(\s+import\s+.+)$", re.MULTILINE)


def _flatten_relative_imports(source: str) -> str:
    def _replace(match: re.Match) -> str:
        prefix, remainder, suffix = match.groups()
        module_name = remainder or "_apl_relative_stub"
        # `from .types import X` must not become the stdlib `types` (or any
        # other stdlib / installed top-level name): prefix the sibling module so
        # it is unresolvable and the reference-scoped mock finder catches it.
        top = module_name.partition(".")[0]
        if top in sys.stdlib_module_names or importlib.util.find_spec(top) is not None:
            module_name = "_apl_rel_" + module_name
        return f"{prefix}{module_name}{suffix}"

    return _RELATIVE_IMPORT_RE.sub(_replace, source)

_CODE_FENCE_RE = re.compile(r"```(?:python)?\s*\n(.*?)```", re.DOTALL)


@dataclass
class SandboxResult:
    passed: bool
    reason: str  # "pass" | "no_code_block" | "import_error" | "test_failed" | "timeout" | "crash" | "focal_not_executed" | "no_real_pass"
    returncode: int | None
    stdout_tail: str
    # Line coverage of the focal function specifically (not the whole
    # reference file, which includes injected bootstrap/resolver code) --
    # None when coverage couldn't be measured (no code block, timeout, focal
    # function not statically locatable). Captured even when the test fails,
    # since the lines before a failing assert still ran.
    focal_lines_covered: int | None = None
    focal_lines_total: int | None = None
    # Per-test counts from pytest's summary line (None when no summary line,
    # e.g. collection crash or timeout). Secondary metric only: the headline
    # is module-level Pass@1, since developers expect a whole suite to pass.
    tests_passed: int | None = None
    tests_total: int | None = None
    # Only with per_test=True: one (test name, outcome) per collected test, outcome
    # "pass" | "oracle" | "setup" (see classify_test_outcome). A module that fails to
    # collect gives [("<collection>", "setup")].
    test_outcomes: list[tuple[str, str]] | None = None


# How a failing test failed, to split test correctness in two (user, 2026-12-28):
# "oracle" = the test reached its check and the expected value was wrong (an assert,
# pytest.raises that saw no exception or a different message); "setup" = it crashed
# before or around the call (wrong construction, patch target, mock, import, syntax).
# A test that expects exception X while the code raises Y counts as setup: Y is far
# more often a broken double than a wrong oracle in these runs.
_ORACLE_MARKERS = ("AssertionError", "assert ", "Failed: DID NOT RAISE", "Regex pattern did not match")


def classify_test_outcome(message: str) -> str:
    return "oracle" if message.lstrip().startswith(_ORACLE_MARKERS) else "setup"


def _junit_outcomes(path: Path) -> list[tuple[str, str]] | None:
    import xml.etree.ElementTree as ET  # noqa: N817

    if not path.exists():
        return None
    try:
        root = ET.parse(path).getroot()  # noqa: S314  # our own pytest's report
    except ET.ParseError:
        return None
    out: list[tuple[str, str]] = []
    for case in root.iter("testcase"):
        name = case.get("name", "?")
        bad = case.find("failure")
        err = case.find("error")
        if case.find("skipped") is not None:
            continue
        if err is not None:
            out.append((name, "setup"))
        elif bad is not None:
            out.append((name, classify_test_outcome(bad.get("message", ""))))
        else:
            out.append((name, "pass"))
    return out


def extract_code_block(raw_text: str) -> str | None:
    """Extract the first fenced python code block. Returns None if absent --
    a real, trackable outcome (model never emitted a finished code block),
    not something to paper over by falling back to the raw text.
    """
    match = _CODE_FENCE_RE.search(raw_text)
    if match is None:
        return None
    return match.group(1)


def _neutralize_reference_imports(test_source: str, func_name: str) -> str:
    """Comment out any import line referring to the focal function or to the
    dataset's internal `Solution` wrapper class -- whatever fake module name
    the model guessed, it can't resolve, so these would crash collection
    before any test runs. The real binding is injected separately.
    """
    out_lines = []
    for line in test_source.splitlines():
        stripped = line.strip()
        is_import = stripped.startswith("import ") or stripped.startswith("from ")
        if is_import and (func_name in line or "Solution" in line):
            out_lines.append(f"# [sandbox-neutralized] {line}")
        else:
            out_lines.append(line)
    return "\n".join(out_lines)


def _neutralize_focal_redefinitions(test_source: str, func_name: str) -> str:
    """A generated test module very often also writes its own reimplementation
    of the focal function (commented "assume this is imported" or "mock
    implementation for testing"), rather than relying on an import. As a
    later top-level binding in the same module namespace, that local def
    silently shadows the sandbox-injected `from _reference import
    {func_name}` line above it -- so the test ends up grading the model's own
    guessed implementation against itself, not the real reference code.
    Rename any top-level def with that name so the injected import always
    wins. Methods of that name nested in a class are left alone -- they don't
    shadow the bare global name.
    """
    try:
        tree = ast.parse(test_source)
    except SyntaxError:
        return test_source  # let pytest's own collection report the real syntax error

    lines = test_source.splitlines(keepends=True)
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            keyword = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
            line = lines[node.lineno - 1]
            idx = line.find(keyword + func_name)
            if idx != -1:
                prefix_end = idx + len(keyword)
                lines[node.lineno - 1] = (
                    line[:prefix_end] + f"_apl_shadowed_{func_name}" + line[prefix_end + len(func_name):]
                )
    return "".join(lines)


_FUTURE_IMPORT_RE = re.compile(r"^from __future__ import .+$", re.MULTILINE)

_FOCAL_START_MARKER = "# [sandbox-coverage-focal-start]"
_FOCAL_END_MARKER = "# [sandbox-coverage-focal-end]"


def _mark_focal_function(source: str, func_name: str) -> str:
    """Wrap the focal function's (or method's) body in marker comment lines
    so its exact line range in the *final* assembled `_reference.py` can be
    found by a plain string search, instead of recomputing line-number
    offsets through every later text transform (future-import extraction,
    relative-import flattening, bootstrap prepending). The markers are inert
    comments -- they don't change what executes, only what's locatable
    afterward for coverage measurement.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source  # coverage will simply be unavailable for this task

    target = None
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            target = node
            break
    if target is None:
        return source

    # If the focal function is the last thing in the file (common in this
    # dataset) and the source doesn't end with a newline, its last line has
    # no trailing "\n" -- the inserted end-marker would then land glued onto
    # that line's text instead of starting its own line.
    if not source.endswith("\n"):
        source += "\n"

    lines = source.splitlines(keepends=True)
    lines.insert(target.end_lineno, f"{_FOCAL_END_MARKER}\n")
    lines.insert(target.lineno - 1, f"{_FOCAL_START_MARKER}\n")
    return "".join(lines)


def _focal_line_range(reference_source: str) -> tuple[int, int] | None:
    """Locate the marker lines inserted by `_mark_focal_function` in the
    final assembled reference source and return the (1-indexed, inclusive)
    line range of the focal function's body between them. None if the
    markers aren't present (focal function couldn't be located statically).
    """
    lines = reference_source.splitlines()
    try:
        start_idx = lines.index(_FOCAL_START_MARKER)
        end_idx = lines.index(_FOCAL_END_MARKER)
    except ValueError:
        return None
    return start_idx + 2, end_idx  # 1-indexed: first body line, last body line


def build_reference_module(reference_module_source: str, func_name: str) -> str:
    marked_source = _mark_focal_function(reference_module_source, func_name)

    # `from __future__ import ...` must be the first statement in the file, so
    # it has to stay ahead of the bootstrap code rather than after it.
    future_imports = "\n".join(_FUTURE_IMPORT_RE.findall(marked_source))
    rest = _FUTURE_IMPORT_RE.sub("", marked_source)

    flattened = _flatten_relative_imports(rest)
    return (
        future_imports
        + "\n"
        + _MOCK_FALLBACK_BOOTSTRAP
        + flattened
        + _REFERENCE_RESOLVER_TEMPLATE.format(func_name=func_name)
    )


# The limits are applied by a tiny Python launcher that then exec()s pytest,
# instead of subprocess's preexec_fn (2026-12-25). preexec_fn runs Python code in
# the forked child before exec, which CPython documents as unsafe once the parent
# has threads (the child can deadlock on a lock some other thread held at fork
# time). Parallel runs (APL_WORKERS > 1) call the sandbox from several threads
# next to the batch-engine thread, and a deadlocked child would surface as a
# 120 s "timeout" verdict, i.e. a wrong test_failed-like row. rlimits survive
# exec, so the pytest process gets exactly the limits _limit_resources sets.
_SANDBOX_MEM_BYTES = 2 * 1024 * 1024 * 1024  # 2GB, best-effort (macOS ignores RLIMIT_AS)
_LIMITED_EXEC = (
    "import os, resource, sys\n"
    "cpu, mem = int(sys.argv[1]), int(sys.argv[2])\n"
    "resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))\n"
    "try:\n"
    "    resource.setrlimit(resource.RLIMIT_AS, (mem, mem))\n"
    "except (ValueError, resource.error):\n"
    "    pass\n"
    "os.execvp(sys.argv[3], sys.argv[3:])\n"
)


def _limit_resources() -> None:
    # Best-effort CPU/memory ceiling, on top of the subprocess wall-clock
    # timeout below -- defense in depth, not a substitute for the timeout.
    resource.setrlimit(resource.RLIMIT_CPU, (SANDBOX_TIMEOUT_SECONDS, SANDBOX_TIMEOUT_SECONDS))
    try:
        mem_bytes = _SANDBOX_MEM_BYTES
        resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))
    except (ValueError, resource.error):
        pass  # not enforced on some platforms (e.g. macOS ignores RLIMIT_AS) -- fine, best-effort


def _measure_focal_coverage(
    tmp_path: Path, reference_source: str
) -> tuple[int | None, int | None]:
    focal_range = _focal_line_range(reference_source)
    coverage_path = tmp_path / "coverage.json"
    if focal_range is None or not coverage_path.exists():
        return None, None

    try:
        data = json.loads(coverage_path.read_text())
        file_data = data["files"]["_reference.py"]
        executed = set(file_data["executed_lines"])
        missing = set(file_data["missing_lines"])
    except (json.JSONDecodeError, KeyError):
        return None, None

    start, end = focal_range
    statements_in_range = {ln for ln in executed | missing if start <= ln <= end}
    covered_in_range = {ln for ln in executed if start <= ln <= end}
    return len(covered_in_range), len(statements_in_range)


_SUMMARY_RE = re.compile(r"(\d+) (passed|failed|skipped|xfailed|xpassed|errors?|deselected)")


def _test_counts(stdout: str) -> tuple[int | None, int | None]:
    counts: dict[str, int] = {}
    for n, kind in _SUMMARY_RE.findall(stdout):
        kind = "errors" if kind == "error" else kind
        counts[kind] = counts.get(kind, 0) + int(n)
    if not counts:
        return None, None
    passed = counts.get("passed", 0)
    return passed, passed + counts.get("failed", 0) + counts.get("errors", 0)


def _no_real_pass(stdout: str) -> bool:
    """True when pytest exited 0 but no test genuinely passed.

    pytest exits 0 for runs made only of skipped / xfailed / xpassed tests, so
    a module whose every test is `@pytest.mark.xfail` or `pytest.skip(...)`
    "passes" without asserting anything that holds. Mutation-testing tools are
    known to see these; LLM-written tests rarely contain them (0 markers in the
    110 strict passes at 2026-12-20), so this is a cheap guard, not a fix for an
    observed failure. Partial use (some real passes + some xfail) is allowed.
    """
    counts: dict[str, int] = {}
    for n, kind in _SUMMARY_RE.findall(stdout):
        counts[kind] = counts.get(kind, 0) + int(n)
    if not counts:  # no summary line found: do not guess, leave verdict alone
        return False
    return counts.get("passed", 0) == 0


def run_generated_test(
    raw_generation_text: str, reference_module_source: str, func_name: str,
    require_focal_execution: bool = False, per_test: bool = False,
) -> SandboxResult:
    """Run a generated test module against the real reference code.

    `require_focal_execution=True` (used by final scoring, NOT by in-loop pattern
    feedback, to keep pattern behavior comparable across runs) additionally
    fails a passing test whose run never executed the real focal function's
    body -- reason "focal_not_executed". Found 2026-12-20: most "passes" invent
    their own wrapper class holding a copy of the focal method and test that
    copy, which `_neutralize_focal_redefinitions` (top-level defs only) misses.
    The def line itself runs at import, so covered <= 1 means the body never
    ran. Validated by a sabotage test (real body replaced by `raise`): every
    covered<=1 pass still passed, every covered>1 pass failed (79/79 agree).
    """
    code_block = extract_code_block(raw_generation_text)
    if code_block is None:
        return SandboxResult(passed=False, reason="no_code_block", returncode=None, stdout_tail="")

    sanitized_test = _neutralize_reference_imports(code_block, func_name)
    sanitized_test = _neutralize_focal_redefinitions(sanitized_test, func_name)
    test_source = f"from _reference import {func_name}\n" + sanitized_test
    reference_source = build_reference_module(reference_module_source, func_name)

    with tempfile.TemporaryDirectory(prefix="apl_sandbox_") as tmpdir:
        tmp_path = Path(tmpdir)
        (tmp_path / "_reference.py").write_text(reference_source)
        (tmp_path / "test_generated.py").write_text(test_source)

        try:
            proc = subprocess.run(
                [
                    sys.executable, "-I", "-c", _LIMITED_EXEC,
                    str(SANDBOX_TIMEOUT_SECONDS), str(_SANDBOX_MEM_BYTES),
                    # this interpreter's pytest, not whatever `pytest` is first on PATH: on Vast
                    # (2026-12-28) PATH had a system pytest without pytest-cov, so every in-loop
                    # run failed with empty stdout and the C1/C3/C3k fix loops never saw a pass
                    sys.executable, "-m", "pytest", "test_generated.py", "-q", "--no-header", "-p", "no:cacheprovider",
                    "--cov=_reference", "--cov-report=json:coverage.json",
                    *(["--junitxml=report.xml"] if per_test else []),
                ],
                cwd=tmp_path,
                capture_output=True,
                text=True,
                timeout=SANDBOX_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired as exc:
            tail = (exc.stdout or "")[-2000:] if exc.stdout else ""
            return SandboxResult(passed=False, reason="timeout", returncode=None, stdout_tail=tail)

        stdout_tail = proc.stdout[-2000:] if proc.stdout else ""
        covered, total = _measure_focal_coverage(tmp_path, reference_source)
        tests_passed, tests_total = _test_counts(proc.stdout or "")
        outcomes = None
        if per_test:
            outcomes = _junit_outcomes(tmp_path / "report.xml") or [("<collection>", "setup")]
        counts = {"tests_passed": tests_passed, "tests_total": tests_total}

        if proc.returncode == 0:
            if require_focal_execution and _no_real_pass(proc.stdout or ""):
                return SandboxResult(
                    passed=False, reason="no_real_pass", returncode=0,
                    stdout_tail=stdout_tail, focal_lines_covered=covered, focal_lines_total=total, test_outcomes=outcomes, **counts,
                )
            if require_focal_execution and covered is not None and covered <= 1:
                return SandboxResult(
                    passed=False, reason="focal_not_executed", returncode=0,
                    stdout_tail=stdout_tail, focal_lines_covered=covered, focal_lines_total=total, test_outcomes=outcomes, **counts,
                )
            return SandboxResult(
                passed=True, reason="pass", returncode=0, stdout_tail=stdout_tail,
                focal_lines_covered=covered, focal_lines_total=total, test_outcomes=outcomes, **counts,
            )

        combined = (proc.stdout or "") + (proc.stderr or "")
        if "ModuleNotFoundError" in combined or "ImportError" in combined:
            reason = "import_error"
        elif proc.returncode == 5:
            reason = "no_tests_collected"
        else:
            reason = "test_failed"
        return SandboxResult(
            passed=False, reason=reason, returncode=proc.returncode, stdout_tail=stdout_tail,
            focal_lines_covered=covered, focal_lines_total=total, test_outcomes=outcomes, **counts,
        )
