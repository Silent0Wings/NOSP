"""Idea 236 -- small deterministic tests of scripts/frame_core.py (numpy and the standard library only; no tool, no scene
file, no GPU, no random draws). They prove the miss file is the onion file minus its entries, the checks of validity
line 6 each catch their defect, the cost numbers, the zone table, the replay check and the reported lines with their
limits.

Run with pytest from the idea folder, or with `python tests/test_frame_core.py`.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import frame_core as FC  # noqa: E402

OC = FC.OC
LADDER = [0.03, 0.04, 0.05, 0.065, 0.08, 0.10, 0.15, 0.20]
DOM = [8, 11, 127, 129]
PAIRS = [{"name": "trees", "miss": "miss_trees", "read": "read_trees"}]


def _pack(bits):
    """A packed mask of a bool list (4 cells)."""
    return OC.CC.pack_mask(np.array(bits, dtype=bool))


def _onion(entries):
    """A hand-made onion dict: entries are (zkey, tag, rung, four cell bits); keys sorted here."""
    entries = sorted(entries, key=lambda e: e[0])
    keys = np.array([e[0] for e in entries], dtype=np.uint32)
    masks = np.stack([_pack(e[3]) for e in entries]) if entries else np.zeros((0, 64), dtype=np.uint64)
    return {"cells": 4, "ladder": np.array(LADDER), "capacity": 1024,
            "model_ok": 1, "net_ok": 1, "l1_ok": 1, "l2_all": 0,
            "probes": [3, 3, 2], "az_step_deg": 15.0, "el_step_deg": 10.0, "dist_log_step": 0.18232156,
            "look_step_deg": 5.0, "net_tau": 0.0, "net_level_margin": 0.0,
            "dom": DOM, "extra": [0, 1, 0, 0], "l2_mask": np.zeros(64, dtype=np.uint64),
            "key": keys, "tag": np.array([e[1] for e in entries], dtype=np.int32),
            "rung": np.array([e[2] for e in entries], dtype=np.int32), "mask": masks}


def _row(view, rep, arm, pos, route, model_ns=0.0, rung=3, **kw):
    """One timing row with the columns the checks read; total_ns is 2 ms for the miss arms and 1 ms for the others."""
    row = {"view_id": view, "repeat": rep, "arm": arm, "order_pos": pos, "route": route, "model_ns": model_ns,
           "rung": rung, "cells_kept": 40, "tile_keys": 1000, "used_after": 1, "store_full": 0,
           "total_ns": 2.0e6 if arm.startswith("miss") else 1.0e6}
    row.update(kw)
    return row


def _good_rows():
    """Two counted repeats of one view: the miss frame first (route 4), the read frame after it (route 3)."""
    rows = []
    for rep in (1, 2):
        rows.append(_row(7, rep, "miss_trees", 0, 4, model_ns=5.0e4))
        rows.append(_row(7, rep, "read_trees", 1, 3))
    return rows


def _replace(rows, arm, **changes):
    """A copy of the rows where the row of one arm (first repeat) has its values changed."""
    out = [dict(r) for r in rows]
    for r in out:
        if r["arm"] == arm and r["repeat"] == 1:
            r.update(changes)
            break
    return out


def test_strip_entries_keeps_the_rest():
    k0 = OC.make_zkey(5, 9, 128, 8, 8)
    k1 = OC.make_zkey(6, 9, 128, 8, 8)
    onion = _onion([(k0, 0, 0, [1, 0, 0, 0]), (k1, 1, 7, [0, 1, 1, 0])])
    miss = FC.strip_entries(onion)
    assert miss["key"].size == 0 and miss["tag"].size == 0 and miss["rung"].size == 0
    assert miss["mask"].shape == (0, 64)
    assert FC.strip_problems(onion, miss) == []
    assert onion["key"].size == 2 and onion["mask"].shape == (2, 64)     # the input is not changed


def test_miss_file_is_672_bytes_and_reads_back():
    k0 = OC.make_zkey(5, 9, 128, 8, 8)
    miss = FC.strip_entries(_onion([(k0, 0, 0, [1, 0, 0, 0])]))
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "onion_miss.bin"
        OC.write_onion(path, miss)
        assert path.stat().st_size == 672 == OC.HEADER_BYTES
        back = OC.read_onion(path)
    assert back["key"].size == 0 and back["mask"].shape == (0, 64)
    assert back["cells"] == 4 and back["capacity"] == 1024
    assert back["model_ok"] == 1 and back["net_ok"] == 1 and back["dom"] == DOM
    assert back["probes"] == [3, 3, 2] and back["extra"] == [0, 1, 0, 0]


def test_strip_of_an_empty_onion_gives_the_same_bytes():
    empty = _onion([])
    stripped = FC.strip_entries(empty)
    with tempfile.TemporaryDirectory() as tmp:
        a = Path(tmp) / "a.bin"
        b = Path(tmp) / "b.bin"
        OC.write_onion(a, empty)
        OC.write_onion(b, stripped)
        assert a.read_bytes() == b.read_bytes()


def test_strip_problems_flags_entries_and_changed_fields():
    k0 = OC.make_zkey(5, 9, 128, 8, 8)
    onion = _onion([(k0, 0, 0, [1, 0, 0, 0])])
    miss = FC.strip_entries(onion)
    assert len(FC.strip_problems(onion, onion)) == 1                 # the entries are kept: one text
    assert len(FC.strip_problems(onion, dict(miss, model_ok=0))) == 1  # one changed field: one text


def test_pair_problems_good_rows_give_no_text():
    assert FC.pair_problems(_good_rows(), PAIRS, 0) == []


def test_pair_problems_each_defect_gives_one_text():
    good = _good_rows()
    swapped = []
    for r in good:
        r = dict(r)
        if r["arm"] == "miss_trees":
            r["order_pos"] = 1
        else:
            r["order_pos"] = 0
        swapped.append(r)
    assert len({x.split(": ", 1)[1] for x in FC.pair_problems(swapped, PAIRS, 0)}) == 1                              # read before miss
    assert len(FC.pair_problems(_replace(good, "read_trees", route=0), PAIRS, 0)) == 1  # read on route 0
    assert len(FC.pair_problems(_replace(good, "read_trees", rung=2), PAIRS, 0)) == 1   # rung that differs
    assert len(FC.pair_problems(_replace(good, "miss_trees", store_full=1), PAIRS, 0)) == 1  # store full
    assert len(FC.pair_problems(_replace(good, "miss_trees", used_after=2), PAIRS, 0)) == 1  # used_after wrong
    assert len(FC.pair_problems(_replace(good, "read_trees", used_after=5), PAIRS, 0)) == 1  # used_after of read
    missing = [r for r in good if not (r["arm"] == "read_trees" and r["repeat"] == 2)]
    assert len(FC.pair_problems(missing, PAIRS, 0)) == 1                              # a frame is missing


def test_pair_cost_ratio_difference_and_model_time():
    rows = []
    miss_total = {0: 9.0e6, 1: 2.0e6, 2: 3.0e6, 3: 1.0e6}
    read_total = {0: 9.0e6, 1: 1.0e6, 2: 1.0e6, 3: 1.0e6}
    for rep in range(4):
        rows.append(_row(7, rep, "miss_trees", 0, 4, model_ns=9.0e9 if rep == 0 else 5.0e4 + rep * 1.0e4,
                         total_ns=miss_total[rep]))
        rows.append(_row(7, rep, "read_trees", 1, 3, total_ns=read_total[rep]))
    for rep in range(4):
        rows.append(_row(8, rep, "miss_trees", 0, 4, model_ns=6.0e4, total_ns=1.0e6))
        rows.append(_row(8, rep, "read_trees", 1, 3, total_ns=1.0e6))
    cost = FC.pair_cost(rows, "miss_trees", "read_trees", 1)
    assert abs(cost["ratios"][0] - 2.0) < 1e-12 and abs(cost["ratios"][1] - 1.0) < 1e-12
    assert abs(cost["diff_ms"][0] - 1.0) < 1e-12 and abs(cost["diff_ms"][1]) < 1e-12
    assert abs(cost["model_ms_median"] - 0.06) < 1e-12        # counted miss rows only (repeat 0 is the warm-up)


def test_zone_table_two_views_in_one_zone():
    zone_a = OC.make_zkey(5, 9, 128, 8, 8)
    zone_b = OC.make_zkey(6, 9, 128, 8, 8)
    rows = [
        _row(7, 1, "miss_trees", 0, 4, model_ns=5e4), _row(7, 1, "read_trees", 1, 3),
        _row(7, 2, "miss_trees", 0, 4, model_ns=5e4), _row(7, 2, "read_trees", 1, 3),
        _row(8, 1, "miss_trees", 0, 4, model_ns=5e4), _row(8, 1, "read_trees", 1, 3),
        _row(9, 1, "miss_trees", 0, 4, model_ns=5e4), _row(9, 1, "read_trees", 1, 0),
    ]
    table = FC.zone_table(rows, {7: zone_a, 8: zone_a, 9: zone_b}, PAIRS[0], 1)
    by = {t["zkey"]: t for t in table}
    assert [t["zkey"] for t in table] == sorted([zone_a, zone_b])
    assert by[zone_a]["views"] == 2 and by[zone_a]["pairs"] == 3
    assert by[zone_a]["miss_model"] == 3 and by[zone_a]["read_written"] == 3
    assert by[zone_a]["model_then_written"] == 1
    assert by[zone_b]["views"] == 1 and by[zone_b]["pairs"] == 1
    assert by[zone_b]["miss_model"] == 1 and by[zone_b]["read_written"] == 0
    assert by[zone_b]["model_then_written"] == 0
    assert by[zone_a]["rung_min"] == 3 and by[zone_a]["rung_max"] == 3


def _quality(psnr_b=31.25, route_onion=3, rung_onion=2):
    """Quality rows: one view, three arms; the onion row carries the route and rung compared in the replay."""
    return [
        {"view_id": 7, "arm": "base_t03", "psnr_vs_full": 31.0, "route": -1, "rung": 0},
        {"view_id": 7, "arm": "const_best", "psnr_vs_full": 30.5, "route": -1, "rung": 2},
        {"view_id": 7, "arm": "onion", "psnr_vs_full": psnr_b, "route": route_onion, "rung": rung_onion},
    ]


def test_replay_problems_equal_rows_and_defects():
    arms = ["base_t03", "const_best", "onion"]
    old = _quality()
    assert FC.replay_problems(_quality(), old, arms, 1e-6) == []
    assert len(FC.replay_problems(_quality(psnr_b=31.251), old, arms, 1e-6)) == 1
    assert len(FC.replay_problems(_quality(route_onion=4), old, arms, 1e-6)) == 1
    assert len(FC.replay_problems(_quality(rung_onion=3), old, arms, 1e-6)) == 1
    assert FC.replay_problems(_quality(psnr_b=31.25 + 5e-7), old, arms, 1e-6) == []


def test_gate_row_reported_limits_and_options():
    ok = FC.gate_row("bonsai", "A", 1.0, 1.01, [31.0, 32.0], 1.015, 30.0)
    assert ok["median_ratio_vs_const_ok"] == 1 and ok["ci_upper_vs_const_ok"] == 1
    assert ok["all_views_at_level"] == 1 and ok["counted"] == 0
    at = FC.gate_row("bonsai", "A", 1.015, 1.015, [31.0], 1.015, 30.0)
    assert at["median_ratio_vs_const_ok"] == 1 and at["ci_upper_vs_const_ok"] == 1
    over = FC.gate_row("bonsai", "A", 1.0151, 1.016, [31.0], 1.015, 30.0)
    assert over["median_ratio_vs_const_ok"] == 0 and over["ci_upper_vs_const_ok"] == 0
    low = FC.gate_row("bonsai", "A", 1.0, 1.0, [29.9, 31.0], 1.015, 30.0)
    assert low["all_views_at_level"] == 0 and low["worst_db"] == 29.9
    counted = FC.gate_row("bonsai", "C", 1.0, 1.0, [31.0], 1.015, 30.0)
    assert counted["counted"] == 1
    try:
        FC.gate_row("bonsai", "Z", 1.0, 1.0, [31.0], 1.015, 30.0)
    except ValueError:
        pass
    else:
        raise AssertionError("an unknown gate option was accepted")


def test_cost_row_limit_is_inclusive():
    assert FC.cost_row("trees", [1.0, 1.01, 1.02], 1.015, 1.015)["ok"] == 1
    assert FC.cost_row("trees", [1.0, 1.01, 1.02], 1.0151, 1.015)["ok"] == 0
    assert FC.cost_row("trees", [1.02, 1.02, 1.02], 1.0, 1.015)["ok"] == 0
    exact = FC.cost_row("net", [1.015], 1.015, 1.015)
    assert exact["ok"] == 1 and exact["ratio_median"] == 1.015


def test_source_rules_of_the_module():
    text = (SCRIPTS / "frame_core.py").read_text(encoding="utf-8")
    assert "np.random" not in text and "import random" not in text
    assert chr(8212) not in text
    assert ("ag" + "ent") not in text.lower()


if __name__ == "__main__":
    names = [n for n in sorted(globals()) if n.startswith("test_")]
    for n in names:
        globals()[n]()
        print(f"ok {n}")
    print(f"{len(names)} tests passed")
