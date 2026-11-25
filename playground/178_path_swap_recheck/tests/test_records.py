"""Idea 178: reading the tools' files (dump, load times), idea 26's record, and the choice of sweep cells."""
import json
import math

import pytest

import conftest  # noqa: F401
from conftest import IDEA, REPO
import recheck_math as rm

CFG = json.loads((IDEA / "configs" / "recheck.json").read_text(encoding="utf-8"))

DUMP_HEADER = ("dataset,lambda,frame_ms,K,N,regime,seed,frames,oracle_J,best_single_J,whole_path_J,best_single_tree,"
               "oracle_ray_cost,oracle_swaps,oracle_swap_load_ms,oracle_stall_frames,"
               "swaps_to_0,swaps_to_1,swaps_to_2,swaps_to_3,swaps_to_4,load_ms_0,load_ms_1,load_ms_2,load_ms_3,load_ms_4")


def write_dump(path, rows):
    path.write_text("\n".join([DUMP_HEADER] + rows) + "\n", encoding="utf-8")
    return rm.read_csv(path)


def test_held_out_keeps_only_the_perturbed_test_runs_of_one_dataset(tmp_path):
    rows = write_dump(tmp_path / "runs.csv", [
        "a.nospsws,0,16.6,5,8,R1NominalTrain,0,48,100,110,105,1,100,2,0.8,0,1,1,0,0,0,0.4,0.4,0.4,0.4,0.4",
        "a.nospsws,0,16.6,5,8,R1HalfFrameTest,0,47,99,109,104,1,99,2,0.8,0,1,1,0,0,0,0.4,0.4,0.4,0.4,0.4",
        "a.nospsws,0,16.6,5,8,R2Test,20000,48,90,110,100,1,90,3,1.2,0,1,2,0,0,0,0.4,0.4,0.4,0.4,0.4",
        "a.nospsws,0,16.6,5,8,R2Test,20001,48,95,120,100,1,95,1,0.4,0,0,1,0,0,0,0.4,0.4,0.4,0.4,0.4",
        "b.nospsws,5,16.6,5,8,R2Test,20000,48,97,110,100,1,95,1,0.4,0,0,1,0,0,0,0.4,0.4,0.4,0.4,0.4",
    ])
    a = rm.held_out(rows, "a.nospsws")
    assert [r["seed"] for r in a] == [20000.0, 20001.0]
    assert rm.pooled_gain_pct(a, "whole") == pytest.approx(7.5)
    assert a[0]["to_1"] == 2.0 and a[0]["swap_ms"] == pytest.approx(1.2)
    b = rm.held_out(rows, "b.nospsws")
    assert len(b) == 1 and b[0]["lambda"] == 5.0 and b[0]["ray"] == 95.0
    assert rm.held_out(rows, "missing.nospsws") == []


def test_repeated_seeds_and_missing_columns_are_refused(tmp_path):
    rows = write_dump(tmp_path / "runs.csv", [
        "a.nospsws,0,16.6,5,8,R2Test,20000,48,90,110,100,1,90,3,1.2,0,1,2,0,0,0,0.4,0.4,0.4,0.4,0.4",
        "a.nospsws,0,16.6,5,8,R2Test,20000,48,95,120,100,1,95,1,0.4,0,0,1,0,0,0,0.4,0.4,0.4,0.4,0.4",
    ])
    with pytest.raises(ValueError):
        rm.held_out(rows, "a.nospsws")
    with pytest.raises(ValueError):
        rm.held_out([{"dataset": "a", "regime": "R2Test"}], "a")
    with pytest.raises(ValueError):
        rm.held_out([], "a")


def test_load_medians_reads_the_label_tools_format(tmp_path):
    # idea 26's recorded load times: the format `label --load-ms` reads and this idea's tool writes.
    recorded = REPO / "playground/_output/26_path_segment_swap_scheduler/full/03_label_great_circle/great_circle/load_times.csv"
    if not recorded.is_file():
        pytest.skip("idea 26's record is not on this machine")
    medians = rm.load_medians(rm.read_csv(recorded))
    assert len(medians) == 6 and all(0.3 < m < 0.5 for m in medians)
    assert rm.median(medians[:5]) == pytest.approx(0.3638)          # label_summary.json median_load_ms
    bad = tmp_path / "bad.csv"
    bad.write_text("tree,role,median_ms\n0,schedulable,1\n2,whole_path,1\n", encoding="utf-8")
    with pytest.raises(ValueError):
        rm.load_medians(rm.read_csv(bad))


def test_the_config_holds_idea_26s_recorded_free_swap_gains():
    rec = CFG["common"]["record_26"]
    source = REPO / rec["source"]
    if not source.is_file():
        pytest.skip("idea 26's record is not on this machine")
    cells = {(c["regime"], c["lambda_multiplier"]): c for c in json.loads(source.read_text(encoding="utf-8"))["cells"]}
    same = 100.0 * cells[("R1HalfFrameTest", 0.0)]["gain_vs_whole_path"]
    perturbed = 100.0 * cells[("R2Test", 0.0)]["gain_vs_whole_path"]
    assert rec["free_gain_vs_whole_pct_same_path"] == pytest.approx(same, abs=1e-4)
    assert rec["free_gain_vs_whole_pct_perturbed"] == pytest.approx(perturbed, abs=1e-4)
    assert cells[("R2Test", 0.0)]["runs"] == CFG["full"]["heldout"] == 32      # the same held-out seeds
    assert 0.0 < rec["tolerance_pp"] <= 0.1


def test_the_config_follows_the_plans_table():
    full, quick, common = CFG["full"], CFG["quick"], CFG["common"]
    assert full["main_mesh"]["name"] == "dragon_res1" and full["fallback_mesh"]["name"] == "dragon_res2"
    assert full["control_mesh"]["name"] == quick["control_mesh"]["name"] == "bunny"
    assert quick["main_mesh"]["name"] == "dragon_res4" and quick["fallback_mesh"] is None
    assert full["paths"] == ["great_circle", "revisit", "helix", "skim", "two_sides"]
    assert quick["paths"] == ["great_circle"]
    assert (full["segments"], full["rays"], full["heldout"], full["reps"]) == (64, 64, 32, 31)
    assert (quick["segments"], quick["rays"], quick["heldout"], quick["reps"]) == (16, 16, 4, 3)
    assert full["sweep_segments"] == [32, 128] and full["sweep_alpha"] == [0.5, 1.0]
    assert common["alpha"] == 0.75 and common["frames"] == 720 and common["k"] == 5
    assert full["first_build_max_s"] == 45 * 60
    assert quick["run_timeout_s"] == 8 * 60
    assert full["check_control"] is True and quick["check_control"] is False
    assert full["measured_when_free_gain_at_least_pct"] == common["decision_rule"]["close_free_gain_below_pct"]
    for mode in (full, quick):
        for mesh in (mode["control_mesh"], mode["main_mesh"], mode["fallback_mesh"]):
            if mesh:
                assert (REPO / mesh["obj"]).is_file(), mesh
        assert set(mode["timeouts_s"]) == {"write_path", "build", "label", "measure_ray_work", "measure_loads",
                                           "gate1", "dump"}
        assert all(t > 0 for t in mode["timeouts_s"].values())
    assert set(common["tool_path_kinds"]) | set(common["made_path_kinds"]) == set(full["paths"])


GAINS = {"great_circle": 1.5, "revisit": 0.4, "helix": 3.2, "skim": 2.9, "two_sides": 0.1}


def sweeps(gains):
    return rm.sweep_cells(gains, base_segments=64, base_alpha=0.75, sweep_segments=[32, 128], sweep_alpha=[0.5, 1.0],
                          anchor_path="great_circle", early_close_below_pct=1.0)


def test_sweeps_cover_the_great_circle_and_the_best_path():
    assert sweeps(GAINS) == [("great_circle", 32, 0.75), ("great_circle", 128, 0.75), ("helix", 32, 0.75),
                             ("helix", 128, 0.75), ("helix", 64, 0.5), ("helix", 64, 1.0)]


def test_sweeps_do_not_repeat_a_cell_when_the_great_circle_is_the_best_path():
    cells = sweeps({**GAINS, "great_circle": 9.0})
    assert cells == [("great_circle", 32, 0.75), ("great_circle", 128, 0.75), ("great_circle", 64, 0.5),
                     ("great_circle", 64, 1.0)]


def test_under_one_percent_everywhere_runs_one_128_segment_cell_only():
    assert sweeps({p: 0.5 for p in GAINS}) == [("great_circle", 128, 0.75)]
    assert sweeps({**{p: 0.5 for p in GAINS}, "skim": 1.0})[0] == ("great_circle", 32, 0.75)   # 1.0 is not under 1
    assert sweeps({}) == []
    assert rm.sweep_cells({p: 0.5 for p in GAINS}, base_segments=16, base_alpha=0.75, sweep_segments=[],
                          sweep_alpha=[], anchor_path="great_circle", early_close_below_pct=1.0) == []
    assert math.isfinite(max(GAINS.values()))
