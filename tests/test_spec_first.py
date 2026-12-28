"""Spec-first arms: prompts, IL extraction/repair, and the harness facts S1 is told."""

from pathlib import Path

from agentic_patterns_lab.core.schemas import ModelConfig
from agentic_patterns_lab.evaluation.sandbox import run_generated_test
from agentic_patterns_lab.patterns.single_shot.run import PROMPT_PREFIX
from agentic_patterns_lab.patterns.spec_first.arms import (    extract_yaml,
    load_spec_text,
    run_il_arm,
    run_test_arm,
)
from agentic_patterns_lab.patterns.spec_first.prompts import (    HARNESS_LINE,
    IL_EXAMPLE_IL,
    il_prompt,
    write_tests_prompt,
)
from agentic_patterns_lab.providers.mock import MockProvider
from agentic_patterns_lab.spec_il import as_generation_text, compile_pytest, parse_spec

CFG = ModelConfig(checkpoint="mock-model", backend="mock", precision="n/a")

CART = """
from enum import Enum

class Status(Enum):
    OPEN = "open"
    PAID = "paid"

def audit_log(sku, qty):
    raise RuntimeError("real audit log must not run in tests")

class Cart:
    def add_item(self, sku, qty=1):
        if self.status is not Status.OPEN:
            raise RuntimeError("cart closed")
        self.items.append((sku, qty))
        audit_log(sku, qty)
        return len(self.items)
"""


def test_prompt_is_p00_plus_harness_line_only():
    p = write_tests_prompt("CONTEXT")
    assert p.replace(HARNESS_LINE, "") == PROMPT_PREFIX + "CONTEXT"


def test_the_il_example_taught_in_the_prompt_is_valid_and_passes():
    module = compile_pytest(parse_spec(IL_EXAMPLE_IL))
    r = run_generated_test(as_generation_text(module), CART, "add_item",
                           require_focal_execution=True)
    assert r.passed, r.stdout_tail


def test_harness_line_facts_hold_in_the_sandbox():
    # What S1 is told: patch via `_reference.<name>`, set state on `<name>.__self__`.
    test = """```python
from unittest import mock
import _reference

def test_add():
    obj = add_item.__self__
    obj.items, obj.status = [], _reference.Status.OPEN
    with mock.patch('_reference.audit_log') as log:
        assert add_item(sku='A', qty=2) == 1
    log.assert_called_once_with('A', 2)
```"""
    ref = CART.replace("class Cart:", "class Cart:\n    def __init__(self):\n        self.items = []")
    r = run_generated_test(test, ref, "add_item", require_focal_execution=True)
    assert r.passed, r.stdout_tail


def test_il_arm_valid_answer_is_compiled():
    answer = f"Here it is:\n```yaml\n{IL_EXAMPLE_IL}```\n"
    out = run_il_arm(MockProvider(responses=[answer]), CFG, "SPEC")
    assert out.il_valid and out.il_rounds == 1
    assert out.text.startswith("```python") and "def test_c0_first_line_added" in out.text


def test_il_arm_invalid_answer_without_repair_yields_no_code():
    out = run_il_arm(MockProvider(responses=["```yaml\nunit: {name: f}\n```"]), CFG, "SPEC")
    assert out.il_valid is False and out.text == "" and "at least one case" in out.il_problems[0]


def test_il_arm_repair_feeds_validator_problems_back():
    bad = "```yaml\nunit: {name: f}\n```"
    good = f"```yaml\n{IL_EXAMPLE_IL}```"
    provider = MockProvider(responses=[bad, good])
    out = run_il_arm(provider, CFG, "SPEC", max_repairs=1)
    assert out.il_valid and out.il_rounds == 2
    assert "validator rejected" in provider.calls[1][0] and "at least one case" in provider.calls[1][0]


def test_extract_yaml_takes_the_last_block():
    assert extract_yaml("```yaml\na: 1\n```\nfixed:\n```yaml\na: 2\n```") == "a: 2\n"
    assert extract_yaml("no block") is None


def test_load_spec_text_strips_a_fence(tmp_path: Path):
    (tmp_path / "t1.md").write_text("```text\nUnit: f() -> int\n```\n")
    assert load_spec_text("t1", tmp_path) == "Unit: f() -> int"
    assert load_spec_text("missing", tmp_path) is None


def test_test_arm_and_il_prompt_contain_the_spec():
    provider = MockProvider(responses=["```python\ndef test_x():\n    assert True\n```"])
    run_test_arm(provider, CFG, "MY SPEC")
    assert provider.calls[0][0].endswith("MY SPEC")
    assert "Specification to translate:\n```text\nMY SPEC\n```" in il_prompt("MY SPEC")
