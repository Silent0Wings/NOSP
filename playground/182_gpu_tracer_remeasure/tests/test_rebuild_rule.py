"""The rebuild recipes and the parity rule, on made-up numbers (no winner file is read here)."""
from __future__ import annotations

import pytest

import rebuild_rule as R


def test_pick_views_keeps_all_or_spreads_evenly():
    assert R.pick_views([5, 1, 3, 3], 10) == [1, 3, 5]
    got = R.pick_views(range(100), 4)
    assert got == [0, 25, 50, 75]
    assert R.pick_views(range(7), 0) == list(range(7))


def test_cell_plane_is_axis_times_51_plus_step():
    assert R.cell_plane(73) == (1, "0.439999998")      # winner 56's best constant plane: axis 1, t = float32(22) / float32(50)
    assert R.cell_plane(0) == (0, "0") and R.cell_plane(152) == (2, "1")
    with pytest.raises(ValueError):
        R.cell_plane(153)


def test_root75_gives_four_arms_per_view_and_one_joined_tree_per_distinct_pick():
    trees, arms = R.root75([10, 11, 12], [85, 3, 85])
    assert [t[0] for t in trees] == ["sah", "sah_b", "plain", "j3", "j85"]
    assert trees[1] == ("sah_b", "copy", "sah")                       # the A/A control is a separate copy
    assert trees[3] == ("j3", "joined", "3", "4", "16")
    assert [a for a in arms if a[0] == 11] == [(11, "sah", "sah", ""), (11, "sah_b", "sah_b", ""), (11, "plain", "plain", ""),
                                               (11, "pick", "j3", "plain")]   # a rejected plane is traced as plain bvh-index
    assert [a[0] for a in arms[::4]] == [11, 10, 12]                 # sorted by pick, so a tree serves a run of views
    with pytest.raises(ValueError):
        R.root75([1], [153])


def test_cls62_maps_candidates_to_root_split_trees_with_the_default_sah_as_fallback():
    rows = [(7, "classifier", 133), (7, "sah", -1), (7, "constant", 73), (9, "classifier", 73), (9, "sah", -1), (9, "constant", 73),
            (11, "classifier", 5), (11, "sah", -1), (11, "constant", 73)]
    trees, arms = R.cls62(rows, [7, 9])
    assert [t[0] for t in trees] == ["sah", "sah_b", "c73", "c133"]
    assert ("c133", "rootsplit", "2", "0.620000005") in trees
    assert (7, "classifier", "c133", "sah") in arms and (9, "constant", "c73", "sah") in arms
    assert not any(a[0] == 11 for a in arms)
    with pytest.raises(ValueError):
        R.cls62([(1, "classifier", 3), (1, "sah", 4), (1, "constant", 73)], [1])


def test_planes_text_keeps_the_records_text_and_refuses_orphans():
    assert R.planes_text([(2, 2, "0.549323559"), (0, 1, "0.439999998"), (1, 0, "0.515630245")]) == \
        "0:1:0.439999998;1:0:0.515630245;2:2:0.549323559"
    with pytest.raises(ValueError):
        R.planes_text([(0, 1, "0.5"), (3, 0, "0.5")])      # node 3 sits under absent node 1
    with pytest.raises(ValueError):
        R.planes_text([(0, 1, "0.5"), (0, 2, "0.5")])


def test_hyb61_builds_one_tree_per_view_and_arm():
    pred = {"h1": {4: [(0, 1, "0.44")], 5: [(0, 1, "0.44"), (1, 0, "0.5")]}, "heuristic": {4: [(0, 0, "0.5")], 5: [(0, 2, "0.5")]}}
    trees, arms = R.hyb61(pred, [4, 5])
    assert ("h1_v5", "planes", "5", "0:1:0.44;1:0:0.5") in trees
    assert [a[1] for a in arms if a[0] == 4] == ["sah", "sah_b", "h1", "heuristic"]
    assert (5, "heuristic", "heuristic_v5", "sah") in arms
    with pytest.raises(ValueError):
        R.hyb61(pred, [4, 6])


def test_struct14_and_check_case_recipes():
    trees, arms = R.struct14([3, 1])
    assert trees == [("sah", "sah", "8", "12", "16"), ("sah_b", "copy", "sah"), ("bvh_index", "plain", "8", "12", "16"), ("tinybvh", "tiny")]
    assert [a[0] for a in arms] == [1] * 4 + [3] * 4
    trees, arms = R.check_case([0, 9])
    assert [t[1] for t in trees] == ["sah", "plain", "joined"] and len(arms) == 6


def test_write_unit_refuses_unknown_trees(tmp_path):
    tp, ap = R.write_unit(tmp_path, [("sah", "sah", "4", "48", "16")], [(0, "sah", "sah", "")])
    assert tp.read_text().splitlines() == ["id,kind,args", "sah,sah,4,48,16"]
    assert ap.read_text().splitlines() == ["view,arm,tree,fallback", "0,sah,sah,"]
    with pytest.raises(ValueError):
        R.write_unit(tmp_path, [("sah", "sah", "4", "48", "16")], [(0, "pick", "j3", "")])
    with pytest.raises(ValueError):
        R.write_unit(tmp_path, [("a", "tiny"), ("a", "tiny")], [])


def _row(view, arm, box, tri, jitter=0, layout="n32"):
    return {"view": str(view), "arm": arm, "jitter": str(jitter), "layout": layout, "cpu_box": str(box), "cpu_tri": str(tri),
            "cpu_composite": repr(1.0 * box + 1.2 * tri)}


def test_parity_counts_must_be_exact_and_costs_within_the_tolerance():
    rows = [_row(1, "sah", 100, 10), _row(1, "pick", 90, 10), _row(2, "sah", 200, 20), _row(2, "pick", 180, 21),
            _row(1, "sah", 999, 999, layout="n64")]   # other layouts never judge parity
    targets = {(1, "sah", 0): ("counts", (100, 10)), (2, "sah", 0): ("counts", (200, 20)),
               (1, "pick", 0): ("cost", 102.0), (2, "pick", 0): ("cost", 205.2 * (1 + 5e-7))}
    par = R.parity(rows, targets, 1e-6)
    assert par["sah"]["ok"] and par["sah"]["rows"] == 2
    assert par["pick"]["ok"] and 0 < par["pick"]["worst_rel"] < 1e-6
    targets[(2, "sah", 0)] = ("counts", (200, 21))
    targets[(2, "pick", 0)] = ("cost", 205.2 * 1.001)
    par = R.parity(rows, targets, 1e-6)
    assert not par["sah"]["ok"] and par["sah"]["bad"] == 1 and "view 2" in par["sah"]["example"]
    assert not par["pick"]["ok"] and par["pick"]["worst_rel"] > 9e-4


def test_parity_a_recorded_view_without_a_row_fails_the_arm_and_dropped_arms_are_not_timed():
    par = R.parity([_row(1, "sah", 100, 10)], {(1, "sah", 0): ("counts", (100, 10)), (2, "sah", 0): ("counts", (1, 1)),
                                               (1, "h1", 0): ("cost", 5.0)}, 1e-6)
    assert not par["sah"]["ok"] and par["sah"]["missing"] == 1
    assert not par["h1"]["ok"] and par["h1"]["rows"] == 0
    arms = [(1, "sah", "sah", ""), (1, "h1", "h1_v1", "sah"), (1, "h0", "h0_v1", "sah")]
    assert R.drop_arms(arms, ["h1"]) == [(1, "sah", "sah", ""), (1, "h0", "h0_v1", "sah")]


def test_the_winners_that_cannot_be_rebuilt_say_why():
    assert "not a traversal" in R.NOT_FEASIBLE["09"] and "winner 47's heuristic arm" in R.NOT_FEASIBLE["09"]
    assert set(R.NOT_FEASIBLE) == {"09", "59", "14_oracle", "14_other"}
