"""
Idea 83: the library's pure rules, its gate and its fixed config. No binaries are run.
Run: pytest playground/83_root_bvh_tree_library/tests
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import library_core as L  # noqa: E402
import run_flow as F  # noqa: E402
from gate_spec import phrase_quantifier_class, spec_consistency_errors  # type: ignore # noqa: E402

PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_root_bvh_tree_library.md"
INF = float("inf")


# -- the gate and the config ---------------------------------------------------------------------------------------

def test_gate_text_is_the_plans_sentence():
    if not PLAN.is_file():
        pytest.skip("plan file not in this checkout")
    assert F.GATE in PLAN.read_text(encoding="utf-8").splitlines()


def test_spec_is_consistent_and_names_the_unit():
    s = F.GATE_SPEC
    assert s.quantifier == "every" and s.unit == "mesh" and s.min_units == 4 and s.model_scored is False
    assert F.GATE.startswith(s.quantifier_phrase)
    assert phrase_quantifier_class(s.quantifier_phrase) == "every"
    assert spec_consistency_errors(s.to_dict(), F.GATE) == []
    assert [(c.metric, c.op, c.threshold) for c in s.criteria] == [
        ("ratio_vs_sah", "<", 1.0), ("ci_upper_vs_sah", "<", 1.0), ("ratio_vs_plain", "<", 1.0), ("ci_upper_vs_plain", "<", 1.0)]


def test_gated_meshes_are_idea_80s_four_and_the_rest_are_reported():
    assert F.GATED == ("bunny", "dragon_res4", "dragon_res3", "crytek_sponza")
    roles = {m: e["role"] for m, e in F.CFG["meshes"].items()}
    assert len(roles) == 30 and [m for m, r in roles.items() if r == "gated"] == list(F.GATED)
    assert sum(r == "reported" for r in roles.values()) == 26


def test_recipe_is_idea_80s_with_its_own_seed_and_sizes():
    c = F.CFG
    assert (c["warmup"], c["repeats"], c["bucket"], c["bins"], c["cap_views"], c["rays"]) == (20, 50, 4, 16, 216, 64)
    assert (c["aa_half_width_max"], c["aa_ratio_max"]) == (0.005, 0.0025)
    assert c["order_seed"] == 20261114 and F.SIZES == (4, 8, 16) and F.GATED_ARM == "lib8"
    assert F.ARMS == ("pick", "lib4", "lib8", "lib16")


def test_gated_meshes_are_timed_first_and_cheapest_first():
    order = F.ordered_meshes(list(F.CFG["meshes"]))
    assert order[:4] == ["bunny", "dragon_res4", "dragon_res3", "crytek_sponza"]
    rest = [F.CFG["meshes"][m]["triangles"] for m in order[4:]]
    assert rest == sorted(rest)


def test_gate_row_reads_the_gated_arm_only():
    arm = {"ratio_vs_sah": 0.9, "ci_upper_vs_sah": 0.95, "ratio_vs_plain": 0.98, "ci_upper_vs_plain": 0.99}
    other = {k: 2.0 for k in arm}
    row = F.gate_row("bunny", {"arms": {"lib8": arm, "lib4": other, "lib16": other, "pick": other}})
    assert row == {"unit": "bunny", **arm} and F.GATE_SPEC.unit_passes(row)
    assert not F.GATE_SPEC.unit_passes({**row, "ci_upper_vs_plain": 1.0})


# -- the greedy library ----------------------------------------------------------------------------------------------

def _toy():
    # 4 views x 4 planes. Plain costs 10 everywhere. Plane 0 helps views 0 and 1, plane 1 helps view 2 a lot,
    # plane 2 is plane 0 again (a tie), plane 3 never helps.
    priced = np.array([[6.0, 10.0, 6.0, 10.0],
                       [6.0, 10.0, 6.0, 11.0],
                       [10.0, 3.0, 10.0, 12.0],
                       [10.0, 10.0, 10.0, 10.0]])
    return priced, np.full(4, 10.0)


def test_greedy_takes_the_largest_gain_first_and_stops_when_nothing_helps():
    priced, plain = _toy()
    planes, curve = L.greedy_library(priced, plain, [0, 1, 2, 3], 16)
    assert planes == [0, 1]              # 8 saved by plane 0, then 7 by plane 1; plane 2 adds nothing, plane 3 never helps
    assert curve == [40.0, 32.0, 25.0]


def test_greedy_breaks_a_tie_towards_the_lowest_plane_and_respects_max_k():
    priced, plain = _toy()
    assert L.greedy_library(priced, plain, [0, 1], 1)[0] == [0]      # planes 0 and 2 tie on these rows
    assert L.greedy_library(priced, plain, [0, 1, 2, 3], 0) == ([], [40.0])


def test_greedy_reads_fit_rows_only():
    priced, plain = _toy()
    changed = priced.copy()
    changed[2] = [0.0, 0.0, 0.0, 0.0]    # a row outside the fit rows
    assert L.greedy_library(changed, plain, [0, 1, 3], 16) == L.greedy_library(priced, plain, [0, 1, 3], 16)
    assert L.greedy_library(priced, plain, [0, 1, 3], 16)[0] == [0]


def test_greedy_libraries_are_nested():
    grid = np.arange(20, dtype=np.float64).reshape(-1, 1)
    priced = 50.0 + 30.0 * np.cos(grid * np.arange(1, 13)[None, :] * 0.37)   # 20 views x 12 planes, a fixed pattern
    plain = np.full(20, 60.0)
    full, _ = L.greedy_library(priced, plain, range(20), 8)
    assert L.greedy_library(priced, plain, range(20), 4)[0] == full[:4]
    assert len(set(full)) == len(full)


def test_greedy_refuses_a_non_finite_fit_cost():
    priced, plain = _toy()
    priced[0, 0] = INF
    with pytest.raises(ValueError):
        L.greedy_library(priced, plain, [0, 1], 4)


def test_library_matrix_ends_with_plain_and_columns_map_back_to_trees():
    priced, plain = _toy()
    m = L.library_matrix(priced, plain, [1, 0])
    assert m.shape == (4, 3) and np.array_equal(m[:, 0], priced[:, 1]) and np.array_equal(m[:, 2], plain)
    assert L.column_trees([1, 0]).tolist() == [1, 0, L.PLAIN_TREE]
    assert L.library_matrix(priced, plain, []).shape == (4, 1) and L.column_trees([]).tolist() == [L.PLAIN_TREE]


def test_full_pick_on_a_rejected_plane_traces_plain():
    joined = np.array([[5.0, INF], [INF, 7.0]])
    assert L.full_pick_trees(joined, [0, 1, 1], [0, 0, 1]).tolist() == [0, L.PLAIN_TREE, 1]


def test_tree_costs_reads_the_record_and_refuses_a_rejected_plane():
    joined, plain = np.array([[5.0, INF], [INF, 7.0]]), np.array([9.0, 8.0])
    assert L.tree_costs(joined, plain, [0, 1, 1], [0, L.PLAIN_TREE, 1]).tolist() == [5.0, 8.0, 7.0]
    with pytest.raises(ValueError):
        L.tree_costs(joined, plain, [0], [1])
    with pytest.raises(ValueError):
        L.tree_costs(joined, plain, [0], [L.SAH_TREE])


# -- the arms file and its reading -------------------------------------------------------------------------------------

ARM_TREES = {"pick": [7, -1, 7], "lib4": [7, 3, -1], "lib8": [9, 3, -1]}
VIEWS = [10, 11, 12]


def test_arm_rows_time_each_distinct_tree_once_per_view():
    rows = L.arm_rows(VIEWS, ARM_TREES, "pick")
    by_view = {v: [(a, t) for w, a, t in rows if w == v] for v in VIEWS}
    base = [("sah", -2), ("sah_b", -2), ("plain", -1)]
    assert by_view[10] == base + [("p7", 7), ("p9", 9)]
    assert by_view[11] == base + [("p3", 3)]
    assert by_view[12] == base + [("p7", 7)]
    assert [v for v, a, _ in rows if a == "sah"] == [11, 10, 12]     # sorted by the pick's tree, then the view


def test_arm_rows_keep_the_arms_of_one_tree_to_the_two_sah_copies():
    for v in VIEWS:
        trees = [t for w, _, t in L.arm_rows(VIEWS, ARM_TREES, "pick") if w == v]
        assert trees.count(-2) == 2 and all(trees.count(t) == 1 for t in set(trees) if t != -2)


def test_arm_rows_refuse_a_bad_tree_or_a_short_arm():
    with pytest.raises(ValueError):
        L.arm_rows([1], {"pick": [153]}, "pick")
    with pytest.raises(ValueError):
        L.arm_rows([1], {"pick": [-2]}, "pick")
    with pytest.raises(ValueError):
        L.arm_rows([1, 2], {"pick": [0]}, "pick")


def test_a_view_wholly_on_plain_gets_a_spare_plain_row_the_tool_can_order():
    # With only sah, sah_b and plain, idea 80's tool has no legal order from the second round on (audit S0-1).
    all_plain = {"pick": [-1, 4], "lib8": [-1, -1]}
    rows = L.arm_rows([20, 21], all_plain, "pick")
    assert [(a, t) for v, a, t in rows if v == 20] == [("sah", -2), ("sah_b", -2), ("plain", -1), (L.SPARE_ARM, -1)]
    assert [(a, t) for v, a, t in rows if v == 21] == [("sah", -2), ("sah_b", -2), ("plain", -1), ("p4", 4)]
    for v in (20, 21):       # every view has at least four timed arms and no tree more than twice
        trees = [t for w, _, t in rows if w == v]
        assert len(trees) >= 4 and max(trees.count(t) for t in set(trees)) <= 2
    series = L.arm_series(_timed(rows), [20, 21], all_plain, "median_ns")
    assert series["pick"].tolist() == [2002.0, 2107.0] and series["lib8"].tolist() == [2002.0, 2102.0]
    with pytest.raises(ValueError):          # the spare row is expected, so its absence is refused
        L.arm_series([r for r in _timed(rows) if r["arm"] != L.SPARE_ARM], [20, 21], all_plain, "median_ns")


def test_arm_series_refuses_a_row_timed_on_another_tree():
    rows = _timed(L.arm_rows(VIEWS, ARM_TREES, "pick"))
    wrong = [dict(r, tree=8) if r["arm"] == "p7" and r["view"] == 10 else r for r in rows]
    with pytest.raises(ValueError):
        L.arm_series(wrong, VIEWS, ARM_TREES, "median_ns")


def test_every_imported_file_of_another_idea_is_pinned():
    pins = F.CFG["pins"]
    for rel in ("playground/81_root_bvh_time_wider/scripts/sweep_core.py", "playground/80_root_bvh_retime/scripts/run_flow.py",
                "playground/80_root_bvh_retime/configs/timing.json", "playground/78_root_bvh_wider_meshes/configs/wider.json",
                "playground/72_baseline_panel/scripts/baseline_panel.py", "playground/69_classifier_onion_cache/scripts/cache_core.py",
                "playground/76_fair_knn_lookup/scripts/knn_core.py", "build-variants/x80/bin/nosp_x80_timer.exe"):
        assert len(pins[rel]) == 64


def _timed(rows):
    return [{"view": v, "arm": a, "tree": t, "median_ns": 100.0 * v + (t + 3)} for v, a, t in rows]


def test_arm_series_shares_one_time_between_arms_on_the_same_tree():
    series = L.arm_series(_timed(L.arm_rows(VIEWS, ARM_TREES, "pick")), VIEWS, ARM_TREES, "median_ns")
    assert series["plain"].tolist() == [1002.0, 1102.0, 1202.0]
    assert series["pick"].tolist() == [1010.0, 1102.0, 1210.0]       # view 11's pick is plain's own time
    assert series["lib4"].tolist() == [1010.0, 1106.0, 1202.0]       # view 10 shares the pick's tree and its time
    assert series["lib8"].tolist() == [1012.0, 1106.0, 1202.0]
    assert series["sah"].tolist() == series["sah_b"].tolist()        # both rows of this toy carry tree -2's value


def test_arm_series_refuses_missing_extra_or_repeated_rows():
    rows = _timed(L.arm_rows(VIEWS, ARM_TREES, "pick"))
    with pytest.raises(ValueError):
        L.arm_series(rows[:-1], VIEWS, ARM_TREES, "median_ns")
    with pytest.raises(ValueError):
        L.arm_series(rows + [{"view": 10, "arm": "p99", "tree": 99, "median_ns": 1.0}], VIEWS, ARM_TREES, "median_ns")
    with pytest.raises(ValueError):
        L.arm_series(rows + [rows[0]], VIEWS, ARM_TREES, "median_ns")


def test_no_rejected_tree_is_accepted():
    F.check_no_rejected("m", [{"view": 1, "arm": "p3", "rejected": 0}])
    with pytest.raises(Exception):
        F.check_no_rejected("m", [{"view": 1, "arm": "p3", "rejected": 1}])


# -- memory, swap partners, files -----------------------------------------------------------------------------------------

def test_library_bytes_counts_the_planes_and_plain():
    trees = [{"tree": -2, "status": "ok", "bytes": 1000}, {"tree": -1, "status": "ok", "bytes": 100},
             {"tree": 0, "status": "ok", "bytes": 10}, {"tree": 1, "status": "rejected", "bytes": 0},
             {"tree": 2, "status": "ok", "bytes": 30}]
    assert L.library_bytes(trees, [0, 2]) == 140 and L.library_bytes(trees, []) == 100
    with pytest.raises(ValueError):
        L.library_bytes(trees, [1])


def test_swap_partner_is_the_most_picked_other_tree():
    assert L.swap_partners([5, 5, 5, 2, 2, -1], [5, 2, 9]).tolist() == [2, 2, 2, 5, 5, 5]
    assert L.swap_partners([4, 2, 2, 4], [2, 4]).tolist() == [2, 4, 4, 2]          # a tie in counts goes to the lowest id


def test_swap_partner_falls_back_to_the_library_then_plain_then_nothing():
    assert L.swap_partners([5, 5], [5, 2]).tolist() == [2, 2]
    assert L.swap_partners([5, 5], [5]).tolist() == [-1, -1]
    assert L.swap_partners([-1, -1], [3]).tolist() == [3, 3]
    assert L.swap_partners([-1, -1], []) is None


def test_knn_files_round_trip_and_hold_unit_directions(tmp_path):
    data = SimpleNamespace(key_direction=np.array([[2.0, 0.0, 0.0], [0.0, 0.0, 0.5], [1.0, 1.0, 0.0]]),
                           key_log_radius=np.array([0.1, 0.2, 1.0 / 3.0]), shell_id=np.array([0, 1, 2]),
                           sah=np.array([10.0, 20.0, 30.0]))
    matrix = np.array([[1.0, 2.0], [3.0, 4.0], [0.1 + 0.2, 6.0]])
    L.write_knn_fit(tmp_path / "fit.csv", data, [2, 0], matrix)
    lines = (tmp_path / "fit.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "dx,dy,dz,logr,shell,sah,c0,c1" and len(lines) == 3
    first = [float(x) for x in lines[1].split(",")]
    assert np.allclose(first[:3], [1.0 / math.sqrt(2.0), 1.0 / math.sqrt(2.0), 0.0], rtol=0.0, atol=1e-15)
    assert first[3:] == [1.0 / 3.0, 2.0, 30.0, 0.1 + 0.2, 6.0]            # repr round-trips every double
    L.write_knn_query(tmp_path / "query.csv", data, [1])
    assert (tmp_path / "query.csv").read_text(encoding="utf-8").splitlines() == ["view,dx,dy,dz,logr,shell", "1,0.0,0.0,1.0,0.2,1"]
    L.write_swap(tmp_path / "swap.csv", [1, 2], [5, -1], [-1, 5])
    assert (tmp_path / "swap.csv").read_text(encoding="utf-8").splitlines() == ["view,tree,other", "1,5,-1", "2,-1,5"]


def test_frame_file_is_read_and_its_power_is_checked(tmp_path):
    path = tmp_path / "frame.csv"
    path.write_text("# nosp_x83_frame v1\n# knn_ns_per_query=1234.500\n# power_start=1 power_end=1 allow_battery=0\n"
                    "view,tree,other,swap_ns,same_ns,knn_column\n3,5,-1,110.0,100.0,2\n", encoding="utf-8")
    header, rows = L.read_frame(path)
    assert header["knn_ns_per_query"] == "1234.500" and L.frame_header_problems(header) == []
    assert rows == [{"view": 3, "tree": 5, "other": -1, "swap_ns": 110.0, "same_ns": 100.0, "knn_column": 2}]
    assert L.frame_header_problems({"power_start": "0", "power_end": "1"}) != []
    path.write_text("view,tree\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        L.read_frame(path)


def test_payback_rays():
    assert L.payback_rays(1000.0, 100.0, 90.0) == 100.0
    assert L.payback_rays(1000.0, 100.0, 100.0) == INF and L.payback_rays(1000.0, 100.0, 110.0) == INF
    assert L.payback_rays(-5.0, 100.0, 110.0) == 0.0
    assert math.isnan(L.payback_rays(float("nan"), 100.0, 90.0))


def test_frame_figures_come_from_the_measured_times():
    f = F.frame_figures(np.array([110.0, 130.0]), np.array([100.0, 100.0]), 500.0, 100.0, 95.0, 90.0)
    assert f["swap_ns_per_view"] == 20.0 and f["swap_over_same"] == 1.2 and f["same_ns_per_view"] == 100.0
    assert f["payback_rays_vs_sah"] == 52.0 and f["payback_rays_vs_plain"] == 104.0
