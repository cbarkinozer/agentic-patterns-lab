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


def test_generate_mutants_produces_a_mutant_per_operator_alternative():
    # `+` now maps to multiple alternatives (Sub, Mult), each a distinct mutant.
    mutants = generate_mutants(ADD_SOURCE, "add")
    assert len(mutants) == 2
    joined = " ".join(mutants).replace(" ", "")
    assert "a-b" in joined  # Sub alternative
    assert "a*b" in joined  # Mult alternative
    # still exactly one mutation each -- never both operators changed at once
    for m in mutants:
        assert ("a - b" in m) != ("a * b" in m)


def test_each_generated_mutant_is_valid_python():
    import ast as _ast
    for m in generate_mutants(ADD_SOURCE, "add"):
        _ast.parse(m)  # raises SyntaxError if a mutant is malformed


def test_comparison_and_boolean_and_not_operators_are_all_mutable():
    source = """
def classify(x, y):
    if x > 0 and not y:
        return "a"
    return "b"
"""
    mutants = generate_mutants(source, "classify", max_mutants=50)
    joined = "\n---\n".join(mutants)
    # comparison > mutated (to <= and/or >=), boolean and->or, and `not y` removed
    assert "x <= 0" in joined or "x >= 0" in joined
    assert " or " in joined
    assert any("and y" in m and "not y" not in m for m in mutants)


def test_break_is_mutable_to_continue():
    source = """
def scan(items):
    for it in items:
        if it:
            break
    return 1
"""
    mutants = generate_mutants(source, "scan", max_mutants=50)
    joined = "\n---\n".join(mutants)
    assert "continue" in joined          # break -> continue


def test_generate_mutants_returns_empty_for_function_with_no_mutable_sites():
    assert generate_mutants(IDENTITY_SOURCE, "identity") == []


def test_weak_test_survives_the_mutant_low_mutation_score():
    baseline = run_generated_test(WEAK_TEST, ADD_SOURCE, "add")
    assert baseline.passed  # add(0,0) == 0 holds for the real implementation

    result = run_mutation_analysis(baseline, WEAK_TEST, ADD_SOURCE, "add")
    assert result.mutants_total == 2  # + -> {-, *}
    # 0-0 == 0 and 0*0 == 0, so BOTH mutants survive this weak oracle
    assert result.mutants_killed == 0
    assert result.mutation_score == 0.0


def test_strong_test_kills_the_mutant_full_mutation_score():
    baseline = run_generated_test(STRONG_TEST, ADD_SOURCE, "add")
    assert baseline.passed

    result = run_mutation_analysis(baseline, STRONG_TEST, ADD_SOURCE, "add")
    assert result.mutants_total == 2
    # 2-3=-1 and 2*3=6, both != 5, so both mutants are caught
    assert result.mutants_killed == 2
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
