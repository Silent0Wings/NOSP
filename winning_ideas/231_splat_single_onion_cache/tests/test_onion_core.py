"""Idea 231 -- small deterministic tests of scripts/onion_core.py (numpy only; no scene files, no tool, no GPU, no
random draws). They prove the zone key and its domain, the three layers, the table with forced collisions and its
512-entry limit, the route choice of plan 3.4, the calibration rules of plan 2.B and decision 396, and the byte layout
of the onion file.

Run with pytest from the idea folder, or with `python tests/test_onion_core.py`.
"""
from __future__ import annotations

import hashlib
import struct
import sys
import tempfile
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_SCRIPTS = IDEA / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import onion_core as OC  # noqa: E402
import cells_core as CC  # noqa: E402  (idea 230's helpers, read only; the same module onion_core uses)

LADDER = [0.03, 0.04, 0.05, 0.065, 0.08, 0.10, 0.15, 0.20]
DOM = [8, 11, 127, 129]
AZ_BINS = 24
# four cells in a line: 0-1, 1-2, 2-3
NBR_START = np.array([0, 1, 3, 5, 6], dtype=np.int64)
NBR = np.array([1, 0, 2, 1, 3, 2], dtype=np.int64)


def _bits(words, cells=4):
    """The bool cells of a packed mask."""
    return CC.unpack_mask(np.asarray(words, dtype=np.uint64), cells).tolist()


def _pack(cells):
    """A packed mask of a bool list (4 cells unless more are given)."""
    return CC.pack_mask(np.array(cells, dtype=bool))


def test_key_packing_and_domain():
    """The five-part key: its bit layout, the round trip, the field limits, the domain and the centre look bins."""
    k = OC.make_zkey(1, 2, 3, 4, 5)
    assert k == 1 | (2 << 8) | (3 << 16) | (4 << 24) | (5 << 28)
    assert OC.zone_parts(k) == (1, 2, 3, 4, 5)
    for bad in ((0, 0, 0, 16, 0), (0, 0, 256, 8, 8), (0, -1, 0, 8, 8)):
        try:
            OC.make_zkey(*bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"a bin outside its field was accepted: {bad}")
    centre = OC.make_zkey(5, 9, 128, 8, 8)
    assert OC.in_domain(centre, DOM)
    assert not OC.in_domain(OC.make_zkey(5, 12, 128, 8, 8), DOM)      # elevation above the domain
    assert not OC.in_domain(OC.make_zkey(5, 9, 130, 8, 8), DOM)       # distance above the domain
    assert not OC.in_domain(OC.make_zkey(5, 9, 128, 7, 8), DOM)       # look bin not the centre one
    assert OC.domain_of([centre, OC.make_zkey(7, 11, 126, 8, 8)]) == [9, 11, 126, 128]


def test_nine_zones_wrap_azimuth():
    """The 9 zones of a key: the azimuth wraps, the same distance and look bins."""
    zones = OC._nine_zones(OC.make_zkey(0, 9, 128, 8, 8), AZ_BINS)
    assert len(zones) == 9
    assert OC.make_zkey(23, 8, 128, 8, 8) in zones
    assert all(OC.zone_parts(z)[2] == 128 and OC.zone_parts(z)[3:] == (8, 8) for z in zones)


def test_layer0_own_zone():
    """Layer 0: two train views of one zone give the OR of their cells, grown by the rings, at the smaller rung minus
    extra; one view alone gives no entry."""
    k = OC.make_zkey(5, 9, 128, 8, 8)
    need = np.array([[1, 0, 0, 0], [0, 0, 1, 0]], dtype=bool)
    rungs = np.array([2, 3])
    layer = OC.build_layer0([k, k], need, rungs, cell_ring=0, nbr_start=NBR_START, nbr=NBR, min_own=2, extra=1)
    assert layer["keys"].tolist() == [k] and layer["tags"].tolist() == [OC.TAG_L0]
    assert layer["rungs"].tolist() == [1] and _bits(layer["masks"][0]) == [True, False, True, False]
    assert layer["own"] == [2] and layer["zone"] == [2]
    ringed = OC.build_layer0([k, k], need, rungs, cell_ring=1, nbr_start=NBR_START, nbr=NBR, min_own=2, extra=1)
    assert _bits(ringed["masks"][0]) == [True, True, True, True]
    alone = OC.build_layer0([k], need[:1], rungs[:1], cell_ring=0, nbr_start=NBR_START, nbr=NBR, min_own=2, extra=0)
    assert alone["keys"].size == 0 and alone["masks"].shape == (0, 64)


def test_layer1_ring_merged():
    """Layer 1: the zones whose 9 zones hold at least 3 train views get an entry, with the OR of those views. Exactly
    four zones qualify for these three views (the candidate zones are enumerated from the domain)."""
    keys = [OC.make_zkey(5, 9, 128, 8, 8), OC.make_zkey(6, 9, 128, 8, 8), OC.make_zkey(5, 10, 128, 8, 8)]
    need = np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1]], dtype=bool)
    rungs = np.array([1, 2, 3])
    layer = OC.build_layer1(keys, need, rungs, cell_ring=0, nbr_start=NBR_START, nbr=NBR, az_bins=AZ_BINS,
                            min_zone=3, dom=DOM, extra=0)
    expected = sorted(OC.make_zkey(az, el, 128, 8, 8) for az, el in ((5, 9), (5, 10), (6, 9), (6, 10)))
    assert layer["keys"].tolist() == expected
    assert set(layer["tags"].tolist()) == {OC.TAG_L1}
    by_key = {int(k): i for i, k in enumerate(layer["keys"])}
    row = by_key[OC.make_zkey(5, 9, 128, 8, 8)]
    assert _bits(layer["masks"][row]) == [True, True, False, True]
    assert layer["rungs"][row] == 1 and layer["own"][row] == 1 and layer["zone"][row] == 3
    try:
        OC.build_layer1(keys, need, rungs, cell_ring=0, nbr_start=NBR_START, nbr=NBR, az_bins=AZ_BINS,
                        min_zone=3, dom=[11, 8, 127, 129], extra=0)
    except ValueError:
        pass
    else:
        raise AssertionError("an empty domain was accepted")


def test_layer2_and_merge():
    """Layer 2 is the OR of all views; the merge keeps the layer 0 entry of a zone and the layer 1 entries of the rest."""
    need = np.array([[1, 0, 0, 0], [0, 0, 1, 0]], dtype=bool)
    assert _bits(OC.pack_mask(OC.build_layer2(need, cell_ring=0, nbr_start=NBR_START, nbr=NBR))) == \
        [True, False, True, False]
    k = OC.make_zkey(5, 9, 128, 8, 8)
    l0 = OC.build_layer0([k, k], need, np.array([2, 3]), cell_ring=0, nbr_start=NBR_START, nbr=NBR, min_own=2,
                         extra=0)
    views = [OC.make_zkey(5, 9, 128, 8, 8), OC.make_zkey(6, 9, 128, 8, 8), OC.make_zkey(5, 10, 128, 8, 8)]
    l1 = OC.build_layer1(views, np.eye(4, dtype=bool)[:3], np.array([1, 2, 3]), cell_ring=0, nbr_start=NBR_START,
                         nbr=NBR, az_bins=AZ_BINS, min_zone=3, dom=DOM, extra=0)
    merged = OC.merge_layers(l0, l1)
    tags = {int(k): int(t) for k, t in zip(merged["keys"], merged["tags"])}
    assert tags[k] == OC.TAG_L0
    assert all(tags[int(x)] == OC.TAG_L1 for x in l1["keys"] if int(x) != k)
    assert merged["keys"].tolist() == sorted(merged["keys"].tolist())
    assert len(merged["keys"]) == len(l1["keys"])


def test_table_forced_collision_and_full_table():
    """Two keys that share a first slot both stay findable; a third key is not found; a write-back gives tag 3; the
    table refuses the 513th entry, and a key already stored is not written twice."""
    assert OC.slot_of(0) == 0 and OC.slot_of(1) == 632
    a = OC.make_zkey(1, 9, 128, 8, 8)
    # a second key with the same first slot: searched over the distance bin too, so one always exists
    b = next(OC.make_zkey(az, el, di, 8, 8) for di in range(100, 160) for az in range(AZ_BINS) for el in range(8, 30)
             if OC.make_zkey(az, el, di, 8, 8) != a and OC.slot_of(OC.make_zkey(az, el, di, 8, 8)) == OC.slot_of(a))
    onion = _onion([(a, 0, 0, [1, 0, 0, 0]), (b, 1, 1, [0, 1, 0, 0])])
    table = OC.table_from(onion)
    assert table["used"] == 2
    assert OC.table_find(table, a) >= 0 and OC.table_find(table, b) >= 0
    assert OC.table_find(table, a) != OC.table_find(table, b)
    c = OC.make_zkey(2, 9, 128, 8, 8)
    assert OC.table_find(table, c) == -1
    assert OC.table_store(table, c, 3, _pack([0, 0, 1, 0])) is True
    assert int(table["tag"][OC.table_find(table, c)]) == OC.TAG_WRITTEN
    assert OC.table_store(table, c, 3, _pack([0, 0, 1, 0])) is False
    dropped = OC.table_from(onion, drop_layer1=True)
    assert dropped["used"] == 1 and OC.table_find(dropped, b) == -1
    empty = OC.table_from(_onion([]))
    values = [OC.make_zkey(az, el, di, 8, 8) for az in range(AZ_BINS) for el in range(8, 30) for di in (128, 129, 130)]
    stored = 0
    for z in values[:513]:
        if OC.table_store(empty, z, 0, _pack([1, 0, 0, 0])):
            stored += 1
    assert stored == OC.STORE_LIMIT and empty["used"] == OC.STORE_LIMIT


def _onion(entries, model_ok=1, net_ok=1, l2_all=0):
    """A hand-made onion dict: entries are (zkey, tag, rung, four cell bits); keys sorted here."""
    entries = sorted(entries, key=lambda e: e[0])
    keys = np.array([e[0] for e in entries], dtype=np.uint32)
    masks = np.stack([_pack(e[3]) for e in entries]) if entries else np.zeros((0, 64), dtype=np.uint64)
    return {"cells": 4, "ladder": np.array(LADDER), "capacity": 1024,
            "model_ok": model_ok, "net_ok": net_ok, "l1_ok": 1, "l2_all": l2_all,
            "probes": [3, 3, 2], "az_step_deg": 15.0, "el_step_deg": 10.0, "dist_log_step": 0.18232156,
            "look_step_deg": 5.0, "net_tau": 0.0, "net_level_margin": 0.0,
            "dom": DOM, "extra": [0, 1, 0, 0], "l2_mask": np.zeros(64, dtype=np.uint64),
            "key": keys, "tag": np.array([e[1] for e in entries], dtype=np.int32),
            "rung": np.array([e[2] for e in entries], dtype=np.int32), "mask": masks}


def test_reference_route_every_kind_and_route():
    """The route of every arm kind for an entry of each tag, a miss, an out-of-domain key and a forced route."""
    k0 = OC.make_zkey(5, 9, 128, 8, 8)
    k1 = OC.make_zkey(6, 9, 128, 8, 8)
    miss = OC.make_zkey(7, 9, 128, 8, 8)
    out = OC.make_zkey(5, 30, 128, 8, 8)
    onion = _onion([(k0, 0, 2, [1, 0, 0, 0]), (k1, 1, 3, [0, 1, 0, 0])])
    table = OC.table_from(onion)
    r = lambda z, kind, force=-1, **kw: OC.reference_route(onion, table, z, kind, force, **kw)  # noqa: E731
    for kind in OC.ONION_KINDS:
        assert r(k0, kind) == "l0"
        assert r(out, kind) == "outside"
        assert r(OC.make_zkey(5, 9, 128, 7, 8), kind) == "outside"
    assert r(k1, "onion") == "l1" and r(k1, "onion_cold") == "l1" and r(k1, "onion_net") == "l1"
    assert r(miss, "onion") == "model" and r(miss, "onion_cold") == "model" and r(miss, "no_layers") == "model"
    assert r(miss, "onion_net") == "model"
    dropped = OC.table_from(onion, drop_layer1=True)
    assert OC.reference_route(onion, dropped, k1, "no_layers") == "model"
    no_trees = _onion([(k0, 0, 2, [1, 0, 0, 0])], model_ok=0)
    t2 = OC.table_from(no_trees)
    assert OC.reference_route(no_trees, t2, miss, "onion") == "l2"
    assert OC.reference_route(no_trees, t2, miss, "no_layers") == "outside"
    assert OC.reference_route(no_trees, t2, miss, "onion_net") == "model"
    no_net = _onion([(k0, 0, 2, [1, 0, 0, 0])], net_ok=0)
    assert OC.reference_route(no_net, OC.table_from(no_net), miss, "onion_net") == "l2"
    assert OC.reference_route(onion, table, miss, "onion", have_model=False) == "l2"
    assert OC.reference_route(onion, table, k0, "onion", 2) == "l2"
    assert OC.reference_route(onion, table, k0, "no_layers", 2) == "outside"
    assert OC.reference_route(onion, table, miss, "onion", 4) == "model"
    assert OC.reference_route(onion, table, k0, "onion", 0) == "l0"
    assert OC.reference_route(onion, table, k1, "onion", 0) == "outside"
    assert OC.reference_route(onion, table, k1, "onion", 1) == "l1"
    assert OC.reference_route(onion, table, k0, "onion", 1) == "outside"
    assert OC.reference_route(onion, table, out, "onion", 0) == "outside"
    OC.table_store(table, miss, 1, _pack([0, 0, 0, 1]))
    assert r(miss, "onion") == "written"
    try:
        OC.reference_route(onion, table, k0, "frustum")
    except ValueError:
        pass
    else:
        raise AssertionError("an unknown arm kind was accepted")


def test_rung_in_force_and_contrib_rules():
    """The calibration rules of decision 396 on hand-made numbers: rung in force, contrib_eps with 0 always left,
    the hidden contributions, and the 1 MB memory rule."""
    k0 = OC.make_zkey(5, 9, 128, 8, 8)
    l1 = {"keys": np.array([k0], dtype=np.uint32), "rungs": np.array([2], dtype=np.int32)}
    assert OC.rung_in_force([k0, OC.make_zkey(7, 9, 128, 8, 8)], l1).tolist() == [2, 0]
    assert OC.pick_contrib_eps({0.02: [31.0, 30.4], 0.01: [30.4, 31.0], 0.005: [30.6, 30.7], 0.002: [31.0],
                                0.0: [30.0]}, 30.5) == 0.005
    assert OC.pick_contrib_eps({0.02: [29.0], 0.0: [29.5]}, 30.5) == 0.0
    assert OC.pick_contrib_eps({0.02: [float("nan"), 31.0], 0.01: [31.0, 31.0]}, 30.5) == 0.01
    count, largest = OC.hidden_contrib(np.array([[1, 0, 1, 0], [0, 0, 1, 1]], dtype=bool),
                                       np.array([[0.5, 0.0, 0.0, 0.2], [0.1, 0.3, 0.0, 0.0]]))
    assert count.tolist() == [1, 2] and np.allclose(largest, [0.2, 0.3])
    assert OC.pick_zone_margin(np.array([np.log10(0.05) + 0.01]), np.array([1]), [0.03, 0.05, 0.10],
                               [0.0, 0.05, 0.1], 0.02) == 0.02
    mem = OC.memory_mb({"cells_file": 1000000, "onion_file": 500000, "model_file": 2000000, "net_file": 551428,
                        "policy230_file": 0})
    assert mem["onion_table"] == 0.537 and mem["total"] == 4.588


def test_gate_row_two_legs():
    """The gate of decision 397: three legs against const_best (the median and the upper end at or below 1.015, every
    judged view at 30 dB); the ratio against base_t03 is reported with no leg; const_fair is a note, not a leg."""
    base = {"median_ratio": 1.02, "ci_hi": 1.05}
    const = {"median_ratio": 1.0, "ci_hi": 1.015}
    ok = OC.gate_row_two("truck", base, const, [31.0, 32.0], [31.0, 30.6], 30.0, 1.015)
    assert ok["pass"] == 1.0 and ok["const_fair"] == 1.0 and ok["const_views"] == 2
    assert ok["median_ratio"] == 1.02 and ok["median_ratio_vs_const_at_most_limit"] == 1.0
    assert ok["ci_upper_vs_const_at_most_limit"] == 1.0
    slow = OC.gate_row_two("truck", base, {"median_ratio": 1.0151, "ci_hi": 1.0}, [31.0], [31.0], 30.0, 1.015)
    assert slow["pass"] == 0.0 and slow["median_ratio_vs_const_at_most_limit"] == 0.0
    assert slow["ci_upper_vs_const_at_most_limit"] == 1.0
    upper = OC.gate_row_two("truck", base, {"median_ratio": 1.0, "ci_hi": 1.016}, [31.0], [31.0], 30.0, 1.015)
    assert upper["pass"] == 0.0 and upper["ci_upper_vs_const_at_most_limit"] == 0.0
    base_slow = OC.gate_row_two("truck", {"median_ratio": 3.0, "ci_hi": 3.0}, const, [31.0], [31.0], 30.0, 1.015)
    assert base_slow["pass"] == 1.0 and base_slow["median_ratio"] == 3.0
    under = OC.gate_row_two("truck", base, const, [31.0], [29.9, 31.0], 30.0, 1.015)
    assert under["const_fair"] == 0.0 and under["const_views_at_level"] == 1 and under["pass"] == 1.0
    low_view = OC.gate_row_two("truck", base, const, [29.0], [31.0], 30.0, 1.015)
    assert low_view["all_views_at_level"] == 0.0 and low_view["pass"] == 0.0
    nan_row = OC.gate_row_two("truck", base, {"median_ratio": float("nan"), "ci_hi": 1.0}, [31.0], [31.0], 30.0, 1.015)
    assert nan_row["pass"] == 0.0


def test_pick_const_best():
    """The best constant (decision 397): the largest rung at which every calib view holds 30.5 dB; a NaN fails; rung 0
    failing is an error."""
    assert OC.pick_const_best(np.full((3, 8), 31.0), 30.5) == 7
    assert OC.pick_const_best(np.array([[31.0, 31.0, 31.0, 31.0], [32.0, 31.0, 31.0, 30.6]]), 30.5) == 3
    one_low = np.array([[31.0] * 8, [31.0, 31.0, 31.0, 30.0, 29.0, 28.0, 27.0, 26.0]])
    assert OC.pick_const_best(one_low, 30.5) == 2
    assert OC.pick_const_best(np.array([[31.0, 31.0], [31.0, float("nan")]]), 30.5) == 0
    try:
        OC.pick_const_best(np.array([[30.0, 31.0]]), 30.5)
    except ValueError:
        pass
    else:
        raise AssertionError("a table with rung 0 under the bar was accepted")


def test_ladder_policy_round_trip():
    """The ladder policy file round trips through idea 230's writer and reader with an empty cache."""
    pol = OC.ladder_policy(4, LADDER, {"az_step_deg": 15.0, "el_step_deg": 10.0,
                                        "dist_log_step": 0.18232156, "off_axis_deg": 2.5})
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "ladder.bin"
        CC.write_policy(path, pol)
        back = CC.read_policy(path)
    assert back["cells"] == 4 and back["cache_key"].size == 0 and back["mask_model"] == 0
    assert np.allclose(back["ladder"], np.array(LADDER, dtype=np.float32))
    assert np.allclose(back["lvl"]["value"], [np.log10(LADDER[0])], atol=1e-6)


def test_net_tau_rules():
    """The network threshold: the largest grid value with no missed needed cell, minus back_off; none clean is False."""
    zl = np.array([[3.0, 0.5, -9.0], [-9.0, 1.5, 0.0]])
    nd = np.array([[1, 0, 0], [0, 1, 0]], dtype=bool)
    assert OC.pick_net_tau(zl, nd, [2, 1, 0, -1, -2, -3], 1.0) == (0.0, True)
    assert OC.pick_net_tau(np.array([[-10.0, 0.0, 0.0]]), np.array([[1, 0, 0]], dtype=bool),
                           [2, 1, 0, -1, -2, -3], 1.0) == (-4.0, False)


def _onion_file_bytes_of_zero_head():
    """A file that is not an onion file (every word zero)."""
    return b"\x00" * OC.HEADER_BYTES


def test_onion_file_round_trip_and_layout():
    """The onion file: its size, its first word, the round trip of every field, and the refusals."""
    k0 = OC.make_zkey(5, 9, 128, 8, 8)
    k1 = OC.make_zkey(6, 9, 128, 8, 8)
    onion = _onion([(k0, 0, 0, [1, 0, 0, 0]), (k1, 1, 7, [0, 1, 1, 0])])
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "onion.bin"
        sha = OC.write_onion(path, onion)
        data = path.read_bytes()
        assert len(data) == OC.HEADER_BYTES + 2 * OC.ENTRY_BYTES == 1720
        assert struct.unpack("<i", data[:4])[0] == OC.ONION_MAGIC
        assert hashlib.sha256(data).hexdigest() == sha
        back = OC.read_onion(path)
        bad = Path(tmp) / "bad.bin"
        bad.write_bytes(_onion_file_bytes_of_zero_head())
        try:
            OC.read_onion(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("a file with a zero head was accepted")
    assert back["cells"] == 4 and back["capacity"] == 1024 and back["probes"] == [3, 3, 2]
    assert back["model_ok"] == 1 and back["net_ok"] == 1 and back["l1_ok"] == 1 and back["l2_all"] == 0
    assert back["dom"] == DOM and back["extra"] == [0, 1, 0, 0]
    assert back["key"].tolist() == [k0, k1] and back["tag"].tolist() == [0, 1] and back["rung"].tolist() == [0, 7]
    assert np.array_equal(back["mask"], onion["mask"])
    assert np.allclose(back["ladder"], np.array(LADDER, dtype=np.float32))
    assert abs(back["az_step_deg"] - 15.0) < 1e-6 and abs(back["dist_log_step"] - 0.18232156) < 1e-6
    with tempfile.TemporaryDirectory() as tmp:
        bad_order = dict(onion, ladder=np.array([0.05, 0.04, 0.06]))
        try:
            OC.write_onion(Path(tmp) / "x.bin", bad_order)
        except ValueError:
            pass
        else:
            raise AssertionError("a ladder that is not ascending was written")


def main() -> None:
    """Run every test_ function in this file."""
    names = [n for n in sorted(globals()) if n.startswith("test_")]
    for n in names:
        globals()[n]()
        print(f"ok {n}")
    print(f"{len(names)} tests passed")


if __name__ == "__main__":
    main()
