"""Code-generation arms: splicing, skeleton, the fix loop, and the HTTP provider payload."""

from agentic_patterns_lab.core.schemas import ModelConfig
from agentic_patterns_lab.evaluation.sandbox import run_generated_test
from agentic_patterns_lab.patterns.spec_first.codegen import (
    code_prompt,
    owner_of,
    run_code_arm,
    skeleton,
    splice,
    visible_tests,
)
from agentic_patterns_lab.providers.mock import MockProvider
from agentic_patterns_lab.providers.openai_compat_provider import OpenAICompatProvider, split_thinking
from agentic_patterns_lab.spec_il import as_generation_text, compile_pytest, parse_spec

CFG = ModelConfig(checkpoint="mock-model", backend="mock", precision="n/a")

MODULE = '''import math


class Solution:
    def other(self):
        return 1

    @staticmethod
    def clamp(x, lo=0, hi=10):
        """Clamp x into [lo, hi]."""
        return max(lo, min(hi, x))

    def tail(self):
        return 2
'''

GOOD = "```python\n@staticmethod\ndef clamp(x, lo=0, hi=10):\n    \"\"\"Clamp.\"\"\"\n    return max(lo, min(hi, x))\n```"
BAD = "```python\n@staticmethod\ndef clamp(x, lo=0, hi=10):\n    return x\n```"

IL = """
unit: {name: clamp, kind: method, owner: Solution}
cases:
  - {name: inside, call: {x: 5}, expect: {returns: 5}}
  - {name: above, call: {x: 50}, expect: {returns: 10}}
  - {name: below, call: {x: -3}, expect: {returns: 0}}
"""
HIDDEN = as_generation_text(compile_pytest(parse_spec(IL.replace("50", "11").replace("-3", "-1"))))


def test_skeleton_hides_only_the_body():
    sk = skeleton(MODULE, "Solution", "clamp")
    assert '"""Clamp x into [lo, hi]."""' in sk and "return max(lo" not in sk
    assert "        ..." in sk and "def tail(self):" in sk and "return 1" in sk


def test_splice_method_class_wrapped_and_helpers():
    for answer in (
        GOOD,
        "```python\nclass Solution:\n    @staticmethod\n    def clamp(x, lo=0, hi=10):\n"
        "        return _lim(x, lo, hi)\n\n    def extra(self):\n        return 3\n```",
    ):
        spliced = splice(MODULE, "Solution", "clamp", answer.replace("_lim(x, lo, hi)", "max(lo, min(hi, x))"))
        assert spliced is not None
        r = run_generated_test(HIDDEN, spliced, "clamp", require_focal_execution=True)
        assert r.passed, r.stdout_tail
    helper = "```python\nimport functools\n\ndef _lim(x, lo, hi):\n    return max(lo, min(hi, x))\n\n" \
             "@staticmethod\ndef clamp(x, lo=0, hi=10):\n    return _lim(x, lo, hi)\n```"
    spliced = splice(MODULE, "Solution", "clamp", helper)
    assert spliced is not None and spliced.index("def _lim") < spliced.index("class Solution")
    assert run_generated_test(HIDDEN, spliced, "clamp", require_focal_execution=True).passed
    assert splice(MODULE, "Solution", "clamp", "```python\ndef nope():\n    pass\n```") is None
    assert splice(MODULE, "Solution", "clamp", "no code at all") is None


def test_wrong_code_fails_hidden_tests():
    spliced = splice(MODULE, "Solution", "clamp", BAD)
    assert spliced is not None
    assert not run_generated_test(HIDDEN, spliced, "clamp", require_focal_execution=True).passed


def test_c3_writes_il_then_fixes_code_against_compiled_tests():
    provider = MockProvider(responses=[f"```yaml\n{IL}```", BAD, GOOD])
    out = run_code_arm("C3", provider, CFG, paragraph="P", template="T", module_src=MODULE,
                       owner=owner_of(MODULE, "clamp"), name="clamp", max_rounds=2)
    assert out.il_valid and out.tests_source == "compiled"
    assert [r["passed"] for r in out.rounds] == [False, True]
    assert out.code == GOOD
    code_prompts = [c[0] for c in provider.calls[1:]]
    assert "The method must pass these tests" in code_prompts[0] and "def _il_resolve" not in code_prompts[0]
    assert "Running the tests against it failed" in code_prompts[1]


def test_c3_falls_back_to_single_shot_when_il_stays_invalid():
    provider = MockProvider(responses=["```yaml\nunit: {name: clamp}\n```", "still bad", GOOD])
    out = run_code_arm("C3", provider, CFG, paragraph="P", template="T", module_src=MODULE,
                       owner="Solution", name="clamp", il_repairs=1)
    assert out.il_valid is False and out.tests is None and out.rounds == [] and out.code == GOOD


def test_c1_uses_its_own_tests_and_c0_c2_are_single_shot():
    own_tests = "```python\ndef test_x():\n    assert clamp(50) == 10\n```"
    provider = MockProvider(responses=[own_tests, GOOD])
    out = run_code_arm("C1", provider, CFG, paragraph="PARA", template="TPL", module_src=MODULE,
                       owner="Solution", name="clamp")
    assert out.tests_source == "model" and out.rounds[-1]["passed"] is True
    assert "PARA" in provider.calls[0][0] and "TPL" not in provider.calls[1][0]
    for arm, text in (("C0", "PARA"), ("C2", "TPL")):
        p = MockProvider(responses=[GOOD])
        o = run_code_arm(arm, p, CFG, paragraph="PARA", template="TPL", module_src=MODULE,
                         owner="Solution", name="clamp")
        assert len(p.calls) == 1 and text in p.calls[0][0] and o.rounds == []


def test_contract_arm_differs_from_c3_only_by_the_contract_line():
    a = code_prompt("R", "S", "Solution", "T", contracts=False)
    b = code_prompt("R", "S", "Solution", "T", contracts=True)
    assert "pre:" in b and b.replace("pre:", "").count("post:") == 1
    assert len(b) > len(a) and b.startswith(a[:40])
    assert visible_tests("HEADER\n\ndef test_c0_x():\n    pass\n").endswith("def test_c0_x():\n    pass\n")


def test_openai_payload_and_thinking_split(monkeypatch):
    monkeypatch.setenv("APL_OAI_FLAVOR", "llamacpp")
    cfg = ModelConfig(checkpoint="m", backend="openai", precision="fp16", repetition_penalty=1.1, seed=3)
    body = OpenAICompatProvider("m", "http://x/v1").payload("hi", cfg)
    assert body["repeat_penalty"] == 1.1 and "repetition_penalty" not in body and body["seed"] == 3
    assert body["chat_template_kwargs"] == {"enable_thinking": True}
    assert split_thinking("<think>a</think> b", None) == ("a", "b")
    assert split_thinking("b", "r") == ("r", "b")
    assert split_thinking("plain", None) == (None, "plain")


def test_c0k_c2k_are_c0_c2_plus_only_the_contract_line():
    from agentic_patterns_lab.patterns.spec_first.codegen import CONTRACT_LINE
    for base, k in (("C0", "C0k"), ("C2", "C2k")):
        prompts = []
        for arm in (base, k):
            p = MockProvider(responses=[GOOD])
            run_code_arm(arm, p, CFG, paragraph="PARA", template="TPL", module_src=MODULE,
                         owner="Solution", name="clamp")
            assert len(p.calls) == 1
            prompts.append(p.calls[0][0])
        assert CONTRACT_LINE not in prompts[0] and prompts[0] == prompts[1].replace(CONTRACT_LINE, "")
