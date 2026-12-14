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
