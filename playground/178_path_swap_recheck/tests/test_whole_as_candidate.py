"""Idea 178: the fairness check. The tool never schedules the whole-path tree, so its oracle can lose to it; these
tests cover the reader of the label dataset and the limit with the whole-path tree allowed as one more candidate.
Pure arithmetic on hand-made files, plus the recorded quick run when it is there (read only, nothing is run)."""
import math
import struct

import pytest

import conftest  # noqa: F401
from conftest import REPO
import recheck_math as rm
import run_flow


def dataset_bytes(runs, *, k, n, h=2, f_in=3, version=1):
    """A `.nospsws` file as include/nosp/spatial/SwapDataset.hpp lays it out. runs = (regime, seed, frames, costs)."""
    blob = b"NOSPSWS\0" + struct.pack("<8I", version, 1, k, n, h, f_in, len(runs), 0)
    blob += struct.pack(f"<{2 + k}d", 0.0, 1000.0 / 60.0, *([0.5] * k)) + bytes(144)
    for regime, seed, frames, costs in runs:
        blob += struct.pack("<4I", regime, seed, frames, 0) + struct.pack("<5d", 1.0, 2.0, 3.0, 4.0, 5.0)
        blob += struct.pack("<4I", 0, 0, 0, 0) + struct.pack(f"<{n}I", *([frames // n] * n))
        blob += struct.pack(f"<{(k + 1) * n}d", *[c for row in costs for c in row])
        blob += bytes(8 * (k + 1) * frames)                                  # the per-frame costs
        blob += bytes(n * k * (4 * f_in + 4 + 4 * (h + 1) * k))              # the training rows
    return blob + struct.pack("<I", 0)                                       # the checksum (not checked here)


A = [[10.0, 30.0, 30.0], [30.0, 10.0, 30.0], [20.0, 20.0, 20.0]]   # two schedulable trees, then the whole-path tree
B = [[40.0, 50.0, 60.0], [45.0, 55.0, 65.0], [20.0, 20.0, 70.0]]


def test_the_reader_returns_every_trees_cost_per_segment(tmp_path):
    path = tmp_path / "d.nospsws"
    path.write_bytes(dataset_bytes([(0, 0, 6, A), (4, 20000, 9, B)], k=2, n=3))
    runs = rm.read_segment_costs(path)
    assert [(r["regime"], r["seed"]) for r in runs] == [("R1NominalTrain", 0), ("R2Test", 20000)]
    assert runs[0]["costs"] == A and runs[1]["costs"] == B


def test_the_reader_refuses_a_wrong_file(tmp_path):
    good = dataset_bytes([(4, 1, 6, A)], k=2, n=3)
    for name, blob in (("magic", b"NOSPSWB\0" + good[8:]), ("short", good[:-9]), ("long", good + b"\0"),
                       ("version", dataset_bytes([(4, 1, 6, A)], k=2, n=3, version=2)),
                       ("regime", dataset_bytes([(9, 1, 6, A)], k=2, n=3))):
        path = tmp_path / f"{name}.nospsws"
        path.write_bytes(blob)
        with pytest.raises((ValueError, struct.error)):
            rm.read_segment_costs(path)


def test_the_limit_by_hand():
    runs = [{"regime": "R2Test", "seed": 1, "costs": A}, {"regime": "R2Test", "seed": 2, "costs": B},
            {"regime": "R1NominalTrain", "seed": 0, "costs": A}]
    got = rm.whole_as_candidate(runs)
    # whole 60 + 110 = 170; schedulable trees alone 10+10+30 + 40+50+60 = 200; with the whole-path tree 10+10+20 + 20+20+60 = 140
    assert got["runs"] == 2.0
    assert got["schedulable_only_limit_pct"] == pytest.approx(100.0 * (1.0 - 200.0 / 170.0))
    assert got["with_whole_path_limit_pct"] == pytest.approx(100.0 * (1.0 - 140.0 / 170.0))
    assert got["whole_path_cheapest_segments_pct"] == pytest.approx(100.0 * 3 / 6)
    nominal = rm.whole_as_candidate(runs, rm.NOMINAL)
    assert nominal["runs"] == 1.0 and nominal["schedulable_only_limit_pct"] == pytest.approx(100.0 * (1.0 - 50.0 / 60.0))


def test_with_the_whole_path_tree_the_limit_is_never_negative_and_never_under_the_other():
    for costs in (A, B, [[9.0, 9.0], [1.0, 1.0]], [[1.0, 1.0], [9.0, 9.0]]):
        got = rm.whole_as_candidate([{"regime": "R2Test", "seed": 0, "costs": costs}])
        assert got["with_whole_path_limit_pct"] >= 0.0
        assert got["with_whole_path_limit_pct"] >= got["schedulable_only_limit_pct"]


def test_a_tie_is_the_whole_path_trees_segment_and_no_runs_give_no_number():
    tie = rm.whole_as_candidate([{"regime": "R2Test", "seed": 0, "costs": [[5.0], [5.0]]}])
    assert tie["whole_path_cheapest_segments_pct"] == 100.0 and tie["with_whole_path_limit_pct"] == 0.0
    none = rm.whole_as_candidate([{"regime": "R2Val", "seed": 0, "costs": A}])
    assert none["runs"] == 0.0 and math.isnan(none["with_whole_path_limit_pct"])
    with pytest.raises(ValueError):
        rm.whole_as_candidate([{"regime": "R2Test", "seed": 0, "costs": [[1.0, 2.0], [1.0]]}])


def test_the_report_section_is_there_only_with_numbers():
    assert run_flow.candidate_report({}) == []
    got = rm.whole_as_candidate([{"regime": "R2Test", "seed": 0, "costs": B}])
    text = "\n".join(run_flow.candidate_report({"cell": {"held_out": got, "nominal": got}}))
    assert "Fairness check" in text and "no part of the rule" in text and "| cell | -" in text


def test_on_the_recorded_quick_run_the_limit_agrees_with_the_tools_own_numbers():
    """The reader against the tool: the sums of its rows are the tool's whole-path cost, and no schedule of the
    tool's oracle is cheaper than the cheapest schedulable tree of every segment."""
    root = REPO / "playground" / "_output" / "178_path_swap_recheck" / "quick"
    folder = root / "07_oracle_paths" / "dragon_res4_great_circle_n16_a0.75" / "free"
    if not (folder / "runs.csv").is_file() or not (folder / "schedule_lambda0.nospsws").is_file():
        pytest.skip("no recorded quick run")
    dump = rm.held_out(rm.read_csv(folder / "runs.csv"), "schedule_lambda0.nospsws")
    costs = [r for r in rm.read_segment_costs(folder / "schedule_lambda0.nospsws") if r["regime"] == rm.HELD_OUT]
    assert len(dump) == len(costs) > 0
    for d, c in zip(sorted(dump, key=lambda r: r["seed"]), sorted(costs, key=lambda r: r["seed"])):
        assert d["seed"] == c["seed"]
        assert sum(c["costs"][-1]) == pytest.approx(d["whole"], rel=1e-9)
        assert sum(min(row[s] for row in c["costs"][:-1]) for s in range(len(c["costs"][0]))) <= d["oracle"] * (1 + 1e-9)
    got = rm.whole_as_candidate(costs)
    assert got["schedulable_only_limit_pct"] >= rm.pooled_gain_pct(dump, "whole") - 1e-6
    assert got["with_whole_path_limit_pct"] >= 0.0
