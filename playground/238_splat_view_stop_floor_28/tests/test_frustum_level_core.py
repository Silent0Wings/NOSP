"""Unit tests for idea 238's copy of frustum_level_core helpers."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
PARENT_SCRIPTS = IDEA.parent / "230_splat_cells_view_stop" / "scripts"
for p in (str(SCRIPTS), str(PARENT_SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

import cells_core as CC  # noqa: E402
import frustum_level_core as FLC  # noqa: E402


def test_all_ones_mask_and_identity_rf(tmp_path):
    cells = 256
    packed = FLC.all_ones_mask(cells)
    assert packed.shape == (1, CC.MASK_WORDS)
    unpacked = CC.unpack_mask(packed, cells)
    assert unpacked.shape == (1, cells)
    assert bool(np.all(unpacked))

    rf = FLC.identity_rf(cells)
    gbt = FLC.dummy_gbt(cells)
    lvl = {"roots": np.array([0], np.int32), "feature": np.array([-1], np.int32),
           "thr": np.array([0.0], np.float32), "left": np.array([-1], np.int32),
           "right": np.array([-1], np.int32), "value": np.array([-1.0], np.float32)}
    cache = FLC.build_level_cache([10, 10, 10], [3, 4, 5], cells=cells, zone_ring=0, az_bins=24, min_views=3,
                                  extra_rungs=0)
    assert cache["keys"].tolist() == [10]
    assert cache["rungs"].tolist() == [3]

    pol_path = tmp_path / "policy.bin"
    CC.write_policy(str(pol_path), {
        "cells": cells, "ladder": [0.03, 0.04, 0.05, 0.065, 0.08, 0.10, 0.15, 0.20],
        "az_step_deg": 15.0, "el_step_deg": 10.0, "dist_log_step": 0.18232156, "off_axis_deg": 2.5,
        "level_margin": 0.02, "gbt_tau": 0.0, "mask_model": 0, "both_extra_rungs": 0, "lvl_mode": 0,
        "cache_key": cache["keys"], "cache_rung": cache["rungs"], "cache_mask": cache["masks"],
        "rf": rf, "gbt": gbt, "lvl": lvl,
    })
    info = FLC.verify_all_ones_policy(pol_path, cells)
    assert info["all_ones_ok"] is True
    assert info["entries"] == 1
    assert info["rf_leaves"] == 1


def test_pick_level_cache_prefers_clean_higher_hit_rate():
    k0 = CC._make_key(0, 10, 128, 0)
    k1 = CC._make_key(1, 10, 128, 0)  # neighbor of k0
    k2 = CC._make_key(10, 10, 128, 0)
    # Train has 2 views in k0 and 2 views in k1 (neither hits min_views=3 alone, together at ring=1 they have 4).
    tr_k = [k0, k0, k1, k1, k2, k2, k2]
    tr_r = [4, 5, 3, 4, 2, 3, 4]
    # Calib has one view in k0 (rung 3) and one in k2 (rung 2).
    ca_k = [k0, k2]
    ca_r = [3, 2]
    picked = FLC.pick_level_cache(tr_k, tr_r, ca_k, ca_r, cells=256, zone_rings=[0, 1], az_bins=24, min_views=3,
                                  extra_choices=[0, 1, 2, 3])
    assert picked["zone_ring"] == 1
    assert picked["calib_clean"] is True
    assert picked["calib_hit_rate"] == 1.0
    assert picked["extra_rungs"] == 0
