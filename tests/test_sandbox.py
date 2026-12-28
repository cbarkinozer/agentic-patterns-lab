from agentic_patterns_lab.evaluation.sandbox import run_generated_test

BARE_FUNCTION_SOURCE = """
def add(a, b):
    return a + b
"""

SOLUTION_WRAPPED_SOURCE = """
class Solution:
    def add(self, a, b):
        return a + b
"""

RELATIVE_IMPORT_SOURCE = """
from .sibling import helper

class Solution:
    def add(self, a, b):
        return a + b
"""

NESTED_UNRESOLVABLE_IMPORT_SOURCE = """
from unresolvable_pkg.submodule import Thing

class Solution:
    def add(self, a, b):
        return a + b
"""

PASSING_TEST = """```python
def test_add():
    assert add(2, 3) == 5
```"""

FAILING_TEST = """```python
def test_add():
    assert add(2, 3) == 999
```"""


def test_passes_against_bare_function():
    result = run_generated_test(PASSING_TEST, BARE_FUNCTION_SOURCE, "add")
    assert result.passed, result.stdout_tail


def test_passes_against_solution_wrapped_method():
    result = run_generated_test(PASSING_TEST, SOLUTION_WRAPPED_SOURCE, "add")
    assert result.passed, result.stdout_tail


def test_fails_cleanly_on_wrong_assertion():
    result = run_generated_test(FAILING_TEST, SOLUTION_WRAPPED_SOURCE, "add")
    assert not result.passed
    assert result.reason == "test_failed"


def test_no_code_block_is_reported_not_crashed():
    result = run_generated_test("no fenced code here", SOLUTION_WRAPPED_SOURCE, "add")
    assert not result.passed
    assert result.reason == "no_code_block"


def test_relative_import_is_mocked_not_fatal():
    result = run_generated_test(PASSING_TEST, RELATIVE_IMPORT_SOURCE, "add")
    assert result.passed, result.stdout_tail


def test_nested_submodule_import_is_mocked_not_fatal():
    # Regression test: a mocked top-level module must still behave like a
    # package so a deeper submodule import (`unresolvable_pkg.submodule`)
    # doesn't crash with "not a package" before reaching the fallback finder.
    result = run_generated_test(PASSING_TEST, NESTED_UNRESOLVABLE_IMPORT_SOURCE, "add")
    assert result.passed, result.stdout_tail


def test_wrong_guessed_import_name_is_neutralized():
    test_with_bad_import = """```python
from totally_made_up_module import add

def test_add():
    assert add(2, 3) == 5
```"""
    result = run_generated_test(test_with_bad_import, BARE_FUNCTION_SOURCE, "add")
    assert result.passed, result.stdout_tail


def test_self_authored_redefinition_does_not_shadow_the_real_reference():
    # Regression test: a model-authored local reimplementation of the focal
    # function (very common -- "assume this is imported") must not silently
    # shadow the sandbox-injected real import. Here the local redef is
    # wrong (subtraction instead of addition) and the test asserts against
    # that wrong local def -- this must fail against the real reference,
    # not tautologically pass against the model's own fake.
    self_mocking_wrong_test = """```python
def add(a, b):
    return a - b

def test_add():
    assert add(2, 3) == -1
```"""
    result = run_generated_test(self_mocking_wrong_test, BARE_FUNCTION_SOURCE, "add")
    assert not result.passed
    assert result.reason == "test_failed"


BRANCHING_SOURCE = """
def classify(x):
    if x > 0:
        return "positive"
    else:
        return "non-positive"
"""

ONE_BRANCH_TEST = """```python
def test_classify():
    assert classify(5) == "positive"
```"""

BOTH_BRANCHES_TEST = """```python
def test_classify_positive():
    assert classify(5) == "positive"

def test_classify_non_positive():
    assert classify(-5) == "non-positive"
```"""


def test_coverage_reports_partial_for_single_branch_exercised():
    result = run_generated_test(ONE_BRANCH_TEST, BRANCHING_SOURCE, "classify")
    assert result.passed
    assert result.focal_lines_total is not None
    assert result.focal_lines_covered < result.focal_lines_total


def test_coverage_reports_full_when_both_branches_exercised():
    result = run_generated_test(BOTH_BRANCHES_TEST, BRANCHING_SOURCE, "classify")
    assert result.passed
    assert result.focal_lines_covered == result.focal_lines_total


def test_coverage_is_none_when_no_code_block():
    result = run_generated_test("no fenced code here", BRANCHING_SOURCE, "classify")
    assert result.focal_lines_total is None
    assert result.focal_lines_covered is None


def test_self_authored_redefinition_that_matches_real_behavior_still_passes():
    # The flip side: if the model's local redef happens to be correct, the
    # real reference is still what's exercised (not the local def), and the
    # test should pass.
    self_mocking_correct_test = """```python
def add(a, b):
    return a + b

def test_add():
    assert add(2, 3) == 5
```"""
    result = run_generated_test(self_mocking_correct_test, BARE_FUNCTION_SOURCE, "add")
    assert result.passed, result.stdout_tail


SELF_MADE_CLASS_COPY_TEST = """```python
class Calculator:
    def add(self, a, b):
        return a + b

def test_add():
    assert Calculator().add(2, 3) == 5
```"""


def test_self_made_class_copy_passes_leniently_but_fails_strict_scoring():
    # The test never touches the real `add` -- it tests its own copy inside a
    # made-up class. In-loop (lenient) mode keeps legacy behavior; strict
    # scoring must reject it because the real focal body never executed.
    lenient = run_generated_test(SELF_MADE_CLASS_COPY_TEST, SOLUTION_WRAPPED_SOURCE, "add")
    assert lenient.passed
    strict = run_generated_test(
        SELF_MADE_CLASS_COPY_TEST, SOLUTION_WRAPPED_SOURCE, "add", require_focal_execution=True
    )
    assert not strict.passed
    assert strict.reason == "focal_not_executed"


def test_strict_scoring_keeps_tests_that_execute_the_real_function():
    for source in (BARE_FUNCTION_SOURCE, SOLUTION_WRAPPED_SOURCE):
        result = run_generated_test(PASSING_TEST, source, "add", require_focal_execution=True)
        assert result.passed, source


ALL_XFAIL_TEST = '''```python
import pytest

@pytest.mark.xfail
def test_add():
    assert add(1, 2) == 999
```'''

MIXED_XFAIL_TEST = '''```python
import pytest

def test_add():
    assert add(1, 2) == 3

@pytest.mark.xfail
def test_add_wrong():
    assert add(1, 2) == 999
```'''


def test_all_xfail_module_fails_strict_scoring_as_no_real_pass():
    # pytest exits 0 for an all-xfail module even though the focal body ran.
    assert run_generated_test(ALL_XFAIL_TEST, BARE_FUNCTION_SOURCE, "add").passed
    strict = run_generated_test(ALL_XFAIL_TEST, BARE_FUNCTION_SOURCE, "add", require_focal_execution=True)
    assert not strict.passed
    assert strict.reason == "no_real_pass"


def test_partial_xfail_still_passes_strict_scoring():
    strict = run_generated_test(MIXED_XFAIL_TEST, BARE_FUNCTION_SOURCE, "add", require_focal_execution=True)
    assert strict.passed


# --- harness fixes 2026-12-21 ------------------------------------------------

TEST_IMPORTS_MISSING_MODULE = """```python
import nonexistent_helper_pkg

def test_add():
    assert nonexistent_helper_pkg.add(2, 3) == 5
```"""


def test_test_side_missing_import_is_a_real_import_error_not_a_mock():
    # Before: the fallback finder mocked ANY missing module, so the test got a
    # MagicMock and failed later on a confusing assertion (or, worse, rebound
    # the focal name). Now only `_reference` imports are mocked.
    result = run_generated_test(TEST_IMPORTS_MISSING_MODULE, SOLUTION_WRAPPED_SOURCE, "add")
    assert result.passed is False
    assert result.reason == "import_error"


LAZY_REFERENCE_IMPORT_SOURCE = """
class Solution:
    def add(self, a, b):
        import some_absent_optional_dep  # reference-side lazy import: still mocked
        return a + b
"""


def test_reference_side_lazy_import_is_still_mocked():
    result = run_generated_test(PASSING_TEST, LAZY_REFERENCE_IMPORT_SOURCE, "add")
    assert result.passed is True


OTHER_CLASS_FIRST_SOURCE = """
class Base:
    def close(self):
        return "wrong"

class Solution(Base):
    def close(self):
        return "right"
"""

CLOSE_TEST = """```python
def test_close():
    assert close() == "right"
```"""


def test_resolver_prefers_solution_over_other_classes():
    result = run_generated_test(CLOSE_TEST, OTHER_CLASS_FIRST_SOURCE, "close")
    assert result.passed is True


MANGLED_SOURCE = """
class Solution:
    def __coerce(self, x):
        return int(x)
"""

MANGLED_TEST = """```python
def test_coerce():
    assert __coerce("7") == 7
```"""


def test_resolver_binds_name_mangled_private_method():
    result = run_generated_test(MANGLED_TEST, MANGLED_SOURCE, "__coerce")
    assert result.passed is True


STDLIB_SHADOW_SOURCE = """
from .types import Command

class Solution:
    def add(self, a, b):
        return a + b
"""


def test_relative_import_named_like_stdlib_does_not_hit_stdlib():
    result = run_generated_test(PASSING_TEST, STDLIB_SHADOW_SOURCE, "add")
    assert result.passed is True


def test_per_test_counts_are_reported():
    mixed = """```python
def test_ok():
    assert add(2, 3) == 5

def test_bad():
    assert add(2, 3) == 6
```"""
    result = run_generated_test(mixed, SOLUTION_WRAPPED_SOURCE, "add")
    assert result.passed is False
    assert (result.tests_passed, result.tests_total) == (1, 2)


def test_uses_this_interpreters_pytest_not_the_one_on_path(monkeypatch) -> None:
    # Vast 2026-12-28: an unactivated venv left a system pytest (no pytest-cov) first on
    # PATH, so every sandbox run failed with empty output. PATH must not matter.
    monkeypatch.setenv("PATH", "/nonexistent")
    result = run_generated_test(PASSING_TEST, BARE_FUNCTION_SOURCE, "add")
    assert result.passed, result.stdout_tail


IMPORTED_CLASS_WITH_SAME_METHOD = """
from io import BytesIO

class Handles:
    def close(self):
        return "mine"
"""


def test_a_class_defined_in_the_module_wins_over_an_imported_one() -> None:
    # Without the Solution wrapper the unit's class has its real name; an imported class
    # with the same method (BytesIO.close) must not be picked instead.
    test = '```python\ndef test_close():\n    assert close() == "mine"\n```'
    result = run_generated_test(test, IMPORTED_CLASS_WITH_SAME_METHOD, "close")
    assert result.passed, result.stdout_tail


def test_per_test_outcomes_split_setup_errors_from_oracle_errors() -> None:
    test = """```python
def test_right():
    assert add(2, 3) == 5

def test_wrong_oracle():
    assert add(2, 3) == 6

def test_broken_setup():
    obj = Missing()
    assert add(obj, 1) == 2
```"""
    result = run_generated_test(test, BARE_FUNCTION_SOURCE, "add", per_test=True)
    assert dict(result.test_outcomes or []) == {
        "test_right": "pass", "test_wrong_oracle": "oracle", "test_broken_setup": "setup"}


def test_a_module_that_does_not_collect_is_one_setup_failure() -> None:
    result = run_generated_test("```python\ndef test_x(:\n    pass\n```", BARE_FUNCTION_SOURCE, "add",
                                per_test=True)
    outcomes = result.test_outcomes or []
    assert len(outcomes) == 1 and outcomes[0][1] == "setup"
