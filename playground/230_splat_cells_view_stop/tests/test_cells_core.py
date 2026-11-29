"""Idea 230 -- small deterministic tests of the core helpers (numpy only; no scene files, no tool, no GPU).

They prove the rules of 2.2 to 2.5 on hand-made numbers, the byte layouts of 3.4, and the numpy twin of the C++ Decide.
Run with pytest from the idea folder, or with `python tests/test_cells_core.py`.
"""
from __future__ import annotations

import hashlib
import math
import struct
import sys
import tempfile
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_SCRIPTS = IDEA / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import cells_core as CC  # noqa: E402

LADDER = [0.03, 0.05, 0.1]


def _mk(az, el, di=128, dr=0):
    return CC._make_key(az, el, di, dr)


def _pack(cells):
    return CC.pack_mask(np.array(cells, dtype=bool))


def toy_policy():
    """A four-cell policy with one entry per key, a one-tree forest, an empty boosted model and a one-tree level."""
    return {
        "cells": 4, "az_step_deg": 15.0, "el_step_deg": 10.0, "dist_log_step": 0.18232156,
        "off_axis_deg": 2.5, "level_margin": 0.0, "gbt_tau": 0.5,
        "ladder": np.array(LADDER, dtype=np.float32),
        "both_extra_rungs": 1, "mask_model": 0, "lvl_mode": 0,
        "cache_key": np.array([10, 20], dtype=np.uint32),
        "cache_rung": np.array([1, 2], dtype=np.int32),
        "cache_mask": np.stack([_pack([1, 0, 0, 0]), _pack([0, 1, 1, 0])]),
        "rf": {"roots": [0], "feature": [0, -1, -1], "thr": [0.5, 0.0, 0.0], "left": [1, -1, -1],
               "right": [2, -1, -1], "leaf_row": [-1, 0, 1],
               "leaf_mask": np.stack([_pack([0, 0, 0, 1]), _pack([1, 0, 0, 1])])},
        "gbt": {"roots": [], "feature": [], "thr": [], "left": [], "right": [], "value": [],
                "prior": [0.0, 0.0, 0.0, 0.0]},
        "lvl": {"roots": [0], "feature": [0, -1, -1], "thr": [0.0, 0.0, 0.0], "left": [1, -1, -1],
                "right": [2, -1, -1], "value": [0.0, -1.5, -0.9]},
    }


# -- zones and dilation (2.1, 2.3) ----------------------------------------------------------------------------------

def test_key_parts_round_trip():
    k = CC._make_key(23, 5, 200, 7)
    assert CC.key_parts(k) == (23, 5, 200, 7)


def test_zone_set_wraps_azimuth():
    k = _mk(0, 5)
    zones = CC.zone_set(k, 1, 24)
    assert len(zones) == 9
    assert _mk(23, 5) in zones and _mk(1, 5) in zones and _mk(0, 4) in zones and _mk(0, 6) in zones
    assert zones == sorted(zones)
    assert CC.zone_set(k, 0, 24) == [k]
    # elevation does not wrap: at elevation bin 0 there is no bin -1
    assert len(CC.zone_set(_mk(0, 0), 1, 24)) == 6


def test_dilate_chain_rings():
    ns = [0, 1, 3, 5, 6]          # chain 0-1-2-3
    nb = [1, 0, 2, 1, 3, 2]
    assert CC.dilate([1, 0, 0, 0], ns, nb, 1).tolist() == [1, 1, 0, 0]
    assert CC.dilate([1, 0, 0, 0], ns, nb, 2).tolist() == [1, 1, 1, 0]
    two = CC.dilate(np.array([[0, 0, 0, 1], [0, 0, 0, 0]], dtype=bool), ns, nb, 1)
    assert two.tolist() == [[0, 0, 1, 1], [0, 0, 0, 0]]


def test_build_cache_toy_views():
    ns = [0, 1, 3, 5, 6]
    nb = [1, 0, 2, 1, 3, 2]
    k0, k1, k2, k4 = _mk(0, 5), _mk(1, 5), _mk(23, 5), _mk(12, 5)
    keys = [k0, k0, k1, k2, k4]
    need = np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1], [0, 0, 0, 0]], dtype=bool)
    rungs = [1, 0, 2, 2, 0]
    cache = CC.build_cache(keys, need, rungs, zone_ring=1, cell_ring=0, nbr_start=ns, nbr=nb, az_bins=24,
                           min_views=3, extra_rungs=0)
    # k0 zone set holds views 0 to 3 (4 views), k1 holds 0 to 2 (3), k2 holds 0, 1, 3 (3), k4 holds only view 4
    assert cache["keys"].tolist() == [k0, k1, k2]
    assert cache["masks"].shape == (3, 64) and cache["masks"].dtype == np.uint64
    assert CC.unpack_mask(cache["masks"], 4).tolist() == [[1, 1, 1, 1], [1, 1, 1, 0], [1, 1, 0, 1]]
    assert cache["rungs"].tolist() == [0, 0, 0]
    strict = CC.build_cache(keys, need, rungs, zone_ring=1, cell_ring=0, nbr_start=ns, nbr=nb, az_bins=24,
                            min_views=4, extra_rungs=0)
    assert strict["keys"].tolist() == [k0]
    assert CC.build_cache([k4] * 2, need[:2], [0, 0], zone_ring=0, cell_ring=0, nbr_start=ns, nbr=nb, az_bins=24,
                          min_views=3, extra_rungs=0)["keys"].size == 0    # too few views: no entry
    assert CC.build_cache([], np.zeros((0, 4), bool), [], zone_ring=0, cell_ring=0, nbr_start=ns, nbr=nb,
                          az_bins=24, min_views=1, extra_rungs=0)["masks"].shape == (0, 64)


def test_build_cache_rung_takes_extra_and_floors_at_zero():
    ns = [0, 1, 3, 5, 6]
    nb = [1, 0, 2, 1, 3, 2]
    k0 = _mk(0, 5)
    keys = [k0, k0, k0]
    need = np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0]], dtype=bool)
    cache = CC.build_cache(keys, need, [3, 2, 3], zone_ring=0, cell_ring=0, nbr_start=ns, nbr=nb, az_bins=24,
                           min_views=1, extra_rungs=1)
    assert cache["rungs"].tolist() == [1]                       # smallest 2, minus 1
    cache0 = CC.build_cache(keys, need, [-1, 2, 3], zone_ring=0, cell_ring=0, nbr_start=ns, nbr=nb, az_bins=24,
                            min_views=1, extra_rungs=0)
    assert cache0["rungs"].tolist() == [0]                      # a view under the bar gives rung 0, not -1


# -- the truth of a view (2.2) and the rung rule (3.4) ----------------------------------------------------------------

def test_loosest_rung_with_non_monotone_row():
    psnr = np.array([[36, 36, 34],      # loosest 1
                     [36, 34, 36],      # loosest 0: rung 2 passes but rung 1 does not
                     [30, 36, 36],      # none: -1
                     [36, 36, 36],      # 2
                     [float("nan"), 40, 40]])  # NaN is under the bar: -1
    assert CC.loosest_rung(psnr, 35.0, 0.25).tolist() == [1, 0, -1, 2, -1]


def test_lstar_log10_interpolates_and_clips():
    psnr = np.array([[36.0, 34.0, 33.0],   # loosest 0, crossing between rung 0 and 1
                     [30.0, 36.0, 36.0],   # none: first rung
                     [36.0, 36.0, 36.0]])  # all: last rung
    got = CC.lstar_log10(psnr, LADDER, 35.0, 0.25)
    lg = [math.log10(v) for v in LADDER]
    assert abs(got[0] - (lg[0] + (36.0 - 35.25) * (lg[1] - lg[0]) / (36.0 - 34.0))) < 1e-12
    assert abs(got[1] - lg[0]) < 1e-12
    assert abs(got[2] - lg[2]) < 1e-12


def test_rung_of_thresholds():
    lg1 = math.log10(0.05)
    assert CC.rung_of(lg1 + 0.001, LADDER, 0.0).tolist() == 1
    assert CC.rung_of(lg1 - 0.001, LADDER, 0.0).tolist() == 0
    assert int(CC.rung_of(-5.0, LADDER, 0.0)) == 0          # at least rung 0
    assert int(CC.rung_of(0.0, LADDER, 0.0)) == 2
    assert int(CC.rung_of(lg1 + 0.01, LADDER, 0.02)) == 0   # the margin takes 0.02 off the prediction


# -- calibration rules (2.5) -----------------------------------------------------------------------------------------

def test_mask_misses_and_worst():
    keep = np.array([[1, 0, 1], [1, 1, 1]], dtype=bool)
    cellmax = np.array([[0.5, 0.2, 0.0], [0.1, 0.3, 0.0]])
    missed, worst = CC.mask_misses(keep, cellmax, 0.0)
    assert missed.tolist() == [1, 0]
    assert abs(worst[0] - 0.2) < 1e-12 and worst[1] == 0.0


def test_kept_share_by_splats():
    share = CC.kept_share(np.array([[1, 0, 1], [0, 0, 0]], dtype=bool), [10, 30, 60])
    assert abs(share[0] - 0.7) < 1e-12 and share[1] == 0.0


def test_pick_mask_setting_clean_then_none_clean():
    cands = [   # the keys the flow passes: setting, hits, missed and worst (arrays), kept_share (float)
        {"setting": "A", "hits": 2, "missed": np.array([0, 0]), "worst": np.array([0.1, 0.0]), "kept_share": 0.30},
        {"setting": "B", "hits": 2, "missed": np.array([0, 1]), "worst": np.array([0.5, 0.0]), "kept_share": 0.20},
        {"setting": "C", "hits": 1, "missed": np.array([0]), "worst": np.array([0.0]), "kept_share": 0.25},
    ]
    best = CC.pick_mask_setting(cands)
    assert best["setting"] == "C" and best["calibration_clean"] is True
    assert best["missed"].tolist() == [0] and best["kept_share"] == 0.25 and best["hits"] == 1
    none = [
        {"setting": "B", "hits": 1, "missed": np.array([1]), "worst": np.array([0.5]), "kept_share": 0.20},
        {"setting": "D", "hits": 1, "missed": np.array([2]), "worst": np.array([0.2]), "kept_share": 0.10},
    ]
    best2 = CC.pick_mask_setting(none)
    assert best2["setting"] == "D" and best2["calibration_clean"] is False
    assert abs(best2["worst_max"] - 0.2) < 1e-12
    empty_hits = [{"setting": "E", "hits": 0, "missed": np.zeros(0), "worst": np.zeros(0), "kept_share": 1.0}]
    assert CC.pick_mask_setting(empty_hits)["calibration_clean"] is True   # no hits: nothing missed


def test_pick_level_margin_and_fallback():
    pred = np.array([math.log10(0.1) + 0.005])   # a view whose truth is rung 1
    assert abs(CC.pick_level_margin(pred, [1], LADDER, [0.0, 0.01, 0.02, 0.03], 0.02) - 0.03) < 1e-12
    assert abs(CC.pick_level_margin(pred, [-1], LADDER, [0.0, 0.01], 0.02) - 0.03) < 1e-12  # none: largest + extra


def test_pick_cache_extra_rungs():
    assert CC.pick_cache_extra_rungs([3, 2], [2, 2], [0, 1, 2, 3]) == 1
    assert CC.pick_cache_extra_rungs([5], [0], [0, 1]) == 1          # none passes: the largest choice


def test_pick_tau_half_of_clean_value_and_none():
    scores = [[0.12, 0.6]]
    need = [[1, 1]]
    fr = [[1, 1]]
    grid = [0.5, 0.3, 0.2, 0.1, 0.05, 0.02]
    tau, clean = CC.pick_tau(scores, need, fr, grid)
    assert clean is True and abs(tau - 0.05) < 1e-12
    tau2, clean2 = CC.pick_tau([[0.0, 0.0]], need, fr, grid)
    assert clean2 is False and tau2 == 0.01


def test_pick_mask_family_rules():
    rf = {"clean": True, "kept_share": 0.5, "pre_blend_ms": 100.0, "infer_ms": 1.0}
    gbt = {"clean": True, "kept_share": 0.4, "pre_blend_ms": 100.0, "infer_ms": 10.0}
    assert CC.pick_mask_family(rf, gbt) == "gbt_cell"              # 50 ms against 51 ms
    gbt_bad = dict(gbt, clean=False)
    assert CC.pick_mask_family(rf, gbt_bad) == "rf_union"          # not clean loses
    tie = dict(gbt, kept_share=0.5, infer_ms=1.0)
    assert CC.pick_mask_family(rf, tie) == "rf_union"              # a tie goes to the forest


# -- mask words and file layouts (3.4) -------------------------------------------------------------------------------

def test_pack_mask_bit_positions_and_round_trip():
    bits = np.zeros(4096, dtype=bool)
    for c in (0, 1, 63, 64, 4095):
        bits[c] = True
    words = CC.pack_mask(bits)
    assert words.shape == (64,)
    assert int(words[0]) == (1 | (1 << 1) | (1 << 63))
    assert int(words[1]) == 1
    assert int(words[63]) == 1 << 63
    assert np.array_equal(CC.unpack_mask(words, 4096), bits)
    short = np.array([True, False, True, True, False, False, False, True, False, True])
    assert np.array_equal(CC.unpack_mask(CC.pack_mask(short), 10), short)


def test_pack_unpack_tables_of_views():
    table = np.array([[True, False, False, True, False], [False, True, True, False, False]])
    words = CC.pack_mask(table)                      # (views, cells) -> (views, 64), as the flow stores them
    assert words.shape == (2, 64) and words.dtype == np.uint64
    assert np.array_equal(words[0], CC.pack_mask(table[0]))
    assert np.array_equal(CC.unpack_mask(words, 5), table)
    assert CC.unpack_mask(words[1], 5).tolist() == [False, True, True, False, False]
    assert CC.pack_mask(np.zeros((0, 7), dtype=bool)).shape == (0, 64)


def test_policy_file_layout_and_round_trip():
    pol = toy_policy()
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "policy.bin"
        digest = CC.write_policy(path, pol)
        data = path.read_bytes()
        back = CC.read_policy(path)
    # head 64 + par 32 + ladder 32 + keys 8 + rungs 8 + masks 1024 + forest 1088 + boosted 16 + level 64
    assert len(data) == 2336
    assert digest == hashlib.sha256(data).hexdigest()
    assert struct.unpack_from("<16i", data, 0) == (2301, 1, 4, 64, 3, 2, 0, 1, 3, 2, 0, 0, 0, 1, 3, 1)
    par = struct.unpack_from("<8f", data, 64)
    assert abs(par[0] - 15.0) < 1e-6 and abs(par[5] - 0.5) < 1e-6 and par[6] == 0.0
    ladder = struct.unpack_from("<8f", data, 96)
    assert abs(ladder[0] - 0.03) < 1e-7 and abs(ladder[2] - 0.1) < 1e-7 and ladder[3] == 0.0
    assert np.array_equal(back["cache_key"], pol["cache_key"])
    assert np.array_equal(back["cache_rung"], pol["cache_rung"])
    assert np.array_equal(back["cache_mask"], pol["cache_mask"])
    assert np.array_equal(back["rf"]["leaf_mask"], pol["rf"]["leaf_mask"])
    assert np.allclose(back["lvl"]["value"], np.array([0.0, -1.5, -0.9], dtype=np.float32))
    assert back["both_extra_rungs"] == 1 and back["cells"] == 4


def test_policy_writer_refuses_a_bad_child():
    pol = toy_policy()
    pol["rf"]["left"] = [0, -1, -1]          # a child that is not a later node
    try:
        CC._policy_bytes(pol)
    except ValueError:
        return
    raise AssertionError("a child id that is not later than its parent was written")


def test_oracle_round_trip_and_size():
    masks = np.array([[True, False, False, True], [False, True, False, False]])
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "oracle.bin"
        CC.write_oracle(path, [3, 9], [1, 0], masks)
        data = path.read_bytes()
        back = CC.read_oracle(path)
    assert len(data) == 16 + 16 + 8 + 2 * 512
    assert struct.unpack_from("<4i", data, 0) == (2302, 2, 64, 0)
    assert back["view_ids"].tolist() == [3, 9]
    assert back["rungs"].tolist() == [1, 0]
    assert np.array_equal(back["masks"][0], CC.pack_mask(masks[0]))
    assert np.array_equal(back["masks"][1], CC.pack_mask(masks[1]))


# -- the numpy twin of Decide (3.4) -----------------------------------------------------------------------------------

def test_reference_decide_every_arm_hit_and_miss():
    pol = toy_policy()
    fr = np.array([True, True, False, True])
    f_left = [0.0] * 8        # forest and level both go left
    f_right = [1.0] + [0.0] * 7

    d = CC.reference_decide(pol, 10, f_left, None, fr, "fixed")
    assert d["keep"].all() and d["useCells"] is False and d["hit"] == -1 and d["rung"] == -1
    assert abs(d["stopT"] - 0.03) < 1e-6

    d = CC.reference_decide(pol, 10, f_left, None, fr, "frustum")
    assert d["keep"].tolist() == [True, True, False, True] and d["useCells"] is True

    d = CC.reference_decide(pol, 10, f_left, None, fr, "cells")                  # hit: entry 0 mask
    assert d["keep"].tolist() == [True, False, False, False] and d["hit"] == 1 and abs(d["stopT"] - 0.03) < 1e-6

    d = CC.reference_decide(pol, 99, f_left, None, fr, "cells")                  # miss: forest left leaf {3}
    assert d["keep"].tolist() == [False, False, False, True] and d["hit"] == 0
    d = CC.reference_decide(pol, 99, f_right, None, fr, "cells")                 # forest right leaf {0, 3}
    assert d["keep"].tolist() == [True, False, False, True]

    d = CC.reference_decide(pol, 20, f_left, None, fr, "level")                  # hit: rung 2
    assert d["rung"] == 2 and abs(d["stopT"] - 0.1) < 1e-6 and d["useCells"] is False and d["hit"] == 1
    d = CC.reference_decide(pol, 99, f_left, None, fr, "level")                  # miss: level -1.5 gives rung 0
    assert d["rung"] == 0 and abs(d["stopT"] - 0.03) < 1e-6 and d["hit"] == 0

    d = CC.reference_decide(pol, 20, f_left, None, fr, "both")                   # rung 2 minus 1 extra
    assert d["rung"] == 1 and abs(d["stopT"] - 0.05) < 1e-6
    assert d["keep"].tolist() == [False, True, False, False]                    # {1, 2} AND the frustum

    d = CC.reference_decide(pol, 99, f_right, None, fr, "both_model")           # no lookup: forest and level answer
    assert d["hit"] == 0 and d["rung"] == 1 and abs(d["stopT"] - 0.05) < 1e-6
    assert d["keep"].tolist() == [True, False, False, True]

    oracle = {7: (1, np.array([False, False, True, False]))}
    d = CC.reference_decide(pol, 0, f_left, None, fr, "oracle_both", oracle=oracle, view_id=7)
    assert d["keep"].tolist() == [False, False, True, False] and d["rung"] == 1 and abs(d["stopT"] - 0.05) < 1e-6
    d = CC.reference_decide(pol, 0, f_left, None, fr, "oracle_both", oracle=oracle, view_id=8)
    assert d["keep"].all() and d["rung"] == 0 and abs(d["stopT"] - 0.03) < 1e-6


def test_reference_decide_rejects_unknown_kind():
    try:
        CC.reference_decide(toy_policy(), 10, [0.0] * 8, None, [True] * 4, "lean")
    except ValueError:
        return
    raise AssertionError("an arm kind outside the table was accepted")


# -- the gate rows (220's gate_row, three judged arms) ---------------------------------------------------------------

def test_arm_gate_rows_judged_separately():
    judged = {
        "cells": {"median_ratio": 0.95, "ci_hi": 0.99, "psnrs": [36.0] * 10},
        "level": {"median_ratio": 0.90, "ci_hi": 0.97, "psnrs": [36.0] * 9 + [34.0]},
        "both": {"median_ratio": 0.92, "ci_hi": 0.98, "psnrs": [36.0] * 10},
    }
    rows = CC.arm_gate_rows("bonsai", judged, 35.0)
    assert rows["both"] == {"unit": "bonsai", "median_ratio_below_1": 1.0, "ci_upper_below_1": 1.0,
                            "all_views_at_level": 1.0}
    assert rows["level"]["all_views_at_level"] == 0.0
    assert rows["cells"]["median_ratio_below_1"] == 1.0
    try:
        CC.arm_gate_rows("bonsai", {"cells": judged["cells"]}, 35.0)
    except KeyError:
        return
    raise AssertionError("a missing judged arm was accepted")


# -- the best constant (decision 397) --------------------------------------------------------------------------------

def test_pick_const_best_all_pass_gives_last_rung():
    table = np.array([[40.0, 36.0, 33.0, 31.0], [41.0, 37.0, 34.0, 32.0]])
    assert CC.pick_const_best(table, 30.5) == 3


def test_pick_const_best_one_view_failing_at_rung_three_gives_rung_two():
    # one calib view falls under the bar from rung 3 on (PSNR falls as the level loosens)
    table = np.array([[40.0, 36.0, 33.0, 31.0, 29.0, 28.0],
                      [41.0, 37.0, 34.0, 32.0, 30.0, 29.5],
                      [42.0, 38.0, 35.0, 30.0, 29.9, 29.0]])
    assert CC.pick_const_best(table, 30.5) == 2


def test_pick_const_best_nan_counts_as_failing():
    table = np.array([[40.0, 36.0, float("nan")], [41.0, 37.0, 34.0]])
    assert CC.pick_const_best(table, 30.5) == 1


def test_pick_const_best_rung_zero_failing_is_an_error():
    table = np.array([[40.0, 36.0], [29.0, 36.0]])
    try:
        CC.pick_const_best(table, 30.5)
    except ValueError:
        return
    raise AssertionError("rung 0 under the bar must raise")


def test_pick_const_best_bar_is_inclusive():
    table = np.array([[40.0, 30.5], [41.0, 30.5]])
    assert CC.pick_const_best(table, 30.5) == 1


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
    print(f"{len(tests)} tests passed")
