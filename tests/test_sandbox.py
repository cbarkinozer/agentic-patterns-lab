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
