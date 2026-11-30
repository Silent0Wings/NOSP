"""Idea 237 -- unit tests for the pure helpers of fresh_core (hand-made rows, no files)."""
from __future__ import annotations

import math
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import fresh_core as FC  # noqa: E402


def _q(view_id, arm, psnr, hit=1, rung=3, band="1.0"):
    """One quality row as a dict."""
    return {"view_id": view_id, "arm": arm, "psnr_vs_full": psnr, "hit": hit, "rung": rung, "band": band}


def test_replay_ids_worst_ties_and_timed_fill():
    quality = [
        _q(5, "frustum_level", 30.0), _q(7, "frustum_level", 30.0), _q(2, "frustum_level", 31.0),
        _q(9, "frustum_level", 29.0), _q(3, "frustum_level", 29.5), _q(1, "const_best", 10.0),
    ]
    timed = [{"view_id": 9}, {"view_id": 4}, {"view_id": 5}, {"view_id": 6}, {"view_id": 8}]
    # Worst two of frustum_level are 9 and 3; the first two timed ids not yet taken are 4 and 5.
    assert FC.replay_ids(quality, timed, "frustum_level", 2, 2) == [9, 3, 4, 5]
    # Ties at 30.0 go by id: 5 before 7.
    assert FC.replay_ids(quality, timed, "frustum_level", 3, 0) == [9, 3, 5]
    # Strings as read from CSV give the same answer.
    as_text = [{k: str(v) for k, v in r.items()} for r in quality]
    timed_text = [{k: str(v) for k, v in r.items()} for r in timed]
    assert FC.replay_ids(as_text, timed_text, "frustum_level", 2, 2) == [9, 3, 4, 5]


def test_replay_problems_equal_rows_and_each_difference():
    old = [_q(1, "frustum_level", 30.5, hit=1, rung=3), _q(2, "frustum_level", 31.0, hit=0, rung=4)]
    same = [dict(r) for r in old]
    assert FC.replay_problems(same, old, ["frustum_level"], 1e-6) == []

    off = [dict(r) for r in old]
    off[0]["psnr_vs_full"] = 30.5 + 1e-3
    assert len(FC.replay_problems(off, old, ["frustum_level"], 1e-6)) == 1

    other_rung = [dict(r) for r in old]
    other_rung[1]["rung"] = 5
    assert len(FC.replay_problems(other_rung, old, ["frustum_level"], 1e-6)) == 1

    missing = [dict(old[0])]
    assert len(FC.replay_problems(missing, old, ["frustum_level"], 1e-6)) == 1

    extra = [dict(r) for r in old] + [_q(3, "frustum_level", 30.0)]
    assert len(FC.replay_problems(extra, old, ["frustum_level"], 1e-6)) == 1


def test_floor_numbers_at_level_and_under():
    rows = [_q(1, "frustum_level", 30.0), _q(2, "frustum_level", 30.0), _q(3, "frustum_level", 31.0),
            _q(4, "const_best", 10.0)]
    all_ok = FC.floor_numbers(rows, "frustum_level", 30.0)
    assert all_ok["views"] == 3
    assert all_ok["at_level"] == 3
    assert all_ok["worst_db"] == 30.0
    assert all_ok["under"] == []

    one_under = FC.floor_numbers(rows + [_q(5, "frustum_level", 29.999)], "frustum_level", 30.0)
    assert one_under["at_level"] == 3
    assert [u["view_id"] for u in one_under["under"]] == [5]
    assert one_under["worst_db"] == 29.999

    with_nan = FC.floor_numbers([_q(6, "frustum_level", ""), _q(7, "frustum_level", 31.0)], "frustum_level", 30.0)
    assert with_nan["at_level"] == 1
    assert [u["view_id"] for u in with_nan["under"]] == [6]


def test_gate_row_options_on_192_views():
    rows = [_q(i, "frustum_level", 30.0 if i else 29.999) for i in range(192)]
    numbers = FC.floor_numbers(rows, "frustum_level", 30.0)
    assert numbers["views"] == 192
    assert numbers["at_level"] == 191
    assert FC.gate_row("bonsai", numbers, 1.0)["all_views_at_level"] == 0
    assert FC.gate_row("bonsai", numbers, 0.99)["all_views_at_level"] == 1
    assert FC.gate_row("bonsai", numbers, 1.0)["unit"] == "bonsai"

    every = [_q(i, "frustum_level", 30.0) for i in range(192)]
    assert FC.gate_row("truck", FC.floor_numbers(every, "frustum_level", 30.0), 1.0)["all_views_at_level"] == 1


def test_split_by_hit_numbers():
    rows = [_q(1, "frustum_level", 31.0, hit=1), _q(2, "frustum_level", 30.5, hit=1),
            _q(3, "frustum_level", 30.2, hit=0)]
    out = FC.split_by_hit(rows, "frustum_level")
    assert out["hit"]["views"] == 2
    assert out["hit"]["worst_db"] == 30.5
    assert out["hit"]["median_db"] == 30.75
    assert out["miss"]["views"] == 1
    assert out["miss"]["worst_db"] == 30.2
    assert abs(out["hit_share"] - 2.0 / 3.0) < 1e-12


def test_rung_numbers_looser_equal_tighter():
    rows = [_q(1, "frustum_level", 31.0, rung=2), _q(2, "frustum_level", 31.0, rung=3),
            _q(3, "frustum_level", 31.0, rung=3), _q(4, "frustum_level", 31.0, rung=5)]
    out = FC.rung_numbers(rows, "frustum_level", 3, range(8))
    assert out["histogram"][5] == 1
    assert out["histogram"][0] == 0
    assert out["distinct"] == 3
    assert out["looser"] == 1
    assert out["equal"] == 2
    assert out["tighter"] == 1


def test_const_under_arm_holds_counts_only_arm_holds():
    rows = [_q(1, "frustum_level", 31.0), _q(2, "frustum_level", 30.2), _q(3, "frustum_level", 29.5),
            _q(4, "frustum_level", float("nan")), _q(1, "const_best", 29.9), _q(2, "const_best", 29.9),
            _q(3, "const_best", 29.9), _q(4, "const_best", 29.9)]
    assert FC.const_under_arm_holds(rows, "frustum_level", "const_best", 30.0) == 2


def test_picture_ids_cap_lowest_first_and_median():
    rows = [_q(vid, "frustum_level", 10.0 + vid) for vid in range(1, 15)]
    const_rows = [_q(vid, "const_best", 25.0 + vid) for vid in range(1, 15)]
    out = FC.picture_ids(rows + const_rows, "frustum_level", "const_best", 30.0, 12)
    assert out["under"] == list(range(1, 13))
    assert out["worst"] == 1
    assert out["median"] == 7
    assert out["const_worst"] == 1


def test_band_counts():
    rows = [{"band": "0.7"}, {"band": "0.7"}, {"band": "1.0"}]
    assert FC.band_counts(rows) == {"0.7": 2, "1.0": 1}


def test_avoid_files_order_and_paths(tmp_path):
    entries = [
        {"idea": "a", "views_root": "x/a", "view_sets": ["p", "q"]},
        {"idea": "b", "views_root": "x/b", "view_sets": ["r"]},
    ]
    paths = FC.avoid_files(tmp_path, entries, "bonsai")
    assert paths == [
        tmp_path / "x/a" / "bonsai" / "p.csv",
        tmp_path / "x/a" / "bonsai" / "q.csv",
        tmp_path / "x/b" / "bonsai" / "r.csv",
    ]


def test_nan_is_not_a_number_in_helpers():
    assert math.isnan(FC.floor_numbers([], "frustum_level", 30.0)["worst_db"])
