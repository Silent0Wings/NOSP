"""Idea 224 - pure tests of the pick rule, the arm list, the arm spec strings and the gate legs (no GPU, no tool, no random)."""
import math
import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import guard_core as GC  # noqa: E402


def _per_seed(mesh_pct=0.0, path_pct=0.0, n_mesh=4, n_path=6):
    def one():
        return {"mesh": {f"M{i}": mesh_pct for i in range(n_mesh)}, "path": {f"M0/{j}": path_pct for j in range(n_path)}}
    return {"1337": one(), "2024": one(), "7": one()}


# -- the grid and the arm strings ---------------------------------------------------------------------------------------------

def test_grid_is_nine_settings_with_three_retries():
    s = GC.settings()
    assert len(s) == 9 and all(r == 3 for _, _, r in s)
    assert {m for m, _, _ in s} == {0.10, 0.25, 0.50} and {k for _, k, _ in s} == {4, 16, 32}


def test_net_suffix_strings():
    assert GC.net_suffix(0.25, 16, 3) == ":net=0.25,16,3"
    assert GC.with_net("mlp:C:/models/seed7.bin:0.4055", 0.25, 16, 3) == "mlp:C:/models/seed7.bin:0.4055:net=0.25,16,3"
    assert GC.with_net("growth:2.5", 0.1, 4, 3) == "growth:2.5:net=0.1,4,3"
    assert GC.setting_name(0.5, 32, 3) == "M0.5_K32_R3"


def test_suffix_round_trips_and_is_checked_like_the_tool():
    assert GC.parse_net_suffix("mlp:f.bin:0.4:net=0.5,32,3") == (0.5, 32, 3)
    assert GC.parse_net_suffix("growth:2.5") is None
    for bad in ("growth:2.5:net=0.5,32", "growth:2.5:net=-1,4,3", "growth:2.5:net=0.5,0,3", "growth:2.5:net=0.5,4,0"):
        with pytest.raises(ValueError):
            GC.parse_net_suffix(bad)


def test_net_is_refused_on_other_arms_and_twice():
    for spec in ("baseline", "replay:x.bin", "oracle:1.5", "interval:4"):
        with pytest.raises(ValueError):
            GC.with_net(spec, 0.25, 16, 3)
    with pytest.raises(ValueError):
        GC.with_net("growth:2.5:net=0.25,16,3", 0.25, 16, 3)


# -- the pick rule -------------------------------------------------------------------------------------------------------------

def test_a_setting_inside_every_limit_is_eligible():
    assert GC.setting_eligible(_per_seed(0.4, 9.9))


def test_the_median_and_the_worst_mesh_limits():
    assert GC.setting_eligible(_per_seed(0.0, 0.0))
    assert not GC.setting_eligible(_per_seed(0.6, 0.0))
    worst_mesh = _per_seed(0.0, 0.0)
    worst_mesh["7"]["mesh"]["M3"] = 1.6   # median stays 0, one mesh over 1.5
    assert not GC.setting_eligible(worst_mesh)


def test_the_path_guard_catches_a_single_bad_path():
    s = _per_seed(0.0, 0.0)
    s["2024"]["path"]["M0/3"] = 10.5      # per mesh the tree is fine; one path is 10.5 % worse than the growth rule's
    assert not GC.setting_eligible(s)
    s["2024"]["path"]["M0/3"] = 10.0
    assert GC.setting_eligible(s)


def test_every_seed_must_pass_and_nan_or_missing_fails():
    s = _per_seed()
    s["1337"]["path"]["M0/0"] = float("nan")
    assert not GC.setting_eligible(s)
    assert not GC.setting_eligible({})
    assert not GC.tree_ok({}, {"a": 1.0})
    assert not GC.tree_ok({"a": 1.0}, {})


def _rows(*items):
    return [{"margin": m, "gap": k, "retries": 3, "eligible": e, "net_saving": s} for m, k, e, s in items]


def test_pick_is_outside_the_band_the_larger_saving_among_the_eligible():
    rows = _rows((0.10, 4, True, 0.05), (0.25, 16, True, 0.08), (0.50, 32, False, 0.20))
    pick = GC.pick_setting(rows)
    assert pick["go"] and pick["picked"] == {"margin": 0.25, "gap": 16, "retries": 3}


def test_within_half_a_point_the_most_protective_wins_smallest_margin_then_largest_gap():
    rows = _rows((0.10, 32, True, 0.070), (0.25, 4, True, 0.074), (0.10, 4, True, 0.072), (0.50, 32, True, 0.075))
    assert GC.pick_setting(rows)["picked"] == {"margin": 0.10, "gap": 32, "retries": 3}
    rows = _rows((0.50, 4, True, 0.07), (0.25, 32, True, 0.07), (0.25, 16, True, 0.07))
    assert GC.pick_setting(rows)["picked"] == {"margin": 0.25, "gap": 32, "retries": 3}
    rows = _rows((0.10, 32, True, 0.064), (0.50, 4, True, 0.070))          # 0.6 points apart: outside the band
    assert GC.pick_setting(rows)["picked"]["margin"] == 0.50


def test_a_best_saving_under_three_percent_is_a_no_go():
    pick = GC.pick_setting(_rows((0.10, 4, True, 0.029), (0.25, 16, True, 0.01)))
    assert pick["go"] is False and pick["picked"] is None and "under" in pick["reason"]
    assert GC.pick_setting(_rows((0.10, 4, True, 0.03)))["go"] is True


def test_none_eligible_is_a_no_go_and_a_nan_saving_is_skipped():
    pick = GC.pick_setting(_rows((0.1, 4, False, 0.1), (0.25, 4, False, 0.2)))
    assert pick == {"picked": None, "go": False, "reason": "none eligible"}
    pick = GC.pick_setting(_rows((0.1, 4, True, float("nan")), (0.25, 4, True, 0.05)))
    assert pick["picked"]["margin"] == 0.25
    assert GC.pick_setting([])["go"] is False


def test_worst_path_ratio():
    assert GC.worst_path_ratio([110.0, 100.0], [100.0, 100.0]) == pytest.approx(10.0)
    assert math.isnan(GC.worst_path_ratio([1.0], [0.0]))
    assert math.isnan(GC.worst_path_ratio([], []))


def test_path_overlap_check():
    earlier = {"217": [(104, 145)], "221": [(146, 161)]}
    assert GC.path_overlap_problems(list(range(162, 178)), earlier) == []
    assert GC.path_overlap_problems([161, 162], earlier)


# -- the arm list ---------------------------------------------------------------------------------------------------------------

def _groups():
    files = {"1337": "m/seed1337.bin", "2024": "m/seed2024.bin", "7": "m/seed7.bin"}
    return GC.timed_arm_specs(files, 0.4054651081081644, "m/rf/seed2024.bin", 0.6405165469845182, (0.25, 16, 3))


def test_arm_list_has_the_gated_and_the_reported_arms_and_no_graph_network():
    g = _groups()
    assert list(g["plain"]) == ["baseline", "baseline_twin", "growth"] and g["plain"]["growth"] == "growth:2.5"
    assert list(g["gated"]) == ["picker_s1337", "picker_s2024", "picker_s7"]
    assert set(g["reported"]) == {"nonet_s1337", "nonet_s2024", "nonet_s7", "ref217_net", "growth_net"}
    every = [s for grp in g.values() for s in grp.values()]
    assert not any(s.startswith("gnn:") for s in every)


def test_the_net_is_on_the_gated_arms_and_off_on_the_no_net_arms():
    g = _groups()
    assert all(s.endswith(":net=0.25,16,3") and s.startswith("mlp:") for s in g["gated"].values())
    assert not any(":net=" in s for s in g["plain"].values())
    assert not any(":net=" in s for n, s in g["reported"].items() if n.startswith("nonet_"))
    assert g["reported"]["growth_net"] == "growth:2.5:net=0.25,16,3"
    assert g["reported"]["ref217_net"].startswith("rf:") and g["reported"]["ref217_net"].endswith(":net=0.25,16,3")
    assert g["gated"]["picker_s7"].split(":net=")[0] == g["reported"]["nonet_s7"]   # the same model, with and without the net


# -- the gate -------------------------------------------------------------------------------------------------------------------

def _stats(**kw):
    s = {"time_vs_growth_med": 0.92, "time_vs_growth_hi": 0.95, "time_vs_engine_med": 0.8, "tree_vs_growth_med_pct": -1.0,
         "tree_vs_growth_max_mesh_pct": 2.0, "aa_ratio": 1.0, "aa_half_width": 0.01}
    s.update(kw)
    return s


def test_gate_legs_are_idea_221s_four():
    assert GC.GATE_CRITERIA == ("faster_than_growth", "below_engine_time", "tree_within_tolerance", "aa_control_ok")
    assert all(v == 1.0 for v in GC.gate_legs(_stats()).values())
    assert GC.gate_legs(_stats(time_vs_growth_hi=1.01))["faster_than_growth"] == 0.0
    assert GC.gate_legs(_stats(time_vs_engine_med=1.0))["below_engine_time"] == 0.0
    assert GC.gate_legs(_stats(tree_vs_growth_max_mesh_pct=3.1))["tree_within_tolerance"] == 0.0
    assert GC.gate_legs(_stats(tree_vs_growth_med_pct=1.1))["tree_within_tolerance"] == 0.0
    assert GC.gate_legs(_stats(aa_ratio=1.02))["aa_control_ok"] == 0.0
    assert GC.gate_legs(_stats(aa_half_width=float("nan")))["aa_control_ok"] == 0.0
