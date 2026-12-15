from agentic_patterns_lab.evaluation.mutation import generate_mutants, run_mutation_analysis
from agentic_patterns_lab.evaluation.sandbox import run_generated_test

ADD_SOURCE = """
def add(a, b):
    return a + b
"""

IDENTITY_SOURCE = """
def identity(x):
    return x
"""

WEAK_TEST = """```python
def test_add():
    assert add(0, 0) == 0
```"""

STRONG_TEST = """```python
def test_add():
    assert add(2, 3) == 5
```"""

FAILING_TEST = """```python
def test_add():
    assert add(2, 3) == 999
```"""


def test_generate_mutants_produces_one_mutant_per_operator_site():
    mutants = generate_mutants(ADD_SOURCE, "add")
    assert len(mutants) == 1  # exactly one BinOp (the `+`) in this function
    assert "a - b" in mutants[0] or "a-b" in mutants[0]


def test_generate_mutants_returns_empty_for_function_with_no_mutable_sites():
    assert generate_mutants(IDENTITY_SOURCE, "identity") == []


def test_weak_test_survives_the_mutant_low_mutation_score():
    baseline = run_generated_test(WEAK_TEST, ADD_SOURCE, "add")
    assert baseline.passed  # add(0,0) == 0 holds for the real implementation

    result = run_mutation_analysis(baseline, WEAK_TEST, ADD_SOURCE, "add")
    assert result.mutants_total == 1
    assert result.mutants_killed == 0  # 0-0 == 0 too, so the mutant survives
    assert result.mutation_score == 0.0


def test_strong_test_kills_the_mutant_full_mutation_score():
    baseline = run_generated_test(STRONG_TEST, ADD_SOURCE, "add")
    assert baseline.passed

    result = run_mutation_analysis(baseline, STRONG_TEST, ADD_SOURCE, "add")
    assert result.mutants_total == 1
    assert result.mutants_killed == 1  # 2-3=-1 != 5, so the mutant is caught
    assert result.mutation_score == 1.0


def test_mutation_analysis_skipped_when_baseline_already_fails():
    baseline = run_generated_test(FAILING_TEST, ADD_SOURCE, "add")
    assert not baseline.passed

    result = run_mutation_analysis(baseline, FAILING_TEST, ADD_SOURCE, "add")
    assert result.mutants_total == 0
    assert result.skipped_reason == "baseline_failed"


def test_mutation_analysis_skipped_when_no_mutable_sites():
    identity_test = """```python
def test_identity():
    assert identity(5) == 5
```"""
    baseline = run_generated_test(identity_test, IDENTITY_SOURCE, "identity")
    assert baseline.passed

    result = run_mutation_analysis(baseline, identity_test, IDENTITY_SOURCE, "identity")
    assert result.mutants_total == 0
    assert result.skipped_reason == "no_mutable_sites"
