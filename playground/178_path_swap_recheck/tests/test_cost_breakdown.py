"""Idea 178: the cost breakdown (where the ms go) and the background-load projection. Pure arithmetic, plus the
report's tables on hand-made numbers and, when it is there, on the recorded quick run (read only, nothing is run)."""
import json
import math

import pytest

import conftest  # noqa: F401
from conftest import IDEA, REPO
import recheck_math as rm
import run_flow

RATE = 1000.0   # cost units per ms


def run(seed, *, whole, single, ray, to, frames=100.0, swap_ms=0.0):
    """One held-out run as recheck_math.held_out returns it. `to` = swaps to tree 0, 1, ..."""
    row = {"seed": float(seed), "lambda": 0.0, "whole": whole, "best_single": single, "ray": ray,
           "oracle": ray + RATE * swap_ms, "swaps": float(sum(to)), "swap_ms": swap_ms, "frames": frames}
    for j in range(rm.MAX_TREES):
        row[f"to_{j}"] = float(to[j]) if j < len(to) else 0.0
    return row


WARM, COLD, GPU = [1.0, 2.0], [3.0, 4.0], [0.5, 0.25]
FREE = [run(1, whole=20000.0, single=22000.0, ray=16000.0, to=[2, 2]),
        run(2, whole=24000.0, single=26000.0, ray=20000.0, to=[1, 3])]
# The priced oracle swaps less and traces more; its swap ms are the warm loads of its own swaps.
PRICED = [run(1, whole=20000.0, single=22000.0, ray=17000.0, to=[1, 0], swap_ms=1.0),
          run(2, whole=24000.0, single=26000.0, ray=21000.0, to=[0, 1], swap_ms=2.0)]


def test_priced_gain_with_the_warm_loads_is_the_oracles_own_gain():
    for baseline in ("whole", "best_single"):
        assert rm.priced_gain_pct(PRICED, WARM, RATE, baseline) == pytest.approx(rm.pooled_gain_pct(PRICED, baseline))
    # ray 38000 + 1000 x (1.0 + 2.0) = 41000 against 44000
    assert rm.priced_gain_pct(PRICED, WARM, RATE, "whole") == pytest.approx(100.0 * (1 - 41000 / 44000))
    assert rm.priced_gain_pct(PRICED, [0.0, 0.0], RATE, "whole") == pytest.approx(100.0 * (1 - 38000 / 44000))
    assert math.isnan(rm.priced_gain_pct([], WARM, RATE, "whole"))


def test_breakdown_of_a_priced_cell_by_hand():
    b = rm.cost_breakdown(free_runs=FREE, measured_runs=PRICED, cost_units_per_ms=RATE, segments=4,
                          warm_ms=WARM, cold_ms=COLD, gpu_ms=GPU)
    assert b["schedule"] == "priced" and b["held_out_runs"] == 2 and b["frames_per_path"] == 100.0
    assert b["ray_ms_whole_path_tree"] == pytest.approx(22.0) and b["ray_ms_best_single_tree"] == pytest.approx(24.0)
    assert b["ray_ms_free_schedule"] == pytest.approx(18.0) and b["ray_ms_priced_schedule"] == pytest.approx(19.0)
    assert b["ray_ms"] == pytest.approx(19.0) and b["swaps_per_path"] == pytest.approx(1.0)
    assert b["load_warm_ms"] == pytest.approx((1.0 + 2.0) / 2)             # one swap to tree 0, one to tree 1
    assert b["load_cold_ms"] == pytest.approx((3.0 + 4.0) / 2)
    assert b["gpu_upload_ms"] == pytest.approx((0.5 + 0.25) / 2)
    assert b["swap_ms"] == pytest.approx(1.875) and b["total_ms"] == pytest.approx(20.875)
    assert b["ray_share_pct"] + b["load_share_pct"] + b["gpu_upload_share_pct"] == pytest.approx(100.0)
    assert b["swap_share_pct"] == pytest.approx(100.0 * 1.875 / 20.875)
    assert b["ray_ms_per_segment"] == pytest.approx(19.0 / 4) and b["ray_ms_per_frame"] == pytest.approx(0.19)
    assert b["swap_ms_per_segment"] == pytest.approx(1.875 / 4) and b["ms_per_swap"] == pytest.approx(1.875)
    assert b["baseline"] == "whole_path_tree" and b["baseline_ray_ms"] == pytest.approx(22.0)
    assert b["free_swap_saving_ms"] == pytest.approx(4.0)                  # 22 - 18: the upper limit
    assert b["free_swap_saving_pct"] == pytest.approx(100.0 * 4.0 / 22.0)
    assert b["free_swap_saving_vs_best_single_ms"] == pytest.approx(6.0)
    assert b["largest_cost"] == "ray traversal"


def test_breakdown_uses_the_free_schedule_when_the_priced_one_was_not_run():
    b = rm.cost_breakdown(free_runs=FREE, measured_runs=None, cost_units_per_ms=RATE, segments=4,
                          warm_ms=WARM, cold_ms=COLD, gpu_ms=GPU)
    assert b["schedule"] == "free" and math.isnan(b["ray_ms_priced_schedule"])
    assert b["ray_ms"] == pytest.approx(18.0) and b["swaps_per_path"] == pytest.approx(4.0)
    assert b["load_warm_ms"] == pytest.approx((2 * 1.0 + 2 * 2.0 + 1 * 1.0 + 3 * 2.0) / 2)


def test_breakdown_says_so_when_swapping_dominates_or_nothing_can_be_saved():
    slow = [100.0, 100.0]                                                   # a 100 ms load against 19 ms of rays
    b = rm.cost_breakdown(free_runs=FREE, measured_runs=PRICED, cost_units_per_ms=RATE, segments=4,
                          warm_ms=slow, cold_ms=slow, gpu_ms=[0.0, 0.0])
    assert b["largest_cost"] == "tree load" and b["swap_share_pct"] > 50.0
    assert "largest cost is swapping" in rm.cost_sentence({"cell_a": b})
    worse = [run(1, whole=10000.0, single=22000.0, ray=16000.0, to=[1, 1])]   # the whole-path tree wins
    w = rm.cost_breakdown(free_runs=worse, measured_runs=None, cost_units_per_ms=RATE, segments=2,
                          warm_ms=WARM, cold_ms=COLD, gpu_ms=GPU)
    assert w["baseline"] == "whole_path_tree" and w["free_swap_saving_ms"] == pytest.approx(-6.0)
    text = rm.cost_sentence({"cell_w": w})
    assert "could save nothing" in text and "6.00 ms more" in text and "ray traversal" in text


def test_breakdown_refuses_empty_input_and_keeps_an_unmeasured_part_out_of_the_total():
    with pytest.raises(ValueError):
        rm.cost_breakdown(free_runs=[], measured_runs=None, cost_units_per_ms=RATE, segments=4,
                          warm_ms=WARM, cold_ms=COLD, gpu_ms=GPU)
    with pytest.raises(ValueError):
        rm.cost_breakdown(free_runs=FREE, measured_runs=None, cost_units_per_ms=0.0, segments=4,
                          warm_ms=WARM, cold_ms=COLD, gpu_ms=GPU)
    nan = [math.nan, math.nan]
    b = rm.cost_breakdown(free_runs=FREE, measured_runs=PRICED, cost_units_per_ms=RATE, segments=4,
                          warm_ms=WARM, cold_ms=nan, gpu_ms=nan)
    assert math.isnan(b["load_cold_ms"]) and math.isnan(b["gpu_upload_ms"])
    assert b["total_ms"] == pytest.approx(19.0 + 1.5) and b["gpu_upload_share_pct"] == 0.0


def test_the_sentence_names_the_largest_cost_and_the_largest_saving_over_the_cells():
    a = rm.cost_breakdown(free_runs=FREE, measured_runs=PRICED, cost_units_per_ms=RATE, segments=4,
                          warm_ms=WARM, cold_ms=COLD, gpu_ms=GPU)
    small = [run(1, whole=20000.0, single=22000.0, ray=19800.0, to=[1, 0])]
    b = rm.cost_breakdown(free_runs=small, measured_runs=None, cost_units_per_ms=RATE, segments=4,
                          warm_ms=WARM, cold_ms=COLD, gpu_ms=GPU)
    text = rm.cost_sentence({"cell_a": a, "cell_b": b})
    assert text.startswith("The largest cost is ray traversal")
    assert "4.00 ms per path (18.2 % of the whole-path tree's ray work), on cell_a" in text
    assert text.count(".") >= 1 and text.endswith(".") and "\n" not in text
    assert "no cost to break down" in rm.cost_sentence({})


def test_projection_is_ordered_and_its_ends_are_the_measured_and_the_free_gain():
    p = rm.background_projection(free_runs=FREE, measured_runs=PRICED, cost_units_per_ms=RATE,
                                 warm_ms=WARM, gpu_ms=GPU)
    assert p["projection"] is True and p["activation_ms_assumed"] == 0.0
    for baseline in ("whole", "best_single"):
        c = p[baseline]
        assert c["load_on_frame_pct"] == pytest.approx(rm.pooled_gain_pct(PRICED, baseline))       # measured
        assert c["activation_free_pct"] == pytest.approx(rm.pooled_gain_pct(FREE, baseline))       # upper limit
        assert (c["load_and_upload_on_frame_pct"] < c["load_on_frame_pct"] < c["upload_on_frame_pct"]
                < c["activation_free_pct"])
    # upload alone: free schedule 36000 + 1000 x (2x0.5 + 2x0.25 + 1x0.5 + 3x0.25) = 38750;
    #               priced schedule 38000 + 1000 x (0.5 + 0.25) = 38750 -> a tie, the first (free) is kept
    assert p["whole"]["upload_on_frame_pct"] == pytest.approx(100.0 * (1 - 38750 / 44000))
    assert p["on_frame_swap_ms"]["load_on_frame"] == pytest.approx(1.5)
    assert p["on_frame_swap_ms"]["load_and_upload_on_frame"] == pytest.approx(1.875)
    assert p["on_frame_swap_ms"]["activation_free"] == 0.0
    assert p["background_load_ms"] == pytest.approx((2 * 1.0 + 2 * 2.0 + 1 * 1.0 + 3 * 2.0) / 2)


def test_projection_takes_the_better_schedule_for_the_upload_case():
    cheap_upload = rm.background_projection(free_runs=FREE, measured_runs=PRICED, cost_units_per_ms=RATE,
                                            warm_ms=WARM, gpu_ms=[0.01, 0.01])
    assert cheap_upload["whole"]["upload_on_frame_schedule"] == "free"     # many swaps are worth it
    dear_upload = rm.background_projection(free_runs=FREE, measured_runs=PRICED, cost_units_per_ms=RATE,
                                           warm_ms=WARM, gpu_ms=[5.0, 5.0])
    assert dear_upload["whole"]["upload_on_frame_schedule"] == "priced"    # few swaps are worth it
    assert dear_upload["on_frame_swap_ms"]["upload_on_frame"] == pytest.approx(5.0)


def test_projection_without_a_priced_run_has_only_the_free_schedule():
    p = rm.background_projection(free_runs=FREE, measured_runs=None, cost_units_per_ms=RATE, warm_ms=WARM, gpu_ms=GPU)
    assert math.isnan(p["whole"]["load_on_frame_pct"]) and math.isnan(p["on_frame_swap_ms"]["load_on_frame"])
    assert p["whole"]["upload_on_frame_schedule"] == "free"
    assert p["whole"]["activation_free_pct"] == pytest.approx(100.0 * (1 - 36000 / 44000))


def traced_rows(with_counts, *, ns_box=20.0, ns_tri=50.0):
    """Two schedulable trees + the whole-path tree (tree 2), three segments; ms is exactly the two-term model."""
    counts = {"0": [(1000, 100), (2000, 300), (1500, 900)], "1": [(900, 400), (2500, 200), (1200, 700)],
              "2": [(1100, 250), (2100, 350), (1600, 500)]}
    rows = []
    for tree, segs in counts.items():
        for seg, (box, tri) in enumerate(segs):
            row = {"tree": tree, "role": "whole_path" if tree == "2" else "schedulable", "segment": str(seg),
                   "frames": "10", "cost_units": repr(1.0 * box + 1.2 * tri),
                   "median_ms": repr((ns_box * box + ns_tri * tri) * 1e-6)}
            if with_counts:
                row.update(box_tests=str(box), tri_tests=str(tri))
            rows.append(row)
    return rows


def test_traced_breakdown_without_the_counts_still_gives_the_ms():
    t = rm.traced_breakdown(traced_rows(False))
    whole_ms = [(20.0 * b + 50.0 * tr) * 1e-6 for b, tr in ((1100, 250), (2100, 350), (1600, 500))]
    assert t["counts_recorded"] is False and "box_tests" not in t
    assert t["whole_path_tree_ms"] == pytest.approx(sum(whole_ms)) and t["segments"] == 3 and t["frames"] == 30.0
    assert t["ms_per_segment"] == pytest.approx(sum(whole_ms) / 3) and t["ms_per_frame"] == pytest.approx(sum(whole_ms) / 30)
    assert t["slowest_segment"] == 1 and t["slowest_segment_ms"] == pytest.approx(whole_ms[1])
    assert t["slowest_segment_share_pct"] == pytest.approx(100.0 * whole_ms[1] / sum(whole_ms))
    best = [min((20.0 * a[0] + 50.0 * a[1]), (20.0 * b[0] + 50.0 * b[1])) * 1e-6
            for a, b in zip([(1000, 100), (2000, 300), (1500, 900)], [(900, 400), (2500, 200), (1200, 700)])]
    assert t["best_tree_per_segment_ms"] == pytest.approx(sum(best))


def test_traced_breakdown_splits_box_and_triangle_tests():
    t = rm.traced_breakdown(traced_rows(True), box_weight=1.0, tri_weight=1.2)
    assert t["counts_recorded"] is True and t["box_tests"] == 4800 and t["tri_tests"] == 1100
    assert t["box_share_of_cost_units_pct"] == pytest.approx(100.0 * 4800 / (4800 + 1.2 * 1100))
    assert t["ns_per_box_test"] == pytest.approx(20.0) and t["ns_per_tri_test"] == pytest.approx(50.0)
    assert t["box_share_of_ms_estimate_pct"] == pytest.approx(100.0 * 20 * 4800 / (20 * 4800 + 50 * 1100))
    assert t["box_ms_estimate"] + t["tri_ms_estimate"] == pytest.approx(t["whole_path_tree_ms"])
    assert t["two_term_fit_error_pct"] == pytest.approx(0.0, abs=1e-6)


def test_traced_breakdown_refuses_counts_that_do_not_make_the_cost_units_and_gives_no_estimate_from_a_bad_fit():
    with pytest.raises(ValueError):
        rm.traced_breakdown(traced_rows(True), box_weight=1.0, tri_weight=2.0)
    with pytest.raises(ValueError):
        rm.traced_breakdown([r for r in traced_rows(True) if r["role"] != "whole_path"])
    odd = rm.traced_breakdown(traced_rows(True, ns_box=20.0, ns_tri=-5.0), box_weight=1.0, tri_weight=1.2)
    assert math.isnan(odd["box_share_of_ms_estimate_pct"]) and odd["box_tests"] == 4800   # counts stay, no ms split
    flat = traced_rows(True)
    for r in flat:
        r.update(tri_tests="0", cost_units=r["box_tests"])
    assert math.isnan(rm.traced_breakdown(flat, box_weight=1.0, tri_weight=1.2)["ns_per_box_test"])


def test_held_out_keeps_the_frame_count(tmp_path):
    header = list(rm.DUMP_COLUMNS) + ["frames", "swaps_to_0"]
    line = {"dataset": "d", "lambda": "0", "regime": rm.HELD_OUT, "seed": "7", "oracle_J": "10", "best_single_J": "12",
            "whole_path_J": "11", "oracle_ray_cost": "10", "oracle_swaps": "1", "oracle_swap_load_ms": "0.5",
            "frames": "699", "swaps_to_0": "1"}
    path = tmp_path / "runs.csv"
    path.write_text(",".join(header) + "\n" + ",".join(line[h] for h in header) + "\n", encoding="utf-8")
    assert rm.held_out(rm.read_csv(path), "d")[0]["frames"] == 699.0
    del line["frames"]
    old = [dict(line)]
    assert math.isnan(rm.held_out(old, "d")[0]["frames"])                   # an older dump: reported as unknown


def table_shapes(lines):
    """Every markdown table of the section: each row has as many cells as its header."""
    tables, current = [], []
    for line in lines:
        if line.startswith("|"):
            current.append(line.count("|"))
        elif current:
            tables.append(current)
            current = []
    if current:
        tables.append(current)
    return tables


def test_the_report_section_has_three_tables_one_sentence_and_marks_the_projection():
    a = rm.cost_breakdown(free_runs=FREE, measured_runs=PRICED, cost_units_per_ms=RATE, segments=4,
                          warm_ms=WARM, cold_ms=COLD, gpu_ms=GPU)
    p = rm.background_projection(free_runs=FREE, measured_runs=PRICED, cost_units_per_ms=RATE, warm_ms=WARM, gpu_ms=GPU)
    p["parts_add_up"] = True
    costs = {"cells": {"cell_a": a}, "projection": {"cell_a": p}, "fit_error_pct": {"ball": 3.0},
             "traced": {"cell_a": rm.traced_breakdown(traced_rows(True), box_weight=1.0, tri_weight=1.2),
                        "cell_old": rm.traced_breakdown(traced_rows(False))},
             "sentence": rm.cost_sentence({"cell_a": a})}
    lines = run_flow.cost_report(costs, quick=True)
    text = "\n".join(lines)
    shapes = table_shapes(lines)
    assert len(shapes) == 3 and all(len(set(s)) == 1 for s in shapes), shapes
    assert [len(s) for s in shapes] == [3, 4, 3]                             # header, rule, one row per cell
    assert "wiring level, small mesh" in lines[0] and costs["sentence"] in lines
    assert "Projection (not a measurement)" in text and "PROJECTED" in text and "nothing here was run" in text
    assert "not recorded" in text and "WARNING" not in text
    assert "wiring level" not in run_flow.cost_report(costs, quick=False)[0]
    p["parts_add_up"] = False
    assert "WARNING" in "\n".join(run_flow.cost_report(costs, quick=True))
    json.dumps(costs)                                                        # goes into decision.json as it is


def test_the_decision_report_carries_the_cost_section_only_when_given():
    rate = {"cost_units_per_ms": RATE, "fit_error_pct": 3.0, "repeat_spread_pct": 1.0,
            "traced_free_swap_bound_pct": 2.0}
    decision = {"decision": rm.AT_REST, "reason": "test"}

    class Quick:
        mode = "quick"

    assert "Cost breakdown" not in run_flow.report_text(Quick, [], decision, rate, "ball")
    a = rm.cost_breakdown(free_runs=FREE, measured_runs=None, cost_units_per_ms=RATE, segments=4,
                          warm_ms=WARM, cold_ms=COLD, gpu_ms=GPU)
    p = rm.background_projection(free_runs=FREE, measured_runs=None, cost_units_per_ms=RATE, warm_ms=WARM, gpu_ms=GPU)
    costs = {"cells": {"c": a}, "projection": {"c": p}, "traced": {}, "fit_error_pct": {"ball": 3.0},
             "sentence": rm.cost_sentence({"c": a})}
    text = run_flow.report_text(Quick, [], decision, rate, "ball", costs)
    assert text.index("## Cost breakdown") < text.index("Quick run: wiring only")
    assert "the priced case was not run there" in text


QUICK = REPO / "playground" / "_output" / IDEA.name / "quick"


@pytest.mark.skipif(not (QUICK / "state.json").is_file() or not (QUICK / "11_decision" / "decision.json").is_file(),
                    reason="no recorded quick run")
def test_on_the_recorded_quick_run_the_parts_add_up_to_the_recorded_row():
    """Read only: the cost tables from the quick run's own files against the row its decision stage wrote."""
    state = json.loads((QUICK / "state.json").read_text(encoding="utf-8"))
    out = {}
    for rec in state["stages"].values():
        out.update(rec["outputs"])
    cells = list(out["path_cells"]) + list(out["sweep_cells"])
    costs = run_flow.cost_tables(out, cells, {**out["path_results"], **out["sweep_results"]})
    rows = {r["unit"]: r for r in json.loads((QUICK / "11_decision" / "decision.json").read_text(encoding="utf-8"))["rows"]}
    assert set(costs["cells"]) == set(rows) and costs["traced"]
    for cid, row in rows.items():
        c, p = costs["cells"][cid], costs["projection"][cid]
        assert p["whole"]["activation_free_pct"] == pytest.approx(row["free_gain_vs_whole_pct"])
        if not row["measured_run"]:
            continue
        assert p["parts_add_up"] is True
        assert p["whole"]["load_on_frame_pct"] == pytest.approx(row["measured_gain_vs_whole_pct"], abs=1e-3)
        assert c["load_warm_ms"] == pytest.approx(row["swap_ms_per_path"])
        assert c["load_cold_ms"] == pytest.approx(row["swap_ms_per_path_cold"])
        assert c["load_warm_ms"] + c["gpu_upload_ms"] == pytest.approx(row["swap_ms_per_path_warm_gpu"])
        assert c["baseline_ray_ms"] - c["ray_ms_priced_schedule"] == pytest.approx(row["ms_saved_per_path"])
        assert c["swaps_per_path"] == pytest.approx(row["measured_swaps_per_path"])
