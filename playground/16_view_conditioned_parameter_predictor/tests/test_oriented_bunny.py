"""
Unit tests for scripts/oriented_bunny.py (idea 16 bunny five-baseline flow) on a tiny
synthetic .nospds + .nospfam fixture. Nothing here runs the flow, nosp_datagen or
nosp_pred_eval.

Run from the repository root:

    tools\\training\\.venv\\Scripts\\python -m pytest playground/16_view_conditioned_parameter_predictor/tests -q
"""
from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
ROOT = IDEA.parents[1]
for p in (IDEA / "scripts", ROOT / "playground" / "_shared", ROOT / "tools" / "training"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import oriented_bunny as OB  # noqa: E402
import family_root as F  # noqa: E402
from nosp_family_schema import (CURRENT_VERSION, DESCRIPTOR_FORMAT, HEADER_FORMAT, MAGIC,  # noqa: E402
                                SUMMARY_FORMAT)
from nosp_schema import DATASET_RECORD_DTYPE, write_nosp_dataset  # noqa: E402

N_VIEWS = 12
OFFSETS = 25


def _fixture(tmp_path: Path):
    """12 views on two shells; view v's best candidate is normal (v * 5) % 21, offset index
    v % 25. Returns (dataset path, expected normal idx, expected t)."""
    rec = np.zeros(N_VIEWS, dtype=DATASET_RECORD_DTYPE)
    theta = np.linspace(0.0, 2.0 * np.pi, N_VIEWS, endpoint=False)
    radius = np.where(np.arange(N_VIEWS) % 2 == 0, 1.0, 2.0)
    rec["pose"]["posX"] = radius * np.cos(theta)
    rec["pose"]["posY"] = 0.3 * radius
    rec["pose"]["posZ"] = radius * np.sin(theta)
    rec["pose"]["rotW"] = 1.0
    rec["pose"]["fov"] = 45.0
    rec["pose"]["viewpointId"] = np.arange(N_VIEWS, dtype=np.uint32)
    rec["sahCost"] = 10.0
    rec["bestCost"] = 9.0
    ds = tmp_path / "toy.nospds"
    write_nosp_dataset(str(ds), rec)

    candidates = 21 * OFFSETS
    normal = (np.arange(N_VIEWS) * 5) % 21
    kt = np.arange(N_VIEWS) % OFFSETS
    t = np.array([OB.T_LO + (OB.T_HI - OB.T_LO) * k / (OFFSETS - 1) for k in kt], dtype=np.float32)
    payload = bytearray(struct.pack(DESCRIPTOR_FORMAT, 3, b"free_oriented".ljust(32, b"\0"),
                                    candidates, 0, b"\0" * 6))
    for v in range(N_VIEWS):
        payload += struct.pack("<I", v)
        costs = np.full(candidates, 9.5, dtype="<f4")
        costs[normal[v] * OFFSETS + kt[v]] = 7.0
        payload += costs.tobytes()
        payload += struct.pack(SUMMARY_FORMAT, float(normal[v]), float(t[v]), 0.0, 0.0,
                               int(normal[v] * OFFSETS + kt[v]), 7.0, 30.0, 0, 1, b"\0" * 3)
    header = struct.pack(HEADER_FORMAT, MAGIC, CURRENT_VERSION, 1, N_VIEWS,
                         zlib.crc32(bytes(payload)) & 0xFFFFFFFF, b"\0" * 12)
    Path(str(ds) + ".nospfam").write_bytes(header + bytes(payload))
    return ds, normal, t


# -- normals -------------------------------------------------------------------------------

def test_icosphere_counts_and_order():
    n = OB.icosphere_normals(1)
    assert n.shape == (21, 3) and n.dtype == np.float32
    assert OB.icosphere_normals(0).shape == (9, 3)
    assert OB.icosphere_normals(2).shape == (81, 3)
    np.testing.assert_allclose(np.linalg.norm(n, axis=1), 1.0, atol=1e-6)
    rows = [tuple(r) for r in n.astype(np.float64)]
    assert rows == sorted(rows)                       # lexicographic, as IcosphereHemisphere sorts
    for axis in np.eye(3, dtype=np.float32):          # the world axes are family-3 normals
        assert np.any(np.all(np.abs(n - axis) < 1e-6, axis=1))
    # antipode-free: no two normals are (anti)parallel
    dots = np.abs(n.astype(np.float64) @ n.T.astype(np.float64))
    np.fill_diagonal(dots, 0.0)
    assert dots.max() < 1.0 - 1e-6


def test_snap_is_exact_and_sign_symmetric():
    n = OB.icosphere_normals()
    np.testing.assert_array_equal(OB.snap_normals(n, n), np.arange(21))
    np.testing.assert_array_equal(OB.snap_normals(-n, n), np.arange(21))
    noisy = n + 0.02 * np.cos(np.arange(63, dtype=np.float32)).reshape(21, 3)
    np.testing.assert_array_equal(OB.snap_normals(3.0 * noisy, n), np.arange(21))


# -- labels -> targets ---------------------------------------------------------------------------

def test_targets_come_from_the_nospfam_labels(tmp_path):
    ds, normal, t = _fixture(tmp_path)
    lab = F.load_labels(ds, F.FREE_ORIENTED)
    n = OB.icosphere_normals()
    tg = OB.oriented_targets(lab, n)
    np.testing.assert_array_equal(tg["normal"], n[normal])
    np.testing.assert_allclose(tg["offset"][:, 0], t, atol=1e-7)
    assert tg["offset"].shape == (N_VIEWS, 1) and np.all(tg["split"] == 1.0)
    with pytest.raises(ValueError):
        OB.oriented_targets(lab, n[:5])               # label index outside the normal list


def test_split_restricted_to_valid_views(tmp_path):
    ds, _, _ = _fixture(tmp_path)
    lab = F.load_labels(ds, F.FREE_ORIENTED)
    s = F.splits_for(lab, "interleaved")
    assert set(s) == {"train", "val", "test"}
    assert sorted(s["train"] + s["val"] + s["test"]) == list(range(N_VIEWS))


# -- features, pairs, decode -------------------------------------------------------------------------

def test_view_features_use_the_existing_encoder(tmp_path):
    import view_parameter_predictor as vpp
    ds, _, _ = _fixture(tmp_path)
    lab = F.load_labels(ds, F.FREE_ORIENTED)
    verts = np.array([[0, 0, 0], [1, 0, 0], [0, 2, 0], [0, 0, 3], [1, 1, 1]], dtype=np.float32)
    geom = vpp.compute_geometry_descriptors(verts)
    target = np.array([0.1, 0.2, 0.3], dtype=np.float32)
    f = OB.view_features(lab.records, target, geom)
    assert f.shape == (N_VIEWS, vpp.INPUT_FEATURE_DIM) and np.all(np.isfinite(f))
    pose = lab.records["pose"][4]
    ref = vpp.encode_features(np.array([pose["posX"], pose["posY"], pose["posZ"]], np.float32), target,
                              np.array(OB.WORLD_UP, np.float32), 45.0, geom)
    np.testing.assert_array_equal(f[4], ref)
    assert not np.allclose(f[0], f[1])                # different poses -> different features


def test_aabb_center():
    prov = {"aabb_min_x": -1.0, "aabb_max_x": 3.0, "aabb_min_y": 0.0, "aabb_max_y": 2.0,
            "aabb_min_z": -4.0, "aabb_max_z": -2.0}
    np.testing.assert_allclose(OB.aabb_center(prov), [1.0, 1.0, -3.0])


def test_neighbour_pairs_stay_in_the_shell():
    d = np.array([[1, 0, 0], [0.99, 0.14, 0], [0, 1, 0], [0.0, 0.99, 0.14], [1, 0.05, 0]], dtype=np.float64)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    shell = np.array([0, 0, 0, 0, 1])
    pairs = OB.neighbour_pairs(d, shell, [0, 1, 2, 3, 4])
    assert list(pairs) == [1, 0, 3, 2, 4]             # view 4 is alone in its shell -> itself
    assert list(OB.neighbour_pairs(d, shell, [0, 2])) == [2, 0]   # only members compete


def test_decode_rows_snap_and_clip():
    n = OB.icosphere_normals()
    out = {"normal": np.stack([-n[7], n[0] * 0.5, n[20] + 0.01]).astype(np.float32),
           "offset": np.array([[0.5], [0.0], [1.0]], np.float32),
           "split_prob": np.ones((3, 1), np.float32)}
    rows = OB.decode_rows(out, [10, 11, 12], n)
    assert [r[:3] for r in rows] == [[10, 3, 7], [11, 3, 0], [12, 3, 20]]
    assert [r[3] for r in rows] == pytest.approx([0.5, OB.T_LO, OB.T_HI])
    assert all(r[4:] == [0.0, 0.0] for r in rows)


# -- training -----------------------------------------------------------------------------------------------

def test_train_proposal_reduces_loss_on_a_separable_toy():
    pytest.importorskip("torch")
    gen = np.random.default_rng(0)
    x = 0.05 * gen.normal(size=(48, 30)).astype(np.float32)
    x[:, 0] = np.where(np.arange(48) % 2 == 0, 1.0, -1.0)   # the class, plus small noise elsewhere
    n = OB.icosphere_normals()
    cls = (x[:, 0] > 0).astype(np.int64) * 7 + 2       # two normals, decided by feature 0
    tg = {"normal": n[cls], "offset": (0.3 + 0.4 * (x[:, 0:1] > 0)).astype(np.float32),
          "split": np.ones((48, 1), np.float32)}
    train, val = np.arange(0, 36), np.arange(36, 48)
    pair_of = np.arange(48)
    dirs = np.stack([x[:, 0], x[:, 1], x[:, 2]], axis=1)
    pair_of[train] = OB.neighbour_pairs(dirs / np.linalg.norm(dirs, axis=1, keepdims=True),
                                        np.zeros(48, int), train)
    model, s = OB.train_proposal(x, tg, train, val, pair_of, seed=3, epochs=60, batch=12)
    assert s["history"][-1]["train_loss"] < s["history"][0]["train_loss"]
    assert s["val_snapped_normal_acc"] >= 0.75 and np.isfinite(s["val_offset_mae"])
    assert s["train_views"] == 36 and s["val_views"] == 12
