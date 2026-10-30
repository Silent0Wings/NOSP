"""Tests for tools/bench/gradient_level_robustness.py on a tiny synthetic v1 records.bin."""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

import numpy as np
import pytest

BENCH_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BENCH_DIR))
sys.path.insert(0, str(BENCH_DIR.parent / "training"))

import gradient_level_robustness as glr  # noqa: E402
import nosp_gradient_schema as sch  # noqa: E402

CELLS, SLOTS, LEVELS, PER_LEVEL = 2, 3, 2, 8
CN, CO = 1.0, 2.0


def _pack(path: Path, seed: int = 7) -> None:
    poses = LEVELS * PER_LEVEL
    rng = np.random.default_rng(seed)
    dt = sch._per_pose_dtype(CELLS, SLOTS)
    rec = np.zeros(poses, dtype=dt)
    for i in range(poses):
        rec["pose"]["depthLevel"][i] = i // PER_LEVEL
        rec["pose"]["pos"][i] = (1.0, 2.0, 3.0)
        rec["pose"]["poseId"][i] = i
    rec["counts"]["cullNode"] = rng.integers(1, 20, size=rec["counts"]["cullNode"].shape)
    rec["counts"]["cullObj"] = rng.integers(1, 20, size=rec["counts"]["cullObj"].shape)
    rec["overhead"]["cullNode"] = rng.integers(0, 3, size=rec["overhead"]["cullNode"].shape)
    header = struct.pack(
        sch.HEADER_FORMAT, sch.MAGIC, 1, 0, CELLS, SLOTS, poses, LEVELS, 4, 4, 1, 1,
        1.0, 1.0, CN, CO, 123, *([1.0] * sch.MAX_LEVELS),
        b"".join(f"s{i}".encode().ljust(sch.LABEL_BYTES, b"\0") for i in range(sch.MAX_SLOTS)),
        *range(sch.MAX_SLOTS), 0)
    body = header + rec.tobytes()
    path.write_bytes(body + struct.pack("<I", zlib.crc32(body) & 0xFFFFFFFF))


@pytest.fixture()
def ds(tmp_path):
    p = tmp_path / "records.bin"
    _pack(p)
    return sch.read_gradient_records(p)


def _independent_gain(ds):
    """Straight-loop re-derivation of the C++ formula."""
    pooled = np.zeros(SLOTS)
    cost = np.zeros((ds.pose_count, CELLS, SLOTS))
    for p in range(ds.pose_count):
        for c in range(CELLS):
            for s in range(SLOTS):
                n = int(ds.counts[p, c, s]["cullNode"]) + int(ds.overhead[p, c]["cullNode"])
                o = int(ds.counts[p, c, s]["cullObj"]) + int(ds.overhead[p, c]["cullObj"])
                cost[p, c, s] = CN * n + CO * o
    pooled = cost.sum(axis=(0, 1))
    gb = int(np.argmin(pooled))
    out = {}
    for lvl in range(LEVELS):
        ps = [p for p in range(ds.pose_count) if ds.poses["depthLevel"][p] == lvl]
        orc = sum(cost[p, c].min() for p in ps for c in range(CELLS))
        glo = sum(cost[p, c, gb] for p in ps for c in range(CELLS))
        out[lvl] = 100.0 * (1.0 - orc / glo)
    all_orc = sum(cost[p, c].min() for p in range(ds.pose_count) for c in range(CELLS))
    all_glo = sum(cost[p, c, gb] for p in range(ds.pose_count) for c in range(CELLS))
    return out, 100.0 * (1.0 - all_orc / all_glo)


def test_reproduction_formula(ds):
    oracle, glob, _ = glr.pose_costs(ds, "W_cull")
    gains, pooled = glr.level_gains(oracle, glob, ds.poses["depthLevel"].astype(int))
    ref, ref_pooled = _independent_gain(ds)
    for l in ref:
        assert gains[l] == pytest.approx(ref[l], abs=1e-9)
    assert pooled == pytest.approx(ref_pooled, abs=1e-9)
    assert max(gains.values()) >= 0.0


def test_reproduction_check_fails_loudly(ds):
    oracle, glob, _ = glr.pose_costs(ds, "W_cull")
    gains, pooled = glr.level_gains(oracle, glob, ds.poses["depthLevel"].astype(int))
    best = max(gains, key=gains.get)
    glr.check_reproduction(gains, pooled, best, gains[best], pooled)
    with pytest.raises(glr.ReproductionError):
        glr.check_reproduction(gains, pooled, best, gains[best] + 0.01, pooled)


def test_ci_determinism_and_shape(ds):
    a = glr.analyse(ds, B=200)
    b = glr.analyse(ds, B=200)
    assert a == b
    for lo, g, hi in zip(a["ci_lo"], a["gain"], a["ci_hi"]):
        assert lo <= hi
    assert len(a["levels"]) == LEVELS
    assert all(0.0 < p <= 1.0 for p in a["p_holm"])


def test_holm_monotone():
    adj = glr.holm(np.array([0.01, 0.04, 0.03]))
    assert adj.tolist() == pytest.approx([0.03, 0.06, 0.06])
