from agentic_patterns_lab.evaluation.compare import (
    _INDEX_METRICS,
    _pareto_frontier,
    _quality_index,
    _rank,
    aggregate,
    common_subset_metrics,
)


def test_rank_handles_ties_with_average_rank():
    # two tied for best (rank 1.5 each), one clearly worst (rank 3)
    assert _rank([10, 10, 5], higher_is_better=True) == [1.5, 1.5, 3.0]


def test_rank_lower_is_better_inverts_order():
    assert _rank([1, 2, 3], higher_is_better=False) == [1.0, 2.0, 3.0]


def test_aggregate_computes_expected_metrics_with_denominators():
    rows = [
        {"passed": True, "oracle_class": "STRONG", "smells": ["eager_test"],
         "focal_lines_covered": 4, "focal_lines_total": 4, "mutants_total": 2,
         "mutants_killed": 2, "generation_tps": 40.0, "wall_clock_seconds": 3.0},
        {"passed": False, "oracle_class": None, "smells": [],
         "focal_lines_covered": 1, "focal_lines_total": 4, "mutants_total": 0,
         "mutants_killed": 0, "generation_tps": 60.0, "wall_clock_seconds": 1.0},
    ]
    agg = aggregate(rows)
    assert agg["pass_at_1"] == 0.5
    assert agg["coverage"] == 5 / 8
    assert agg["mutation_score"] == 1.0  # micro-averaged: 2 killed / 2 total
    assert agg["assertion_strength"] == 1.0  # the one passing test is STRONG
    assert agg["nontrivial_pass_at_1"] == 0.5
    assert agg["mean_smells"] == 0.5
    # denominators travel with the conditional metrics
    assert agg["n_total"] == 2
    assert agg["n_passed"] == 1
    assert agg["n_mutation_tasks"] == 1
    assert agg["n_mutants"] == 2
    # speed, reported but kept out of the index
    assert agg["mean_generation_tps"] == 50.0
    assert agg["mean_wall_clock_seconds"] == 2.0


def test_mutation_is_micro_averaged_not_mean_of_percentages():
    # one task kills 1/1 (100%), another kills 1/20 (5%). Macro-average would
    # be ~52%; micro-average (the correct one) is 2/21 ~= 9.5%.
    rows = [
        {"passed": True, "oracle_class": "WEAK", "smells": [],
         "focal_lines_covered": None, "focal_lines_total": None,
         "mutants_total": 1, "mutants_killed": 1},
        {"passed": True, "oracle_class": "WEAK", "smells": [],
         "focal_lines_covered": None, "focal_lines_total": None,
         "mutants_total": 20, "mutants_killed": 1},
    ]
    agg = aggregate(rows)
    assert agg["mutation_score"] == 2 / 21
    assert agg["n_mutants"] == 21


def test_aggregate_handles_no_mutants_as_none_not_zero():
    rows = [{"passed": False, "oracle_class": None, "smells": [],
             "focal_lines_covered": None, "focal_lines_total": None,
             "mutants_total": 0, "mutants_killed": 0}]
    agg = aggregate(rows)
    assert agg["mutation_score"] is None
    assert agg["coverage"] is None
    assert agg["assertion_strength"] is None  # no passing tests
    assert agg["n_mutants"] == 0


def test_quality_index_respects_priority_weights():
    # Run A wins pass_at_1 (weight 5) but loses everything else; run B is the
    # mirror. The priority weight on pass_at_1 must pull A's index below B's.
    weights = {m: w for m, _, w in _INDEX_METRICS}
    ranks = {
        "pass_at_1": [1.0, 2.0],       # A better
        "coverage": [2.0, 1.0],        # B better
        "mutation_score": [2.0, 1.0],  # B better
        "assertion_strength": [2.0, 1.0],
        "mean_smells": [2.0, 1.0],
    }
    idx_a = _quality_index(ranks, 0)
    idx_b = _quality_index(ranks, 1)
    # A: 5*1 + (4+3+2+1)*2 = 25 ; B: 5*2 + (4+3+2+1)*1 = 20 -> B actually wins
    assert idx_a == 5 * 1 + (weights["coverage"] + weights["mutation_score"]
                             + weights["assertion_strength"] + weights["mean_smells"]) * 2
    assert idx_b < idx_a  # losing only pass_at_1 but winning 4 axes still wins


def test_common_subset_only_uses_tasks_every_run_passes():
    # run A passes t1,t2; run B passes t2,t3. Only t2 is shared, so the
    # survivorship-controlled metrics must be computed over t2 alone -- A's
    # strong t1 result and B's strong t3 result are both excluded.
    def row(tid, passed, oracle, mt, mk):
        return {"task_id": tid, "passed": passed, "oracle_class": oracle,
                "mutants_total": mt, "mutants_killed": mk,
                "focal_lines_covered": None, "focal_lines_total": None}
    rows_by_name = {
        "A": [row("t1", True, "STRONG", 10, 10), row("t2", True, "WEAK", 4, 1)],
        "B": [row("t2", True, "STRONG", 4, 4), row("t3", True, "STRONG", 10, 10)],
    }
    shared, csm = common_subset_metrics(rows_by_name)
    assert shared == ["t2"]
    # A on t2 only: 1/4 killed, WEAK -> 0.5 ; the lucky t1 10/10 is gone
    assert csm["A"]["mutation_score"] == 1 / 4
    assert csm["A"]["assertion_strength"] == 0.5
    # B on t2 only: 4/4 killed, STRONG -> 1.0 ; its t3 10/10 is gone
    assert csm["B"]["mutation_score"] == 1.0
    assert csm["B"]["assertion_strength"] == 1.0


def test_common_subset_empty_when_no_task_passed_by_all():
    rows_by_name = {
        "A": [{"task_id": "t1", "passed": True, "oracle_class": "STRONG",
               "mutants_total": 1, "mutants_killed": 1,
               "focal_lines_covered": None, "focal_lines_total": None}],
        "B": [{"task_id": "t2", "passed": True, "oracle_class": "STRONG",
               "mutants_total": 1, "mutants_killed": 1,
               "focal_lines_covered": None, "focal_lines_total": None}],
    }
    shared, csm = common_subset_metrics(rows_by_name)
    assert shared == []
    assert csm["A"]["mutation_score"] is None  # nothing shared -> no basis
    assert csm["A"]["assertion_strength"] is None


def test_pareto_frontier_flags_dominated_run():
    # run 1 is both worse quality (higher index) AND slower than run 0 -> dominated.
    # run 2 is slower but best quality -> stays on the frontier (a trade-off).
    on = _pareto_frontier(indices=[10.0, 20.0, 5.0], costs=[2.0, 5.0, 9.0])
    assert on == [True, False, True]
