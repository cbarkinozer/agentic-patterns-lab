from agentic_patterns_lab.evaluation.compare import _rank, aggregate


def test_rank_handles_ties_with_average_rank():
    # two tied for best (rank 1.5 each), one clearly worst (rank 3)
    assert _rank([10, 10, 5], higher_is_better=True) == [1.5, 1.5, 3.0]


def test_rank_lower_is_better_inverts_order():
    assert _rank([1, 2, 3], higher_is_better=False) == [1.0, 2.0, 3.0]


def test_aggregate_computes_expected_metrics():
    rows = [
        {"passed": True, "oracle_class": "STRONG", "smells": ["eager_test"],
         "focal_lines_covered": 4, "focal_lines_total": 4, "mutants_total": 2, "mutants_killed": 2},
        {"passed": False, "oracle_class": None, "smells": [],
         "focal_lines_covered": 1, "focal_lines_total": 4, "mutants_total": 0, "mutants_killed": 0},
    ]
    agg = aggregate(rows)
    assert agg["pass_at_1"] == 0.5
    assert agg["coverage"] == 5 / 8
    assert agg["mutation_score"] == 1.0
    assert agg["nontrivial_pass_at_1"] == 0.5
    assert agg["mean_smells"] == 0.5


def test_aggregate_handles_no_mutants_as_none_not_zero():
    rows = [{"passed": False, "oracle_class": None, "smells": [],
             "focal_lines_covered": None, "focal_lines_total": None,
             "mutants_total": 0, "mutants_killed": 0}]
    agg = aggregate(rows)
    assert agg["mutation_score"] is None
    assert agg["coverage"] is None
