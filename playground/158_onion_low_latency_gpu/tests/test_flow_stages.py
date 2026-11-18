"""Idea 158: the pure logic of the new flow stages (packers, anchor share, tier statistic, A/A, holes, mask, paths, mesh order),
and one wiring test that runs the tool's time mode on a tiny synthetic scene and parses its CSV with the flow's own code.
No flow stage runs on real meshes; the wiring test is a few frames at 64 x 64, not a benchmark.
"""
from __future__ import annotations

import csv
import math
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(REPO / "playground" / "131_onion_anchor_gating" / "scripts"))

import onion_lowlat_core as C  # noqa: E402
import onion_anchor_core as Q  # noqa: E402

EXE = REPO / "build-variants" / "x158" / "bin" / "nosp_x158_onion_low_latency.exe"


def _u32(buf, off, n):
    return struct.unpack_from(f"<{n}I", buf, off), off + 4 * n


# ---- byte files ----------------------------------------------------------------------------------------------------------

def test_net158_layout_round_trip():
    rng = np.random.default_rng(3)
    w1, b1 = rng.standard_normal((8, 5)).astype(np.float32), rng.standard_normal(8).astype(np.float32)
    w2, b2 = rng.standard_normal((4, 8)).astype(np.float32), rng.standard_normal(4).astype(np.float32)
    data = C.pack_net158([(w1, b1), (w2, b2)], sigmoid=True)
    assert data[:8] == b"X158NET1"
    (layers, sig), off = _u32(data, 8, 2)
    assert (layers, sig) == (2, 1)
    dims, off = _u32(data, off, 4)
    assert dims == (5, 8, 8, 4)
    got = np.frombuffer(data, "<f4", count=8 * 5 + 8, offset=off)
    assert np.array_equal(got[:40].reshape(8, 5), w1) and np.array_equal(got[40:], b1)


def test_net158_guards():
    with pytest.raises(ValueError):          # input width must be 5
        C.pack_net158([(np.zeros((4, 3), np.float32), np.zeros(4, np.float32))], False)
    with pytest.raises(ValueError):          # layers must chain
        C.pack_net158([(np.zeros((4, 5), np.float32), np.zeros(4, np.float32)),
                       (np.zeros((2, 3), np.float32), np.zeros(2, np.float32))], False)


def test_tree158_and_mask_and_ref_and_poses_headers():
    t = C.pack_tree158([1, -1, -1], [2, -1, -1], [-1, 0, 1], [True, False])
    assert t[:8] == b"X158TRE1"
    (n, g), _ = _u32(t, 8, 2)
    assert (n, g) == (3, 2)
    m = C.pack_mask158([1, 0, 1])
    assert m[:8] == b"X158MSK1" and m[12:] == bytes([1, 0, 1])
    with pytest.raises(ValueError):
        C.pack_mask158([2])
    r = C.pack_ref158(np.array([[1, 0], [0, 1], [1, 1]], np.uint8))
    assert r[:8] == b"X158REF1" and len(r) == 8 + 8 + 6
    p = C.pack_poses158(np.zeros((2, 3)), np.ones((2, 3)))
    assert p[:8] == b"X158POS1" and len(p) == 8 + 4 + 2 * 6 * 8
    with pytest.raises(ValueError):
        C.pack_poses158(np.zeros((2, 3)), np.ones((3, 3)))


def test_store158_refuses_rows_in_empty_anchors():
    rows = np.zeros((3, 2), np.uint8)
    rows[1] = [1, 0]
    s = C.pack_store158([False, True, False], rows)
    assert s[:8] == b"X158STO1" and len(s) == 8 + 8 + 3 + 6
    rows[0] = [1, 1]
    with pytest.raises(ValueError):
        C.pack_store158([False, True, False], rows)


def test_mesh158_ranges_and_guards():
    verts = np.zeros((4, 3))
    tris = np.array([[0, 1, 2], [0, 2, 3], [1, 2, 3]], np.uint32)
    m = C.pack_mesh158(verts, tris, [0, 1, 3])
    assert m[:8] == b"X158MSH1"
    (v, t, g), _ = _u32(m, 8, 3)
    assert (v, t, g) == (4, 3, 2)
    with pytest.raises(ValueError):
        C.pack_mesh158(verts, tris, [0, 1, 2])          # does not end at T


def test_order_by_group_is_contiguous_and_stable():
    order, gfirst = C.order_by_group([1, 0, 1, 0, 2], 3)
    assert list(order) == [1, 3, 0, 2, 4]
    assert list(gfirst) == [0, 2, 4, 5]
    with pytest.raises(ValueError):
        C.order_by_group([0, 3], 3)


# ---- anchors and the gate statistic ---------------------------------------------------------------------------------------

def test_premeasured_fills_the_most_visited_anchors_only():
    ids = [4, 4, 4, 7, 7, 1]
    filled = C.premeasured_filled(ids, anchors=10, share=0.2)     # 2 anchors
    assert filled.sum() == 2 and filled[4] and filled[7]
    assert not C.premeasured_filled(ids, 10, 0.0).any()
    # an anchor no training pose visits is never pre-measured, even at share 1
    assert int(C.premeasured_filled(ids, 10, 1.0).sum()) == 3


def test_tier_ratio_worst_seed_median_and_ci():
    frames = 20
    den = np.full((3, 2, frames), 2.0)
    num = np.full((3, 2, frames), 1.0)
    num[0, 1] = 1.5                                  # mesh 0: worst seed 0.75
    r = C.tier_ratio(num, den, resamples=500, seed=1)
    assert math.isclose(r["per_mesh"][0], 0.75) and math.isclose(r["per_mesh"][1], 0.5)
    assert math.isclose(r["median"], 0.5)
    assert r["ci_lo"] <= r["median"] <= r["ci_upper"] + 1e-12
    again = C.tier_ratio(num, den, resamples=500, seed=1)
    assert again["ci_upper"] == r["ci_upper"]        # reproducible with the seed


def test_tier_ratio_guards():
    with pytest.raises(ValueError):
        C.tier_ratio(np.ones((2, 2)), np.ones((2, 2)))


def test_aa_verdict_limits():
    assert C.aa_verdict(1.001, (0.997, 1.003), 0.005, 0.0025) == "OK"
    assert C.aa_verdict(1.01, (0.997, 1.003), 0.005, 0.0025) == "INCOMPLETE"       # ratio off
    assert C.aa_verdict(1.0, (0.98, 1.02), 0.005, 0.0025) == "INCOMPLETE"          # half-width too wide


def test_hole_report_counts_only_networked_frames():
    h = C.hole_report([-1, 0, 4, 2], groups=8)
    assert h["frames_with_holes"] == pytest.approx(2 / 3)
    assert h["cell_share"] == pytest.approx((0 + 4 + 2) / 3 / 8)
    empty = C.hole_report([-1, -1], groups=8)
    assert math.isnan(empty["cell_share"])


def test_constant_mask_rule():
    vis = np.array([[1, 0, 1], [1, 0, 0], [1, 1, 0], [1, 0, 0]], bool)
    removable = np.array([True, True, False])
    m = C.constant_mask(vis, removable, share=0.5)
    # cell 0 seen on all rows (kept), cell 1 on 1 of 4 (dropped), cell 2 not removable (kept)
    assert list(m) == [1, 0, 1]
    with pytest.raises(ValueError):
        C.constant_mask(vis, removable[:2], 0.5)


def test_per_frame_mean_over_rounds():
    rows = [{"arm": "a", "round": 0, "frame": 0, "wall_ns": 10}, {"arm": "a", "round": 1, "frame": 0, "wall_ns": 30},
            {"arm": "a", "round": 0, "frame": 1, "wall_ns": 5}, {"arm": "a", "round": 1, "frame": 1, "wall_ns": 7}]
    assert list(C.per_frame_mean(rows, "a")) == [20.0, 6.0]
    with pytest.raises(ValueError):
        C.per_frame_mean(rows, "b")


# ---- the flow's helpers (imported from run_flow: its module-level config load is harmless) -------------------------------

def test_view_points_at_rig_and_camera_path_reads_one_path(tmp_path):
    import run_flow as R  # noqa: E402
    pos = np.array([[3.0, 0.0, 0.0], [0.0, 0.0, 2.0]])
    v = R._view_toward([0.0, 0.0, 0.0], pos)
    assert np.allclose(v, [[-1, 0, 0], [0, 0, -1]])
    csv_path = tmp_path / "camera_paths.csv"
    lines = ["frame,path,x,y,z"] + [f"{f},{p},{f + 0.5},{p},0.0" for p in (0, 1) for f in range(3)]
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    got = R._camera_path(csv_path, 1, 3)
    assert got.shape == (3, 3) and np.allclose(got[:, 0], [0.5, 1.5, 2.5]) and np.allclose(got[:, 1], 1)
    with pytest.raises(ValueError):
        R._camera_path(csv_path, 1, 4)


def test_read_obj_fan_triangulates_and_takes_negative_indices(tmp_path):
    import run_flow as R  # noqa: E402
    obj = tmp_path / "quad.obj"
    obj.write_text("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nf 1 2 3 4\nf -4 -3 -2\n", encoding="utf-8")
    verts, tris = R.read_obj(obj)
    assert verts.shape == (4, 3) and tris.shape == (3, 3)
    assert list(tris[0]) == [0, 1, 2] and list(tris[1]) == [0, 2, 3]
    assert list(tris[2]) == [0, 1, 2]


# ---- wiring: the tool's time mode on a tiny synthetic scene, parsed with the flow's code ------------------------------

def _tiny_inputs(d: Path, frames: int = 4):
    """An octahedron (6 vertices, 8 faces, 4 groups of 2 faces), a 5 -> 8 -> 4 sigmoid network, the anchors' envelope with no
    calibrated bin, an empty store, the fixed mask and the reference answers of the flow's rule (threshold decode)."""
    groups = 4
    verts = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], np.float64)
    faces = [(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)]
    tri_group = np.array([0, 0, 1, 1, 2, 2, 3, 3])
    order, gfirst = C.order_by_group(tri_group, groups)
    (d / "mesh.bin").write_bytes(C.pack_mesh158(verts, np.asarray(faces, np.uint32)[order], gfirst))
    rng = np.random.default_rng(7)
    layers = [(rng.standard_normal((8, 5)).astype(np.float32) * 0.5, np.zeros(8, np.float32)),
              (rng.standard_normal((groups, 8)).astype(np.float32) * 0.5, np.zeros(groups, np.float32))]
    (d / "net.bin").write_bytes(C.pack_net158(layers, sigmoid=True))
    centre, r0 = [0.0, 0.0, 0.0], 1.0
    lat = Q.anchor_lattice(centre, r0, [0.4, 0.6, 1.0, 2.0, 4.0, 8.0])
    rays = Q.split_probe_rays(40, 1)
    zeros = {"r": np.zeros((lat["pos"].shape[0], Q.BINS)), "beta": np.zeros((lat["pos"].shape[0], Q.BINS)),
             "calibrated": np.zeros((lat["pos"].shape[0], Q.BINS), bool)}
    hashes = [0] * lat["pos"].shape[0]
    (d / "env.bin").write_bytes(Q.pack_envelope(centre, r0, [0.4, 0.6, 1.0, 2.0, 4.0, 8.0], lat["dirs"], lat["pos"], lat["view"],
                                                zeros, hashes))
    assert rays["bins"].size > 0
    filled = np.zeros(lat["pos"].shape[0], bool)
    (d / "store.bin").write_bytes(C.pack_store158(filled, np.zeros((filled.size, groups), np.uint8)))
    (d / "mask.bin").write_bytes(C.pack_mask158([1, 1, 0, 1]))
    th = np.linspace(0.0, 2 * math.pi, frames, endpoint=False)
    pos = np.stack([3.0 * np.cos(th), 0.2 * np.sin(th), 3.0 * np.sin(th)], axis=1)
    view = -pos / np.linalg.norm(pos, axis=1, keepdims=True)
    (d / "poses.bin").write_bytes(C.pack_poses158(pos, view))
    (d / "ref.bin").write_bytes(C.pack_ref158(np.ones((frames, groups), np.uint8)))
    return {"groups": groups}


@pytest.mark.skipif(not EXE.exists(), reason="the tool is built by cpp/build_tool.bat (main session)")
def test_wiring_time_mode_csv_parses_with_flow_code(tmp_path):
    frames = 4
    info = _tiny_inputs(tmp_path, frames)
    prefix = tmp_path / "timing"
    arms = {"whole": "whole", "whole_b": "whole", "fixed": "fixed", "every": "every", "live": "live:4",
            "onion_pf0": "onion:0", "onion_pf1": "onion:1"}
    cmd = [str(EXE), "--mesh", str(tmp_path / "mesh.bin"), "--poses", str(tmp_path / "poses.bin"),
           "--net", str(tmp_path / "net.bin"), "--decode", "threshold:0.5", "--env", str(tmp_path / "env.bin"),
           "--store", str(tmp_path / "store.bin"), "--fallback", str(tmp_path / "mask.bin"), "--ref", str(tmp_path / "ref.bin"),
           "--unit-radius", "1", "--live-scale", "1", "--cover-rad", "0.5", "--margin", "0.01", "--prefetch-ahead", "3",
           "--fovy", "45", "--width", "64", "--height", "64", "--near", "0.01", "--far", "1000", "--warmup", "0",
           "--repeats", "1", "--order-seed", "5", "--out", str(prefix)]
    for name, spec in arms.items():
        cmd += ["--arm", f"{name}={spec}"]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=170)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    with open(prefix.with_name("timing_frames.csv"), encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert {r["arm"] for r in rows} == set(arms)
    assert len(rows) == len(arms) * frames
    for arm in arms:
        series = C.per_frame_mean(rows, arm)
        assert series.shape == (frames,) and np.all(series > 0)
    with open(prefix.with_name("timing_decisions.csv"), encoding="utf-8", newline="") as f:
        dec = list(csv.DictReader(f))
    assert {r["arm"] for r in dec} == set(arms)
    hole = C.hole_report([int(r["diff_vs_ref"]) for r in dec if r["arm"] == "every"], info["groups"])
    assert 0.0 <= hole["cell_share"] <= 1.0


# -- added 2026-11-18 (third worker): the group map, quick-mode meshes, the estimate from a quick run, the four baselines --------

OUT95 = REPO / "playground" / "_output" / "95_occlusion_mesh_size_tiers" / "full"
OUT109 = REPO / "playground" / "_output" / "109_shadow_caster_culling" / "full" / "03_tree"
OUT136 = REPO / "playground" / "_output" / "136_occlusion_node_pruning_cap_usable" / "full"


def test_csv_rows_skip_comment_lines():
    rows = C.csv_rows(["# poses=3 mesh_sha256=abc\n", "index,px\n", "0,1.5\n", "2,2.5\n"])
    assert [r["index"] for r in rows] == ["0", "2"] and rows[1]["px"] == "2.5"


def test_check_group_map_accepts_matching_counts_and_refuses_others():
    tri_group = np.array([0, 0, 1, 2, 2, 2])
    counts = C.check_group_map(tri_group, 3, [2, 1, 3], 6)
    assert list(counts) == [2, 1, 3]
    with pytest.raises(ValueError, match="entries"):
        C.check_group_map(tri_group, 3, [2, 1, 3], 7)
    with pytest.raises(ValueError, match="differ"):
        C.check_group_map(tri_group, 3, [3, 0, 3], 6)
    with pytest.raises(ValueError, match="rows"):
        C.check_group_map(tri_group, 4, [2, 1, 3], 6)
    with pytest.raises(ValueError, match=r"0\.\."):
        C.check_group_map(np.array([0, 0, 5, 2, 2, 2]), 3, [2, 1, 3], 6)


def test_select_meshes_quick_is_one_real_tier_mesh():
    order = ["T100k_1", "T100k_2", "T250k_1", "T500k_1"]
    assert C.select_meshes(order, ["T100k"], ["T100k_1"]) == ["T100k_1"]
    assert C.select_meshes(order, ["T100k", "T250k"]) == ["T100k_1", "T100k_2", "T250k_1"]
    with pytest.raises(ValueError):
        C.select_meshes(order, ["T100k"], ["T250k_1"])
    with pytest.raises(ValueError):
        C.select_meshes(order, ["T900k"])


def test_estimate_from_quick_scales_by_triangles_and_counts_every_frame():
    est = C.estimate_from_quick({"whole": 2.0e6, "onion_pf0": 3.0e6, "every": 1.0e6}, quick_triangles=1000,
                                tier_triangles={"T100k": 1000, "T250k": 2000}, jobs_per_tier={"T100k": 9, "T250k": 9},
                                frames=240, warmup=5, repeats=20, arms=7, baseline_arms=3)
    assert est["worst_arm_mean_ns"] == 3.0e6
    t100 = est["per_tier"]["T100k"]
    assert t100["triangle_scale"] == pytest.approx(1.0)
    assert t100["timed_seconds_upper"] == pytest.approx(9 * 240 * 25 * 7 * 3.0e6 * 1e-9)
    assert est["per_tier"]["T250k"]["timed_seconds_upper"] == pytest.approx(2 * t100["timed_seconds_upper"])
    assert t100["network_rows_upper"] == pytest.approx(9 * 240 * 20 * 4 * 2)
    with pytest.raises(ValueError):
        C.estimate_from_quick({}, 1000, {"T100k": 1000}, {"T100k": 9}, 240, 5, 20, 7, 3)


def test_gate_declares_four_baselines_and_row_keys():
    crits = [c.metric for c in C.GATE_SPEC.criteria]
    for b in ("whole", "fixed", "every", "live"):
        assert f"median_ratio_{b}" in crits and f"ci_upper_{b}" in crits
    assert len(crits) == 8 and C.GATE_ONION_ARM == "onion_pf0"
    ci = (0.8, 0.9)
    row = C.gate_row("T100k", {b: (0.5, ci) for b in C.GATE_BASELINES})
    assert row["ci_upper_fixed"] == 0.9 and row["median_ratio_live"] == 0.5
    with pytest.raises(ValueError):
        C.gate_row("T100k", {"whole": (0.5, ci)})
    assert "fixed" in C.GATE and "live" in C.GATE and "DECLARED" in C.GATE


def _read_group_csv(path: Path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@pytest.mark.skipif(not (OUT109 / "T100k_1" / "groups_group_of.bin").exists() or not (OUT95 / "07_prepare" / "T100k_1" / "groups.csv").exists(),
                    reason="idea 109's and idea 95's recorded outputs are not present")
def test_real_group_map_T100k_1_is_idea_95s_grouping():
    import importlib.util
    spec = importlib.util.spec_from_file_location("run_flow_158", IDEA / "scripts" / "run_flow.py")
    RF = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(RF)
    rows = _read_group_csv(OUT95 / "07_prepare" / "T100k_1" / "groups.csv")
    tri_group = np.fromfile(OUT109 / "T100k_1" / "groups_group_of.bin", "<i4").astype(np.int64)
    verts, tris = RF.read_obj(OUT95 / "04_merge" / "T100k_1.obj")
    C.check_group_map(tri_group, len(rows), [int(r["triangles"]) for r in rows], tris.shape[0])
    # the grouping itself: area-weighted centroids and areas equal groups.csv
    n = np.cross(verts[tris][:, 1] - verts[tris][:, 0], verts[tris][:, 2] - verts[tris][:, 0]).astype(np.float64)
    area = 0.5 * np.linalg.norm(n, axis=1)
    cen = verts[tris].astype(np.float64).mean(axis=1)
    A = np.zeros(len(rows))
    np.add.at(A, tri_group, area)
    S = np.zeros((len(rows), 3))
    np.add.at(S, tri_group, cen * area[:, None])
    cen_g = S / A[:, None]
    csv_c = np.array([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows])
    assert np.abs(cen_g - csv_c).max() < 1e-3
    assert np.abs(A - np.array([float(r["area"]) for r in rows])).max() < 1e-3 * max(A.max(), 1.0)
    assert len(rows) == int(np.load(OUT136 / "03_tree" / "T100k_1" / "tree.npz")["removable"].size)


@pytest.mark.skipif(not (OUT136 / "04_labels" / "T100k_1" / "train_rows.txt").exists(), reason="idea 136's recorded labels are not present")
def test_train_rows_index_the_poses_csv_index_column():
    import importlib.util
    spec = importlib.util.spec_from_file_location("run_flow_158b", IDEA / "scripts" / "run_flow.py")
    RF = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(RF)
    minfo = {"train_poses": (OUT95 / "05_costs" / "T100k_1" / "poses.csv").relative_to(REPO).as_posix(),
             "rows_train": (OUT136 / "04_labels" / "T100k_1" / "train_rows.txt").relative_to(REPO).as_posix()}
    pos = RF._train_positions({"mesh_info": minfo})
    assert pos.shape == (1224, 3)


def test_full_estimate_refuses_without_a_completed_quick_run(tmp_path, monkeypatch):
    import importlib.util
    from types import SimpleNamespace
    spec = importlib.util.spec_from_file_location("run_flow_158c", IDEA / "scripts" / "run_flow.py")
    RF = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(RF)
    import flow_common as fc
    from pipeline import Incomplete
    monkeypatch.setattr(fc, "output_root", lambda idea, mode: tmp_path)   # no quick state.json there
    ctx = SimpleNamespace(p={"seeds": [1337], "tiers": ["T100k"], "warmup": 5, "repeats": 20, "quick_mode": False},
                          stage_dir=tmp_path)
    with pytest.raises(Incomplete, match="quick run"):
        RF.estimate_stage().fn(ctx)
