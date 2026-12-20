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
