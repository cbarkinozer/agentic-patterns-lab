from pathlib import Path

import pytest

from agentic_patterns_lab.domains.unit_test_generation.dataset import load_tasks

TESTCONTEXTBENCH_DIR = Path(
    "/Users/cbarkinozer/Documents/GitHub/slm_test_generation/TestEval/data"
)
TIER_B_PATH = TESTCONTEXTBENCH_DIR / "realworld-py-v2-tier-B.jsonl"

pytestmark = pytest.mark.skipif(
    not TIER_B_PATH.exists(),
    reason="TestContextBench-Py dataset not available at the expected sibling-repo path",
)


def test_load_tasks_returns_300_tasks_with_balanced_dependency_levels():
    tasks = load_tasks(TIER_B_PATH)
    assert len(tasks) == 300

    counts = {}
    for task in tasks:
        counts[task.dependency_level] = counts.get(task.dependency_level, 0) + 1
    assert counts == {"L0": 75, "L1": 75, "L2": 75, "L3": 75}


def test_load_tasks_exposes_all_three_context_tiers_and_real_reference_module():
    tasks = load_tasks(TIER_B_PATH)
    task = tasks[0]

    assert set(task.context_cards.keys()) == {"A", "B", "C"}
    # Context text must be the stubbed prompt (contains the "..." placeholder body).
    assert "..." in task.context_for_tier("A")
    # The reference module is the real implementation, not the stub.
    assert "..." not in task.reference_module
    assert task.func_name in task.reference_module


def test_load_tasks_is_identical_regardless_of_which_tier_file_is_loaded():
    tasks_b = {t.id: t for t in load_tasks(TIER_B_PATH)}
    tasks_c = {
        t.id: t
        for t in load_tasks(TESTCONTEXTBENCH_DIR / "realworld-py-v2-tier-C.jsonl")
    }

    assert tasks_b.keys() == tasks_c.keys()
    sample_id = next(iter(tasks_b))
    assert tasks_b[sample_id].reference_module == tasks_c[sample_id].reference_module
    assert tasks_b[sample_id].context_cards == tasks_c[sample_id].context_cards


# --- Solution wrapper removal (user, 2026-12-28: "forget Solution") -------------------

from agentic_patterns_lab.domains.unit_test_generation.dataset import unwrap_solution_module  # noqa: E402

WRAPPED = '''import json

class Solution:
    def parse(self, text: str, /, strict=True) -> dict:
        """Parse it.

        More text.
        """
        return json.loads(text)

AFTER = 1
'''


def test_unwrap_turns_a_wrapped_function_back_into_a_module_function() -> None:
    out = unwrap_solution_module(WRAPPED, "parse", None)
    assert "Solution" not in out and "self" not in out
    fn = out.split("def parse(", 1)[1]
    assert fn.startswith("text: str, /, strict=True)")
    assert '    """Parse it.\n\n    More text.\n    """' in out  # docstring back at function indent
    assert out.endswith("AFTER = 1\n")
    ns: dict[str, object] = {}
    exec(compile(out, "<unwrapped>", "exec"), ns)  # noqa: S102
    assert ns["parse"]('{"a": 1}') == {"a": 1}  # pyright: ignore[reportCallIssue, reportOptionalCall]


def test_unwrap_renames_the_wrapper_to_the_real_class_for_a_method() -> None:
    out = unwrap_solution_module(WRAPPED, "parse", "Parser")
    assert "class Parser:" in out and "Solution" not in out and "def parse(self, text" in out


def test_smoke_tasks_lose_solution_and_methods_get_their_recovered_class() -> None:
    from agentic_patterns_lab.patterns.spec_first.codegen import owner_of

    tasks = load_tasks(TIER_B_PATH, unwrap_solution=True)
    smoke = [t for t in tasks if t.id in {"rwt2_1da9d503f7bb", "rwt2_9f8cc7f24703", "rwt2_c3cecdc1ff09"}]
    owners = {t.id: owner_of(t.reference_module, t.func_name) for t in smoke}
    assert owners == {"rwt2_1da9d503f7bb": "", "rwt2_9f8cc7f24703": "IOHandles",
                      "rwt2_c3cecdc1ff09": "MockQuery"}
    assert all("Solution" not in t.reference_module for t in smoke)
    assert load_tasks(TIER_B_PATH)[0].reference_module.count("class Solution") == 1  # default unchanged
