"""Idea 217 - text and arithmetic only: splits, gate C's legs, the go rule, the cost limit, the choice of the gated arm, the
fallbacks, the graph network's flat file, the oracle's labels and ratio, the thresholds, the time statistic and the seed
lists. No tool is run, no GPU is used, no file is written."""
import math
import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import picker_core as PC  # noqa: E402


def _good_stats(**over):
    stats = {"time_vs_growth_med": 0.95, "time_vs_growth_hi": 0.98, "time_vs_engine_med": 0.9,
             "time_vs_tau_med": 0.97, "time_vs_tau_hi": 0.99, "tree_vs_growth_med_pct": 0.5,
             "tree_vs_growth_max_mesh_pct": 2.0, "tree_vs_tau_med_pct": -0.1, "aa_ratio": 1.002, "aa_half_width": 0.01}
    stats.update(over)
    return stats


# -- splits ----------------------------------------------------------------------------------------------------------

def test_split_ranges_match_the_plan():
    assert PC.path_ids("train") == list(range(104, 116))
    assert PC.path_ids("validation") == list(range(116, 124))
    assert PC.path_ids("held") == list(range(124, 140))
    assert len(PC.path_ids("train")) == 12 and len(PC.path_ids("validation")) == 8 and len(PC.path_ids("held")) == 16


def test_splits_do_not_overlap_and_stay_in_range():
    assert PC.check_splits() == []
    bad = PC.check_splits({"train": list(range(104, 116)), "validation": list(range(115, 123)), "held": list(range(124, 140))})
    assert any("both" in p for p in bad)
    out = PC.check_splits({"train": list(range(100, 112)), "validation": list(range(116, 124)), "held": list(range(124, 140))})
    assert any("outside 104 to 139" in p for p in out)


def test_unknown_split_is_an_error():
    try:
        PC.path_ids("test")
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_mesh_folds_cover_every_mesh_once_and_are_repeatable():
    meshes = [f"C{i}" for i in range(8)]
    a = PC.split_mesh_folds(meshes, 4, 20261327)
    b = PC.split_mesh_folds(meshes, 4, 20261327)
    assert a == b
    flat = sorted(m for fold in a for m in fold)
    assert flat == sorted(meshes)
    assert all(len(f) == 2 for f in a)


# -- gate C ----------------------------------------------------------------------------------------------------------

def test_gate_c_passes_when_every_leg_holds():
    legs = PC.gate_c_row(_good_stats())
    assert set(legs) == set(PC.GATE_C_CRITERIA)
    assert all(v == 1.0 for v in legs.values())


def test_each_gate_c_leg_fails_on_its_own_condition():
    cases = {
        "faster_than_growth": {"time_vs_growth_hi": 1.01},
        "below_engine_time": {"time_vs_engine_med": 1.0},
        "tree_within_tolerance": {"tree_vs_growth_med_pct": 1.2},
        "faster_than_tau_drift": {"time_vs_tau_med": 1.0},
        "tree_no_worse_than_tau": {"tree_vs_tau_med_pct": 0.05},
        "aa_control_ok": {"aa_ratio": 1.02},
    }
    for leg, change in cases.items():
        legs = PC.gate_c_row(_good_stats(**change))
        assert legs[leg] == 0.0, leg
        assert sum(legs.values()) == len(PC.GATE_C_CRITERIA) - 1, leg


def test_a_mesh_more_than_three_percent_worse_fails_the_tree_leg():
    assert PC.gate_c_row(_good_stats(tree_vs_growth_max_mesh_pct=3.5))["tree_within_tolerance"] == 0.0


def test_missing_values_fail_their_leg():
    legs = PC.gate_c_row({})
    assert all(v == 0.0 for v in legs.values())


# -- costs, go rule, gated arm ---------------------------------------------------------------------------------------

def test_predicted_net_saving_arithmetic():
    net = PC.predicted_net_saving(0.769, 6.16, 20.40, 1.5)
    assert math.isclose(net, (0.769 * 6.16 - 1.5) / 20.40, rel_tol=1e-12)
    assert PC.go_rule(net, tree_within=True)
    assert not PC.go_rule(net, tree_within=False)
    assert not PC.go_rule(0.02, tree_within=True)


def test_cost_limit_is_one_point_five_microseconds():
    assert PC.within_cost_limit(1.5)
    assert not PC.within_cost_limit(1.51)
    assert not PC.within_cost_limit(float("nan"))


def test_gated_arm_is_the_best_that_fits_limits():
    rows = {
        "rf": {"net_saving": 0.10, "infer_us": 1.0, "tree_pct": 0.5, "max_mesh_pct": 2.0},
        "gbt": {"net_saving": 0.12, "infer_us": 1.2, "tree_pct": 0.4, "max_mesh_pct": 2.5},
        "gnn": {"net_saving": 0.20, "infer_us": 2.5, "tree_pct": 0.1, "max_mesh_pct": 1.0},  # over the cost limit
    }
    assert PC.choose_gated_arm(rows) == "gbt"


def test_no_qualifying_arm_gives_none():
    rows = {"rf": {"net_saving": 0.10, "infer_us": 1.0, "tree_pct": 1.5, "max_mesh_pct": 2.0}}
    assert PC.choose_gated_arm(rows) is None


# -- fallbacks -------------------------------------------------------------------------------------------------------

def test_safety_rule_rebuilds_whatever_the_score():
    assert PC.node_decision(6.5, -100.0, 0.0) == (PC.REBUILD, "safety")


def test_non_finite_score_uses_the_growth_rule():
    assert PC.node_decision(3.0, float("nan"), 0.0) == (PC.REBUILD, "fallback_growth")
    assert PC.node_decision(2.0, float("nan"), 0.0) == (PC.KEEP, "fallback_growth")


def test_picker_rebuilds_above_tau():
    assert PC.node_decision(1.5, 0.3, 0.2) == (PC.REBUILD, "picker")
    assert PC.node_decision(1.5, 0.1, 0.2) == (PC.KEEP, "picker")


# -- graph network ---------------------------------------------------------------------------------------------------

def test_top_of_tree_topology():
    parent, children = PC.tree_neighbours(31)
    assert parent[0] == -1 and parent[1] == 0 and parent[2] == 0 and parent[30] == 14
    assert list(children[0]) == [1, 2]
    assert (children[15:] == -1).all()


def _full_tree(depth=4):
    """Child arrays of a full binary tree of the given depth, breadth-first ids (leaves at depth `depth` have -1)."""
    n = 2 ** (depth + 1) - 1
    left = [2 * i + 1 if 2 * i + 2 < n else -1 for i in range(n)]
    right = [2 * i + 2 if 2 * i + 2 < n else -1 for i in range(n)]
    return left, right


def test_full_top_is_recognised_and_is_breadth_first():
    left, right = _full_tree()
    order, full = PC.top_layout(left, right, 4)
    assert full and order == list(range(31))


def test_unbalanced_top_is_not_full():
    left, right = _full_tree()
    right[1] = -1          # cutting node 1's right child removes its subtree: 7 nodes (4, 9, 10, 19 to 22)
    order, full = PC.top_layout(left, right, 4)
    assert not full
    assert len(order) == 24


def test_top_with_a_missing_inner_child_is_not_full():
    # node 2 keeps one child: its right subtree (7 nodes) is gone, so the count is 24, not 31
    left, right = _full_tree()
    left = list(left)
    right = list(right)
    left[2] = 5
    right[2] = -1
    order, full = PC.top_layout(left, right, 4)
    assert not full


def test_node_ids_need_not_equal_the_heap_index():
    # the same shape with ids renumbered: the top layout follows the child arrays, not the id values
    left = [1, 3, 5, -1, -1, -1, -1, -1]
    right = [2, 4, 6, -1, -1, -1, -1, -1]
    order, full = PC.top_layout(left, right, 2)
    assert order == [0, 1, 2, 3, 4, 5, 6]
    assert full is True  # 2**3 - 1 = 7 nodes at depths 0 to 2, every inner node has two children


def test_seed_overlap_is_reported_and_clean_plans_pass():
    assert PC.check_seed_overlap({"held": [20261931]}, {"205": [20261911, 20261921]}) == []
    bad = PC.check_seed_overlap({"held": [20261921, 20261931]}, {"205": [20261911, 20261921]})
    assert len(bad) == 1 and "20261921" in bad[0]


def _params(hidden, rounds, seed=0):
    rng = np.random.default_rng(seed)
    p = {"w_in": rng.normal(size=(hidden, PC.NODE_FEATURES)), "b_in": rng.normal(size=hidden), "rounds": [],
         "w_out": rng.normal(size=hidden), "b_out": 0.25}
    for _ in range(rounds):
        p["rounds"].append({k: rng.normal(size=(hidden, hidden)) for k in ("w_self", "w_parent", "w_child")}
                           | {"b": rng.normal(size=hidden)})
    return p


def test_zero_network_returns_its_output_bias():
    p = _params(8, 2)
    for key in ("w_in", "b_in", "w_out"):
        p[key] = np.zeros_like(np.asarray(p[key], float))
    for rnd in p["rounds"]:
        for key in rnd:
            rnd[key] = np.zeros_like(np.asarray(rnd[key], float))
    out = PC.gnn_forward(np.ones((31, PC.NODE_FEATURES)), p)
    assert out.shape == (31,)
    assert np.allclose(out, 0.25)


def test_flat_file_round_trips_and_has_the_declared_size():
    p = _params(8, 2)
    header, body = PC.gnn_pack(p)
    assert body.size == PC.gnn_flat_size(8, 2)
    back = PC.gnn_unpack(header, body)
    x = np.linspace(-1, 1, 31 * PC.NODE_FEATURES).reshape(31, PC.NODE_FEATURES)
    assert np.allclose(PC.gnn_forward(x, p), PC.gnn_forward(x, back))


def test_flat_file_refuses_a_wrong_header_and_a_short_body():
    p = _params(8, 1)
    header, body = PC.gnn_pack(p)
    bad = header.copy()
    bad[0] = 1
    for args in ((bad, body), (header, body[:-1])):
        try:
            PC.gnn_unpack(*args)
        except ValueError:
            continue
        raise AssertionError("expected ValueError")


def test_folded_standardisation_gives_the_same_scores_on_raw_inputs():
    p = _params(8, 2, seed=3)
    x = np.linspace(-2.0, 5.0, 31 * PC.NODE_FEATURES).reshape(31, PC.NODE_FEATURES)
    mean = np.linspace(-1.0, 3.0, PC.NODE_FEATURES)
    std = np.linspace(0.5, 4.0, PC.NODE_FEATURES)
    raw = PC.gnn_fold_standardise(p, mean, std)
    assert np.allclose(PC.gnn_forward(x, raw), PC.gnn_forward((x - mean) / std, p))
    try:
        PC.gnn_fold_standardise(p, mean, np.zeros(PC.NODE_FEATURES))
    except ValueError:
        return
    raise AssertionError("expected ValueError for a zero deviation")


def test_per_node_network_is_a_network_with_zero_rounds():
    p = _params(8, 0, seed=5)
    x = np.linspace(-1.0, 1.0, 31 * PC.NODE_FEATURES).reshape(31, PC.NODE_FEATURES)
    want = np.maximum(x @ np.asarray(p["w_in"]).T + p["b_in"], 0.0) @ p["w_out"] + p["b_out"]
    assert np.allclose(PC.gnn_forward(x, p), want)
    header, body = PC.gnn_pack(p)
    assert int(header[3]) == 0 and body.size == PC.gnn_flat_size(8, 0)


# -- labels, the oracle's ratio, thresholds ---------------------------------------------------------------------------

def test_choice_labels_mark_roots_and_leave_out_nodes_under_a_rebuilt_ancestor():
    parent = [-1, 0, 0, 1, 1]
    log_ratio = np.array([[0.5, 0.9, 0.1, 0.9, 0.0],     # the root is above: everything under it is left out
                          [0.0, 0.9, 0.1, 0.9, 0.0],     # node 1 is above: its children 3 and 4 are left out
                          [0.0, 0.0, 0.0, 0.9, 0.0]])    # only node 3 is above
    label, mask = PC.choice_labels(log_ratio, parent, 0.3)
    assert label.tolist() == [[1, 1, 0, 1, 0], [0, 1, 0, 1, 0], [0, 0, 0, 1, 0]]
    assert mask.tolist() == [[True, False, False, False, False], [True, True, True, False, False], [True] * 5]
    # on the kept rows the label is exactly "the oracle rebuilds this node as a root"
    assert (label[mask] == np.array([1, 0, 1, 0, 0, 0, 0, 1, 0])).all()


def test_choice_labels_refuse_a_parent_after_its_child():
    try:
        PC.choice_labels(np.zeros((1, 2)), [1, -1], 0.1)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_r_star_is_the_ratio_that_avoids_most_with_no_mesh_worse():
    ratios = [1.1, 1.2, 1.5, 2.0]
    nodes = [[0.9, 0.9], [0.6, 0.7], [0.4, 0.5], [0.2, 0.3]]
    sah = [[0.99, 1.0], [1.0, 0.98], [1.0, 1.004], [1.1, 1.2]]   # 1.5 is worse on one mesh; 2.0 on both
    assert PC.choose_r_star(ratios, nodes, sah) == 1
    assert PC.choose_r_star(ratios, nodes, [[1.01, 1.0]] * 4) is None
    assert PC.choose_r_star([1.1, 1.2], [[0.5, 0.5], [0.5, 0.5]], [[1.0, 1.0], [1.0, 1.0]]) == 0  # a tie: the smaller ratio


def test_neighbour_ratios_are_one_grid_step_each_side():
    grid = [1.02, 1.05, 1.1, 1.2, 1.35]
    assert PC.neighbour_ratios(grid, 3) == [1.1, 1.2, 1.35]
    assert PC.neighbour_ratios(grid, 0) == [1.02, 1.05]
    assert PC.neighbour_ratios(grid, 4) == [1.2, 1.35]


def test_tau_candidates_hold_the_natural_threshold_and_the_quantiles():
    scores = np.arange(101, dtype=float)
    taus = PC.tau_candidates(scores, [0.5, 0.9], 0.25)
    assert taus == [0.25, 50.0, 90.0]
    assert PC.tau_candidates([float("nan")], [0.5], 0.5) == [0.5]
    assert PC.tau_candidates(scores, [0.5, 0.5], 50.0) == [50.0]


def test_avoided_share_and_the_usable_guard():
    assert math.isclose(PC.avoided_share(25.0, 100.0), 0.75)
    assert PC.avoided_share(120.0, 100.0) < 0.0
    assert math.isnan(PC.avoided_share(1.0, 0.0))
    assert PC.usable_picker([3, 5], [3, 5], [800, 800])
    assert not PC.usable_picker([3, 0], [3, 0], [800, 800])       # never rebuilds on one mesh
    assert not PC.usable_picker([900, 5], [800, 5], [800, 800])   # rebuilds on every frame of one mesh
    assert not PC.usable_picker([], [], [])


def test_frame_bins_are_zero_based_and_clipped():
    bins = [[1, 32], [33, 100], [101, 200], [201, 400]]
    assert PC.frame_bins(bins, 400) == [("1-32", 0, 31), ("33-100", 32, 99), ("101-200", 100, 199), ("201-400", 200, 399)]
    assert PC.frame_bins(bins, 64) == [("1-32", 0, 31), ("33-64", 32, 63)]


def test_subsample_is_sorted_repeatable_and_bounded():
    assert PC.split_subsample(5, 10, 1).tolist() == [0, 1, 2, 3, 4]
    a = PC.split_subsample(1000, 100, 7)
    assert a.size == 100 and len(set(a.tolist())) == 100 and (np.diff(a) > 0).all()
    assert (a == PC.split_subsample(1000, 100, 7)).all()


# -- the time statistic -------------------------------------------------------------------------------------------------

def test_median_ratio_is_per_mesh_pooled_then_the_median_over_meshes():
    num = np.array([[1.0, 3.0], [2.0, 2.0], [9.0, 9.0]])
    den = np.array([[2.0, 2.0], [4.0, 4.0], [10.0, 10.0]])
    out = PC.median_ratio_range(num, den)
    assert out["per_mesh"] == [1.0, 0.5, 0.9] and out["median"] == 0.9 and math.isnan(out["hi"])


def test_range_from_identity_draws_is_the_point_value():
    num = np.array([[1.0, 3.0], [2.0, 2.0], [9.0, 9.0]])
    den = np.array([[2.0, 2.0], [4.0, 4.0], [10.0, 10.0]])
    paths = np.tile(np.arange(2), (5, 1))
    meshes = np.tile(np.arange(3), (5, 1))
    out = PC.median_ratio_range(num, den, paths, meshes, 0.95)
    assert out["lo"] == out["hi"] == out["median"] == 0.9 and out["half_width"] == 0.0


def test_range_covers_the_spread_of_resampled_meshes_and_draws_are_repeatable():
    num = np.array([[1.0], [2.0], [3.0]])
    den = np.ones((3, 1))
    paths = PC.split_bootstrap_draws(1, 200, 11)
    meshes = PC.split_bootstrap_mesh_draws(3, 200, 11)
    assert (meshes == PC.split_bootstrap_mesh_draws(3, 200, 11)).all() and meshes.shape == (200, 3)
    out = PC.median_ratio_range(num, den, paths, meshes, 0.95)
    assert out["lo"] == 1.0 and out["hi"] == 3.0 and out["median"] == 2.0 and out["half_width"] == 1.0


# -- seeds of the earlier ideas -----------------------------------------------------------------------------------------

def test_earlier_seed_lists_follow_the_configs():
    c184 = {"motion_seed": 100, "split": {"paths": 3}}
    c95 = {"merge_seed": 7}
    c194 = {"motion_seed": 100, "split": {"paths": 4}, "fresh_merge_seeds": [11, 12]}
    c205 = {"motion_seed": 100, "split": {"paths": 5}, "fresh_merge_seeds": [21], "calibration_merge_seeds": [31]}
    c214 = {"motion_seed": 100, "path_id_offset": 5, "paths": 2}
    got = PC.earlier_seed_lists(c184, c95, c194, c205, c214)
    assert got["idea 184 mesh seed (idea 95's merge seed)"] == [7]
    assert got["idea 194 mesh seeds"] == [11, 12] and got["idea 205 mesh seeds"] == [21, 31]
    assert got["idea 184 path seeds"] == [100, 101, 102] and got["idea 205 path seeds"] == [100, 101, 102, 103, 104]
    assert got["idea 214 path seeds"] == [105, 106]
    own = {"paths": [100 + i for i in PC.path_ids("held")]}
    assert PC.check_seed_overlap(own, got) == []                      # ids 124 to 139 are past every earlier id
    assert PC.check_seed_overlap({"paths": [105]}, got) != []


# -- round 2: quick ids, the top of a held tree, member overlap, the threshold table, versions ---------------------------

def test_quick_path_ids_are_above_the_full_run_and_do_not_overlap():
    assert PC.path_ids("train", quick=True) == [140, 141]
    assert PC.path_ids("validation", quick=True) == [142, 143]
    assert PC.path_ids("held", quick=True) == [144, 145]
    assert PC.path_ids("held") == list(range(124, 140))            # the full run's ids are unchanged
    assert PC.check_quick_splits() == []
    full = {i for s in PC.SPLIT_RANGES for i in PC.path_ids(s)}
    quick = {i for s in PC.QUICK_SPLIT_RANGES for i in PC.path_ids(s, quick=True)}
    assert not (full & quick) and len(quick) == 6
    saved = dict(PC.QUICK_SPLIT_RANGES)
    try:
        PC.QUICK_SPLIT_RANGES["held"] = (124, 126)                 # the old quick run's ids: refused
        assert any("not above the full run's ids" in p for p in PC.check_quick_splits())
        PC.QUICK_SPLIT_RANGES["held"] = (142, 144)                 # the same ids as quick validation: refused
        assert any("in both" in p for p in PC.check_quick_splits())
    finally:
        PC.QUICK_SPLIT_RANGES.clear()
        PC.QUICK_SPLIT_RANGES.update(saved)
    assert PC.check_quick_splits() == []


def test_a_top_with_a_leaf_at_the_last_level_is_not_all_inner():
    left, right = _full_tree(5)                                    # depth 5: the 31 nodes of depth 0 to 4 are all inner
    assert PC.top_all_inner(left, right, 4)
    left4, right4 = _full_tree(4)                                  # depth 4: the 16 nodes at depth 4 are leaves
    assert PC.top_layout(left4, right4, 4)[1] and not PC.top_all_inner(left4, right4, 4)
    left, right = list(left), list(right)
    left[20], right[20] = -1, -1                                   # one node of depth 4 becomes a leaf
    assert not PC.top_all_inner(left, right, 4)
    left, right = _full_tree(5)
    left, right = list(left), list(right)
    left[3], right[3] = -1, -1                                     # a leaf at depth 2: the top is not full at all
    assert not PC.top_all_inner(left, right, 4)


def test_member_overlap_counts_repeats_as_copies():
    assert PC.member_overlap(["a", "b", "c"], ["a", "b", "c"]) == 1.0
    assert PC.member_overlap(["a", "b", "c", "d"], ["x", "a", "c"]) == 0.5
    assert PC.member_overlap(["a", "a", "b"], ["a", "z"]) == 1.0 / 3.0
    assert PC.member_overlap(["a"], []) == 0.0 and PC.member_overlap([], ["a"]) == 0.0


def test_tau_table_keeps_every_threshold_and_marks_the_rejected_ones():
    grid = [1.5, 2.0, 2.5, 3.0]
    time = [[1.2, 1.2], [1.05, 1.1], [1.0, 1.0], [0.9, 0.95]]
    sah = [[0.97, 0.98], [0.99, 1.0], [1.0, 1.0], [0.96, 1.05]]    # 3.0: fine at the median, one mesh 5 % worse
    rows = PC.tau_table(grid, time, sah, 1.01, 1.03, chosen=2.5)
    assert [r["tau"] for r in rows] == grid
    assert [r["status"] for r in rows] == ["eligible", "eligible", "chosen", "rejected: tree"]
    assert rows[3]["max_sah_ratio"] == 1.05 and math.isclose(rows[3]["median_sah_ratio"], 1.005)
    assert math.isclose(rows[3]["median_time_ratio"], 0.925)       # the rejected value keeps its numbers
    median_bad = PC.tau_table([4.0], [[0.8, 0.8]], [[1.02, 1.02]], 1.01, 1.03)
    assert median_bad[0]["status"] == "rejected: tree"
    assert PC.tau_table([4.0], [[0.8]], [[float("nan")]], 1.01, 1.03)[0]["status"] == "rejected: tree"
    try:
        PC.tau_table(grid, time[:2], sah[:2], 1.01, 1.03)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_version_problems_want_the_exact_versions():
    want = {"scikit-learn": "1.6.1", "lightgbm": "4.6.0"}
    assert PC.version_problems({"scikit-learn": "1.6.1", "lightgbm": "4.6.0", "numpy": "2.0.2"}, want) == []
    bad = PC.version_problems({"scikit-learn": "1.7.0"}, want)
    assert len(bad) == 2 and "1.7.0" in bad[0] and "not found" in bad[1]


def test_params_finite_reads_the_round_weights_too():
    p = _params(8, 2)
    assert PC.params_finite(p)
    p["rounds"][1]["w_child"] = np.array(p["rounds"][1]["w_child"], float)
    p["rounds"][1]["w_child"][0, 0] = float("nan")
    assert not PC.params_finite(p)
    q = _params(8, 0)
    assert PC.params_finite(q)
    q["b_out"] = float("inf")
    assert not PC.params_finite(q)


def test_gpu_sentence_follows_the_numbers():
    slow = PC.gpu_round_trip_sentence([450.0, 300.0], 20.0)
    assert "15.0 times" in slow and "CPU is where" in slow
    fast = PC.gpu_round_trip_sentence([12.0], 20.0)
    assert "not above" in fast and "times the whole update" not in fast
    assert "not measured" in PC.gpu_round_trip_sentence([], 20.0)
    assert "not measured" in PC.gpu_round_trip_sentence([300.0], float("nan"))


def test_cost_limit_and_tree_tolerance_are_the_decided_numbers():
    import json
    cfg = json.loads((IDEA / "configs" / "drift_picker.json").read_text(encoding="utf-8"))
    assert cfg["cost"]["infer_limit_us"] == 1.5
    assert cfg["go_rule"]["min_predicted_net_saving"] == 0.03
    assert cfg["tree_tolerance_median_pct"] == 1.0 and cfg["tree_tolerance_mesh_pct"] == 3.0
    assert cfg["safety_area_ratio"] == 6.0
