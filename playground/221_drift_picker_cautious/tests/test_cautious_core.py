"""Idea 221 - pure tests (no GPU, no tool, no file of another idea except the config JSON read as text)."""
import json
import math
import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import cautious_core as CC  # noqa: E402


def _tree(feature, threshold, left, right, value):
    return {"feature": np.asarray(feature, np.int32), "threshold": np.asarray(threshold, np.float32),
            "left": np.asarray(left, np.int32), "right": np.asarray(right, np.int32),
            "value": np.asarray(value, np.float32)}


def _forest(mode, trees):
    """trees: list of node dicts (tree-local child ids). Returns (header, arrays) in the flat layout."""
    roots, feature, thr, left, right, value = [], [], [], [], [], []
    for t in trees:
        base = len(feature)
        roots.append(base)
        for k in range(t["feature"].size):
            leaf = t["feature"][k] < 0
            feature.append(int(t["feature"][k]))
            thr.append(float(t["threshold"][k]))
            left.append(-1 if leaf else base + int(t["left"][k]))
            right.append(-1 if leaf else base + int(t["right"][k]))
            value.append(float(t["value"][k]))
    header = np.array([CC.FOREST_MAGIC, mode, len(trees), len(feature)], np.int32)
    arrays = {"roots": np.asarray(roots, np.int32), "feature": np.asarray(feature, np.int32),
              "threshold": np.asarray(thr, np.float32), "left": np.asarray(left, np.int32),
              "right": np.asarray(right, np.int32), "value": np.asarray(value, np.float32)}
    return header, arrays


# one-split stumps on feature 0 with threshold 0.5; leaves differ per tree
def _stump(lo, hi):
    return _tree([0, -1, -1], [0.5, 0.0, 0.0], [1, -1, -1], [2, -1, -1], [0.0, lo, hi])


def test_merge_mean_mode_equals_mean_of_three_scores():
    a = _forest(CC.MODE_MEAN, [_stump(1.0, 2.0), _stump(3.0, 5.0)])
    b = _forest(CC.MODE_MEAN, [_stump(0.5, 0.25), _stump(2.0, 2.0)])
    c = _forest(CC.MODE_MEAN, [_stump(-1.0, 4.0), _stump(1.0, 1.5)])
    x = np.array([[0.1], [0.9], [0.5], [0.49]], np.float32)
    x = np.hstack([x, np.zeros((4, 11), np.float32)])
    merged = CC.merge_forests([a, b, c])
    want = np.mean([CC.forest_scores(*f, x) for f in (a, b, c)], axis=0)
    got = CC.forest_scores(*merged, x)
    assert np.allclose(got, want, atol=1e-6)
    assert int(merged[0][2]) == 6 and int(merged[0][1]) == CC.MODE_MEAN


def test_merge_unequal_tree_counts_is_still_the_mean():
    a = _forest(CC.MODE_MEAN, [_stump(1.0, 2.0)])
    b = _forest(CC.MODE_MEAN, [_stump(3.0, 5.0), _stump(0.0, 1.0), _stump(2.0, 2.0)])
    c = _forest(CC.MODE_MEAN, [_stump(0.2, 0.4), _stump(0.6, 0.8)])
    x = np.zeros((3, 12), np.float32)
    x[:, 0] = [0.1, 0.9, 0.5]
    merged = CC.merge_forests([a, b, c])
    want = np.mean([CC.forest_scores(*f, x) for f in (a, b, c)], axis=0)
    assert np.allclose(CC.forest_scores(*merged, x), want, atol=1e-6)


def test_merge_sum_mode_divides_leaves_by_three():
    a = _forest(CC.MODE_SUM, [_stump(1.0, 2.0)])
    b = _forest(CC.MODE_SUM, [_stump(0.5, 0.5), _stump(0.25, 0.25)])
    c = _forest(CC.MODE_SUM, [_stump(-2.0, 4.0)])
    x = np.zeros((2, 12), np.float32)
    x[:, 0] = [0.2, 0.8]
    merged = CC.merge_forests([a, b, c])
    want = np.mean([CC.forest_scores(*f, x) for f in (a, b, c)], axis=0)
    assert np.allclose(CC.forest_scores(*merged, x), want, atol=1e-6)
    assert int(merged[0][1]) == CC.MODE_SUM


def test_merge_refuses_mixed_modes_and_empty_input():
    a = _forest(CC.MODE_MEAN, [_stump(1.0, 2.0)])
    b = _forest(CC.MODE_SUM, [_stump(1.0, 2.0)])
    for bad in ([a, b], []):
        try:
            CC.merge_forests(bad)
        except ValueError:
            continue
        raise AssertionError("merge_forests accepted bad input")


def test_parity_error_is_zero_for_the_mean():
    assert CC.parity_error([1.0, 2.0], [[0.5, 1.0], [1.5, 3.0]]) == 0.0


def test_tree_eligible_limits():
    assert CC.tree_eligible({"a": 0.2, "b": 0.4, "c": 1.4})          # median 0.4, worst 1.4
    assert CC.tree_eligible({"a": 0.2, "b": 0.9, "c": 0.1})          # median 0.2, worst 0.9: both inside
    assert not CC.tree_eligible({"a": 0.6, "b": 0.6, "c": 0.6})      # median 0.6 above 0.5
    assert not CC.tree_eligible({"a": 0.0, "b": 1.6, "c": 0.0})      # worst 1.6 above 1.5
    assert not CC.tree_eligible({"a": float("nan"), "b": 0.0})


def test_arm_eligible_needs_every_seed():
    good = {"a": 0.1, "b": 0.2}
    bad_seed = {"a": 2.0, "b": 0.2}
    assert CC.arm_eligible({"1337": good, "2024": good, "7": good})
    assert not CC.arm_eligible({"1337": good, "2024": bad_seed, "7": good})
    assert CC.arm_eligible({"vote": good})
    assert not CC.arm_eligible({})


def _row(arm, ok, saving):
    return {"arm": arm, "eligible": ok, "net_saving": saving}


def test_pick_largest_saving_among_eligible():
    rows = [_row("rf_x", True, 0.06), _row("gbt_y", True, 0.08), _row("mlp_z", False, 0.20)]
    out = CC.pick_gated(rows)
    assert out["gated"] == "gbt_y" and out["go"] is True


def test_pick_none_eligible_is_no_go():
    rows = [_row("rf_x", False, 0.09), _row("gbt_y", False, 0.08)]
    out = CC.pick_gated(rows)
    assert out["gated"] is None and out["go"] is False and out["reason"] == "none eligible"


def test_pick_under_three_percent_is_no_go():
    rows = [_row("rf_x", True, 0.029), _row("gbt_y", True, 0.02)]
    out = CC.pick_gated(rows)
    assert out["gated"] is None and out["go"] is False
    assert out["reason"] == "predicted net saving under the go rule"


def test_pick_exactly_three_percent_passes():
    out = CC.pick_gated([_row("rf_x", True, 0.03)])
    assert out["go"] is True


def test_gate_legs_four_legs_all_hold():
    stats = {"time_vs_growth_med": 0.97, "time_vs_growth_hi": 0.99, "time_vs_engine_med": 0.9,
             "tree_vs_growth_med_pct": 0.4, "tree_vs_growth_max_mesh_pct": 2.5,
             "aa_ratio": 1.005, "aa_half_width": 0.01}
    legs = CC.gate_legs(stats)
    assert set(legs) == set(CC.GATE_CRITERIA) and len(legs) == 4 and all(v == 1.0 for v in legs.values())


def test_gate_legs_nan_fails_its_leg():
    legs = CC.gate_legs({"time_vs_growth_med": float("nan")})
    assert legs["faster_than_growth"] == 0.0 and legs["aa_control_ok"] == 0.0


def test_new_seed_problems_flags_reuse():
    out = CC.new_seed_problems({"held": [20262101, 20261937]}, {"idea 217": [20261937]})
    assert len(out) == 1 and "20261937" in out[0]
    assert CC.new_seed_problems({"held": [20262101]}, {"idea 217": [20261937]}) == []


def test_seeds_are_new_against_all_earlier_configs():
    cfg = json.loads((IDEA / "configs" / "cautious_picker.json").read_text(encoding="utf-8"))
    mine = cfg["mesh_sources"]["held_fresh_merge_seeds"] + cfg["mesh_sources"]["held_spare_merge_seeds"] + [cfg["quick"]["mesh_seed"]]
    earlier = []
    for rel in ["playground/184_refit_or_rebuild_reset/configs/refit_reset.json",
                "playground/217_drift_node_picker/configs/drift_picker.json",
                "playground/194_growth_rule_small_meshes/configs/growth_rule.json",
                "playground/205_growth_rule_five_percent/configs/growth_rule.json",
                "playground/214_growth_rule_longer_motion/configs/longer_motion.json"]:
        path = IDEA.parents[1] / rel
        text = path.read_text(encoding="utf-8")
        earlier += [int(tok) for tok in __import__("re").findall(r"\b(\d{8,})\b", text) if int(tok) >= 20000000]
    assert not (set(mine) & set(earlier)), "a new seed appears in an earlier config"
    assert not (set(cfg["mesh_sources"]["held_fresh_merge_seeds"]) & set(cfg["mesh_sources"]["held_spare_merge_seeds"]))


def test_held_and_quick_path_ids_are_outside_idea_217():
    cfg = json.loads((IDEA / "configs" / "cautious_picker.json").read_text(encoding="utf-8"))
    held = set(range(cfg["splits"]["held"]["path_ids"][0], cfg["splits"]["held"]["path_ids"][1] + 1))
    used_217 = set(range(124, 146))
    assert not (held & used_217)
    quick = set(cfg["quick"]["path_ids"]["held"])
    assert not (quick & (held | used_217))


def test_stage_limits_are_twice_the_estimates():
    cfg = json.loads((IDEA / "configs" / "cautious_picker.json").read_text(encoding="utf-8"))
    assert CC.stage_limit_problems(cfg["stage_limits"]) == []


def test_gate_text_has_the_quantifier_phrase_verbatim():
    cfg = json.loads((IDEA / "configs" / "cautious_picker.json").read_text(encoding="utf-8"))
    assert cfg["gate_quantifier_phrase"] in cfg["gate_text"]
    assert cfg["gate_quantifier_phrase"] == "for every run"
    assert "owner" in cfg["gate_text"] and "Idea 221 gate C" in cfg["gate_text"]


def test_candidate_thresholds_and_settings_are_listed():
    cfg = json.loads((IDEA / "configs" / "cautious_picker.json").read_text(encoding="utf-8"))
    for cid, e in cfg["candidates"]["settings"].items():
        assert 7 <= len(e["taus"]) <= 9, cid  # idea 217 recorded 7 (mlp 9, one gbt 8)
        assert e["target"] == "ratio", cid
        assert all(math.isfinite(t) for t in e["taus"]), cid
        assert "gnn" not in cid


# -- thresholds, arm rows, family choice (added with the finished flow) ---------------------------------------------------

def test_extra_thresholds_lower_are_between_the_neighbours_of_the_anchor():
    taus = [0.01, 0.15, 0.4054651, 0.64, 0.84]
    out = CC.extra_thresholds(taus, anchor=0.4054651, count=4, direction="lower")
    assert len(out) == 4 and out == sorted(out)
    assert all(0.15 < v < 0.4054651 for v in out)
    gaps = np.diff([0.15] + out + [0.4054651])
    assert np.allclose(gaps, gaps[0])                      # evenly spaced
    assert not set(out) & set(taus)                        # never a repeat of a recorded value


def test_extra_thresholds_lower_means_more_rebuilds_direction():
    taus = [0.1, 0.4, 0.8]
    lower = CC.extra_thresholds(taus, anchor=0.4, count=4, direction="lower")
    higher = CC.extra_thresholds(taus, anchor=0.4, count=4, direction="higher")
    assert max(lower) <= 0.4 and min(higher) >= 0.4        # a lower threshold rebuilds more (score > tau)


def test_extra_thresholds_without_a_value_below_start_at_zero():
    out = CC.extra_thresholds([0.4, 0.8], anchor=0.4, count=4, direction="lower")
    assert len(out) == 4 and all(0.0 < v < 0.4 for v in out)


def test_extra_thresholds_cover_the_widest_gap_when_the_anchor_gap_is_small():
    taus = [0.074, 0.354, 0.4054651, 0.64]
    out = CC.extra_thresholds(taus, anchor=0.4054651, count=4, direction="lower")
    assert len(out) == 4 and out == sorted(out)
    assert all(0.074 < v < 0.354 for v in out)
    assert np.allclose(np.diff([0.074] + out + [0.354]), (0.354 - 0.074) / 5)


def test_nearest_value_picks_the_closest_recorded_threshold():
    assert CC.nearest_value([0.074, 0.354, 0.64], 0.4054651) == 0.354
    assert CC.nearest_value([0.25, 0.75], 0.5) == 0.25        # a tie takes the lower one


def test_extra_thresholds_rejects_a_bad_direction():
    try:
        CC.extra_thresholds([0.4], 0.4, 4, "sideways")
    except ValueError:
        return
    raise AssertionError("a bad direction was accepted")


def test_candidate_thresholds_are_recorded_plus_four_distinct_sorted():
    taus = [0.0008, 0.0009, 0.0347, 0.2227, 0.4054651, 0.5563, 0.8434]
    out = CC.candidate_thresholds(taus, 0.4054651, 4, "lower")
    assert len(out) == 11 and out == sorted(out) and len(set(out)) == 11
    assert set(taus) <= set(out)


def test_quick_pair_has_two_values():
    assert len(CC.quick_pair(list(np.linspace(0.1, 0.9, 11)))) == 2
    assert CC.quick_pair([0.3]) == [0.3]


def _model(tree, avoided=0.30, cost=1.0, usable=True):
    meshes = ["m1", "m2", "m3"]
    return {"tree": dict(zip(meshes, tree)), "avoided": dict(zip(meshes, [avoided] * 3)), "cost_us": cost, "usable": usable}


def test_arm_row_single_needs_every_seed_and_uses_the_worst_for_saving():
    good = _model([0.1, 0.2, 0.3], avoided=0.40, cost=1.0)
    slow = _model([0.0, 0.1, 0.2], avoided=0.30, cost=1.4)
    row = CC.arm_row("single::x::0", {"1337": good, "2024": slow, "7": good}, 6.16, 20.4)
    assert row["eligible"] is True
    assert abs(row["avoided"] - 0.30) < 1e-12 and abs(row["cost_us"] - 1.4) < 1e-12
    assert abs(row["net_saving"] - (0.30 * 6.16 - 1.4) / 20.4) < 1e-12
    worse = _model([0.0, 0.1, 1.9])                          # worst mesh 1.9 above 1.5
    assert CC.arm_row("single::x::0", {"1337": good, "2024": worse, "7": good}, 6.16, 20.4)["eligible"] is False


def test_arm_row_unusable_model_is_not_eligible_and_vote_is_one_model():
    bad = _model([0.0, 0.0, 0.0], usable=False)
    assert CC.arm_row("v", {"vote": bad}, 6.16, 20.4)["eligible"] is False
    ok = CC.arm_row("v", {"vote": _model([0.0, 0.0, 0.0])}, 6.16, 20.4)
    assert ok["eligible"] is True and ok["tree_max_mesh_pct"] == 0.0


def test_arm_row_empty_is_not_eligible():
    assert CC.arm_row("e", {}, 6.16, 20.4)["eligible"] is False


def test_arm_row_accepts_idea_217_saving_function():
    fn = lambda share, rebuild, frame, infer: 123.0           # noqa: E731
    assert CC.arm_row("a", {"vote": _model([0.0, 0.0, 0.0])}, 6.16, 20.4, saving_fn=fn)["net_saving"] == 123.0


def test_pick_with_vote_and_single_arms_competing():
    seeds_ok = _model([0.0, 0.1, 0.2], avoided=0.35, cost=0.9)
    single = CC.arm_row("single::rf::5", {"1337": seeds_ok, "2024": seeds_ok, "7": seeds_ok}, 6.16, 20.4)
    vote = CC.arm_row("vote::rf::5", {"vote": _model([0.0, 0.1, 0.2], avoided=0.37, cost=1.9)}, 6.16, 20.4)
    single_fail = CC.arm_row("single::gbt::2", {"1337": seeds_ok, "2024": _model([0.9, 0.9, 0.9], avoided=0.6), "7": seeds_ok},
                             6.16, 20.4)
    rows = [single, vote, single_fail]
    assert not single_fail["eligible"]
    out = CC.pick_gated(rows)
    # single: (0.35 * 6.16 - 0.9) / 20.4 = 0.0616; vote: (0.37 * 6.16 - 1.9) / 20.4 = 0.0192 -> the single arm wins
    assert out["gated"] == "single::rf::5" and out["go"] is True
    only_vote = CC.pick_gated([vote, single_fail])
    assert only_vote["go"] is False and only_vote["reason"] == "predicted net saving under the go rule"


def test_best_by_family_skips_the_gated_family_and_the_not_eligible():
    rows = [{"arm": "a", "family": "rf", "eligible": True, "net_saving": 0.05},
            {"arm": "b", "family": "gbt", "eligible": True, "net_saving": 0.04},
            {"arm": "c", "family": "gbt", "eligible": True, "net_saving": 0.06},
            {"arm": "d", "family": "mlp", "eligible": False, "net_saving": 0.20}]
    out = CC.best_by_family(rows, skip="rf")
    assert set(out) == {"gbt"} and out["gbt"]["arm"] == "c"
    assert set(CC.best_by_family(rows)) == {"rf", "gbt"}


def test_config_extra_thresholds_and_paths():
    cfg = json.loads((IDEA / "configs" / "cautious_picker.json").read_text(encoding="utf-8"))
    ex = cfg["candidates"]["extra_thresholds"]
    assert ex["count"] == 4 and ex["direction"] == "lower"
    assert "validation" not in cfg["quick"]["path_ids"]
    for cid, e in cfg["candidates"]["settings"].items():
        for path in e["seed_files"].values():
            assert "08_second_round/08_second_round" not in path, cid
            assert path.startswith("playground/_output/217_drift_node_picker/full/08_second_round/round2/")
    assert cfg["aa_ratio_max"] == 0.015 and cfg["aa_half_width_max"] == 0.015
    assert all(v["timeout_s"] >= 2 * 60 * v["estimate_min"] - 1e-9 for v in cfg["stage_limits"].values())
