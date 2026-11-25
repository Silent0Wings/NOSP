"""Idea 181 step 1: the arithmetic of the ceiling check, on rows written by hand."""
import pytest

import ceiling_math as cm


def row(view, n, arm, order, box, tri, rays=100, wrong=0, covered=50, border=10.0, visible=40, missing=0):
    return {"view": str(view), "n": str(n), "arm": arm, "order": order, "box": str(box), "tri": str(tri),
            "box_in": str(box // 2), "tri_in": str(tri), "rays": str(rays), "rays_in": "60", "covered": str(covered),
            "wrong": str(wrong), "border_deg": str(border), "visible_tris": str(visible), "missing_tris": str(missing)}


def test_missing_triangles_and_border_split():
    sel = cm.select([row(0, 26, "ot", "stored", 1, 1, wrong=4, covered=400, border=1.0, visible=100, missing=3),
                     row(1, 26, "ot", "stored", 1, 1, wrong=0, covered=600, border=2.9, visible=100, missing=0),
                     row(2, 26, "ot", "stored", 1, 1, wrong=1, covered=1000, border=3.0, visible=200, missing=1)], 26, "ot", "stored")
    m = cm.missing_triangles(sel)
    assert (m["missing"], m["visible"], m["views_with_missing"], m["worst_view"], m["worst_view_missing"]) == (4, 400, 2, 0, 3)
    assert m["share_pct"] == pytest.approx(1.0)
    b = cm.wrong_by_border(sel, 3.0)
    assert b["near_border"]["views"] == 2 and b["near_border"]["share_pct"] == pytest.approx(0.4)
    assert b["inside"]["views"] == 1 and b["inside"]["share_pct"] == pytest.approx(0.1)


def baseline_rows():
    rows = []
    for v in range(4):
        rows.append(row(v, 0, "b1_bins8", "nearest", 1100, 110))
        rows.append(row(v, 0, "b1_bins32", "nearest", 1040, 100))
        rows.append(row(v, 0, "b2", "nearest", 1000, 100))
    return rows


def test_baseline_is_the_lowest_sum():
    rows = baseline_rows()
    assert cm.pick_baseline(rows) == "b2"
    for r in rows:
        if r["arm"] == "b1_bins8":
            r["box"] = "900"
    assert cm.pick_baseline(rows) == "b1_bins8"


def test_baseline_needs_every_arm():
    with pytest.raises(ValueError):
        cm.pick_baseline([r for r in baseline_rows() if r["arm"] != "b2"])


def test_ratio_is_per_view_and_split_by_kind():
    rows = baseline_rows()
    for v, (box, tri) in enumerate([(900, 100), (1000, 50), (1100, 100), (800, 80)]):
        rows.append(row(v, 26, "ot", "stored", box, tri))
    base = cm.select(rows, 0, "b2", "nearest")
    stats = cm.ratio_stats(cm.select(rows, 26, "ot", "stored"), base)
    totals = sorted([1000 / 1100, 1050 / 1100, 1200 / 1100, 880 / 1100])
    assert stats["views"] == 4
    assert stats["total"]["min"] == pytest.approx(totals[0])
    assert stats["total"]["max"] == pytest.approx(totals[-1])
    assert stats["total"]["median"] == pytest.approx((totals[1] + totals[2]) / 2)
    assert stats["box"]["median"] == pytest.approx(0.95)
    assert stats["tri"]["min"] == pytest.approx(0.5)
    assert cm.gain_pct(stats["total"]["min"]) == pytest.approx(20.0)


def test_ratio_refuses_unpaired_views():
    rows = baseline_rows() + [row(0, 26, "ot", "stored", 900, 90)]
    with pytest.raises(ValueError):
        cm.ratio_stats(cm.select(rows, 26, "ot", "stored"), cm.select(rows, 0, "b2", "nearest"))


def test_select_refuses_a_repeated_view():
    with pytest.raises(ValueError):
        cm.select([row(0, 6, "ot", "stored", 1, 1), row(0, 6, "ot", "stored", 1, 1)], 6, "ot", "stored")


def test_per_ray_counts():
    sel = cm.select([row(0, 0, "b2", "nearest", 1000, 100, rays=100), row(1, 0, "b2", "nearest", 600, 40, rays=100)], 0, "b2", "nearest")
    pr = cm.per_ray(sel)
    assert pr["box"]["median"] == pytest.approx(8.0)
    assert pr["tri"]["max"] == pytest.approx(1.0)


def test_percentile_interpolates():
    assert cm.percentile([1.0, 2.0, 3.0, 4.0, 5.0], 0.5) == 3.0
    assert cm.percentile([1.0, 2.0], 0.25) == pytest.approx(1.25)
    assert cm.percentile([7.0], 0.95) == 7.0


def test_wrong_pixels_pooled_and_worst_view():
    sel = cm.select([row(0, 26, "ot", "stored", 1, 1, wrong=0, covered=1000),
                     row(1, 26, "ot", "stored", 1, 1, wrong=5, covered=500),
                     row(2, 26, "ot", "stored", 1, 1, wrong=2, covered=500)], 26, "ot", "stored")
    w = cm.wrong_pixels(sel)
    assert w["wrong"] == 7 and w["covered"] == 2000
    assert w["share_pct"] == pytest.approx(0.35)
    assert w["worst_view"] == 1 and w["worst_view_share_pct"] == pytest.approx(1.0)
    assert w["views_with_wrong"] == 2


def region_row(n, region, arm, nodes, ids, kept, seen=None, cut=0):
    return {"n": str(n), "region": str(region), "arm": arm, "nodes": str(nodes), "ids": str(ids), "cut_entries": str(cut),
            "depth": "12", "build_ms": "10.0", "kept": str(kept), "seen": str(kept if seen is None else seen),
            "ring_added": "4", "dist_diff_share": "0.10"}


def test_memory_counts_every_tree_of_the_arm_only():
    rows = [region_row(6, r, "ot", 100 + r, 60, 50) for r in range(6)] + [region_row(6, 0, "whole_dir", 999, 999, 50)]
    m = cm.memory(rows, 6, "ot")
    assert m["trees"] == 6
    assert m["nodes_total"] == sum(100 + r for r in range(6))
    assert m["bytes"] == m["nodes_total"] * 32 + 6 * 60 * 4
    assert m["nodes_per_tree_min"] == 100 and m["nodes_per_tree_max"] == 105
    assert m["build_ms_total"] == pytest.approx(60.0)
    with pytest.raises(ValueError):
        cm.memory(rows, 14, "ot")


def test_seen_share_counts_each_region_once():
    rows = []
    for r in range(4):
        for arm in ("ot", "seen_plain", "whole_dir"):
            rows.append(region_row(6, r, arm, 10, 10, 500 + 100 * r))
    s = cm.seen_stats(rows, 6, 1000)
    assert s["regions"] == 4
    assert s["kept_share_pct"]["min"] == pytest.approx(50.0) and s["kept_share_pct"]["max"] == pytest.approx(80.0)
    assert s["near_far_differ_pct"]["median"] == pytest.approx(10.0)


def arms(stored, nearest):
    return {"ot/stored": {"total": {"median": stored}}, "ot/nearest": {"total": {"median": nearest}}}


def test_ceiling_is_the_better_child_order():
    assert cm.ceiling_pct(arms(1.04, 0.97)) == pytest.approx(3.0)
    assert cm.ceiling_pct(arms(0.90, 0.97)) == pytest.approx(10.0)
    assert cm.ceiling_pct(arms(1.04, 1.01)) == pytest.approx(-1.0)


def test_early_stop_needs_every_mesh_under_the_line():
    assert cm.early_stop({"bunny": 3.0, "dragon_res4": 4.9}, 5.0) is True
    assert cm.early_stop({"bunny": 3.0, "dragon_res4": 5.0}, 5.0) is False
    assert cm.early_stop({"bunny": 7.0, "dragon_res4": 1.0}, 5.0) is False
    with pytest.raises(ValueError):
        cm.early_stop({}, 5.0)


def test_smallest_n_within_one_point_of_the_best():
    assert cm.smallest_n_within({6: 0.1, 14: 2.0, 26: 3.2, 62: 4.0}) == 26
    assert cm.smallest_n_within({6: 3.5, 14: 2.0, 26: 3.2, 62: 4.0}) == 6
    assert cm.smallest_n_within({6: -2.0, 14: -1.5}) == 6
