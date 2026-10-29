"""Model 4 (structure selector): records.bin reader, expected-cost loss, training, Gate 1 refusal, ONNX parity.

The synthetic records.bin is packed here with struct, field by field, from the
layout in src/tools/PartitionerGradientMain.cpp (RecordHeader / PoseRecordDisk /
CellCountsDisk / CellLabelDisk, pack(1)); the reader is never used to build it.
C = 2 cells, n = 4 slots (slot 3 has all-zero counters = uncounted), 3 depth levels.
Tiny data only.
"""
from __future__ import annotations

import json
import struct
import zlib
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")

import nosp_gradient_schema as gs  # noqa: E402
import train_model4 as tm  # noqa: E402
import export_model4_onnx as em  # noqa: E402
from nosp_train import model4_structure_selector as m4  # noqa: E402

C, N, LEVELS, P = 2, 4, 3, 30
CT, CI, CN, CO = 1.0, 2.0, 0.5, 1.5


def _poses():
    rng = np.random.default_rng(7)
    pos = rng.uniform(-2, 2, size=(P, 3)).astype(np.float32)
    return pos, np.zeros((P, 3), np.float32), (np.arange(P) % LEVELS).astype(np.uint8)


def _counts(pos):
    """[P, C, N, 4] (rayNode, rayTri, cullNode, cullObj); winner of cell c depends on pos.x sign."""
    cnt = np.zeros((P, C, N, 4), np.uint64)
    for p in range(P):
        for c in range(C):
            win = (0 if pos[p, 0] > 0 else 1) if c == 0 else (2 if pos[p, 1] > 0 else 1)
            for s in range(3):
                base = 100 + 50 * (s != win) + 7 * s
                cnt[p, c, s] = (base, base, base, base)
    return cnt


def write_records(path: Path, *, corrupt_crc=False, magic=b"NSPGRD01") -> bytes:
    pos, tgt, depth = _poses()
    cnt = _counts(pos)
    ovh = np.full((P, C, 4), 3, np.uint64)

    def cost(p, c, s, ray):
        n, t = (cnt[p, c, s, 0] + ovh[p, c, 0], cnt[p, c, s, 1] + ovh[p, c, 1]) if ray else \
               (cnt[p, c, s, 2] + ovh[p, c, 2], cnt[p, c, s, 3] + ovh[p, c, 3])
        return (CT * n + CI * t) if ray else (CN * n + CO * t)

    labels = b"".join(name.ljust(48, b"\0") for name in
                      [b"bvh", b"octree", b"grid", b"uncounted"] + [b""] * 12)
    head = struct.pack("<8s10I4dQ8f768s16HH", magic, 1, 0, C, N, P, LEVELS, 8, 4, 1, 4,
                       CT, CI, CN, CO, 0xDEADBEEFCAFE, 0.4, 1.0, 8.0, 0, 0, 0, 0, 0, labels,
                       *range(16), 0)
    body = b""
    for p in range(P):
        body += struct.pack("<7fBBHI", *pos[p], *tgt[p], 1.5, int(depth[p]), p % 2, p % 4, p)
        for c in range(C):
            for s in range(N):
                body += struct.pack("<4Q", *[int(v) for v in cnt[p, c, s]])
        for c in range(C):
            body += struct.pack("<4Q", *[int(v) for v in ovh[p, c]])
        for ray in (True, False):
            for c in range(C):
                costs = [cost(p, c, s, ray) for s in range(3)]
                w = int(np.argmin(costs))
                body += struct.pack("<HIfd", w, 1 << w, 10.0, costs[w])
    raw = head + body
    crc = zlib.crc32(raw) & 0xFFFFFFFF
    if corrupt_crc:
        crc ^= 1
    path.write_bytes(raw + struct.pack("<I", crc))
    return raw


@pytest.fixture()
def rec(tmp_path):
    write_records(tmp_path / "records.bin")
    return tmp_path


# ------------------------------------------------------------------ reader

def test_reader_round_trip(rec):
    ds = gs.read_gradient_records(rec)  # directory form
    assert (ds.cell_count, ds.slot_count, ds.pose_count, ds.level_count) == (C, N, P, LEVELS)
    assert ds.variant_name == "whole-view"
    assert ds.weights == {"ct": CT, "ci": CI, "cn": CN, "co": CO}
    assert ds.mesh_hash == 0xDEADBEEFCAFE
    assert ds.slot_labels[:4] == ("bvh", "octree", "grid", "uncounted")
    pos, _, depth = _poses()
    np.testing.assert_array_equal(ds.poses["pos"], pos)
    np.testing.assert_array_equal(ds.poses["depthLevel"], depth)
    assert list(ds.poses["poseId"]) == list(range(P))
    # costs recomputed from the raw counters reproduce the stored oracle costs and winners
    for wl, lab in (("W_ray", ds.ray_labels), ("W_cull", ds.cull_labels)):
        costs = ds.costs(wl)
        np.testing.assert_array_equal(costs[..., :3].argmin(-1), lab["winner"])
        np.testing.assert_allclose(costs[..., :3].min(-1), lab["oracleCost"])
        np.testing.assert_array_equal(ds.winners(wl), lab["winner"])
    assert list(ds.valid_slot_mask()) == [True, True, True, False]


def test_itemsize_matches_cpp_structs():
    assert struct.calcsize(gs.HEADER_FORMAT) == gs.HEADER_SIZE == 922
    assert gs.POSE_DTYPE.itemsize == 36
    assert gs.COUNTS_DTYPE.itemsize == 32
    assert gs.LABEL_DTYPE.itemsize == 18


def test_reader_rejects_crc_magic_and_truncation(tmp_path):
    write_records(tmp_path / "records.bin", corrupt_crc=True)
    with pytest.raises(gs.GradientFormatError, match="CRC"):
        gs.read_gradient_records(tmp_path)
    write_records(tmp_path / "records.bin", magic=b"NSPGRD99")
    with pytest.raises(gs.GradientFormatError, match="magic"):
        gs.read_gradient_records(tmp_path)
    write_records(tmp_path / "records.bin")
    raw = (tmp_path / "records.bin").read_bytes()
    (tmp_path / "records.bin").write_bytes(raw[:-40])
    with pytest.raises(gs.GradientFormatError):
        gs.read_gradient_records(tmp_path)


# ------------------------------------------------------------------ loss

def test_shapes_mask_and_loss_minimal_at_oracle(rec):
    ds = gs.read_gradient_records(rec)
    data = tm.prepare(ds, "W_ray", {}, False)
    reg = torch.from_numpy(data["regret"])
    assert reg.shape == (P, C, N)
    mask = torch.from_numpy(data["valid"])
    model = m4.Model4(C, N, LEVELS, data["pos_scale"], data["valid"])
    logits = model(torch.from_numpy(data["pose"]), torch.from_numpy(data["depth"]))
    assert logits.shape == (P, C, N)
    # the uncounted slot is never selected, even with huge raw logits
    assert not (model.slot_bias[:, 3] > -1).any()
    oracle = reg.argmin(-1)
    assert (oracle < 3).all()
    perfect = torch.nn.functional.one_hot(oracle, N).float() * 50.0
    l_oracle = float(m4.expected_cost_loss(perfect, reg, mask))
    assert l_oracle == pytest.approx(0.0, abs=1e-6)
    uniform = float(m4.expected_cost_loss(torch.zeros(P, C, N), reg, mask))
    assert uniform > l_oracle
    rng = np.random.default_rng(0)
    for _ in range(20):
        rand = torch.from_numpy(rng.standard_normal((P, C, N)).astype(np.float32)) * 3
        assert float(m4.expected_cost_loss(rand, reg, mask)) >= l_oracle - 1e-9
    # masked slot gets no probability mass even if its logit is huge
    big = perfect.clone()
    big[..., 3] = 1e6
    assert float(m4.expected_cost_loss(big, reg, mask)) == pytest.approx(0.0, abs=1e-6)


def test_loss_matches_hand_value():
    reg = torch.tensor([[[0.0, 1.0, 3.0]]])
    logits = torch.zeros(1, 1, 3)
    assert float(m4.expected_cost_loss(logits, reg)) == pytest.approx(4.0 / 3.0, rel=1e-6)


def test_normalized_costs_oracle_is_zero():
    c = np.array([[[4.0, 2.0, 6.0]]])
    r = m4.normalized_costs(c, np.array([True, True, True]))
    assert r[0, 0, 1] == 0.0 and (r >= 0).all()


# ------------------------------------------------------------------ training

def test_deterministic_training_and_learns(rec):
    ds = gs.read_gradient_records(rec)
    data = tm.prepare(ds, "W_ray", {}, False)
    kw = dict(cells=C, slots=N, levels=LEVELS, epochs=60, batch=8, hidden=16)
    a = tm.train_one(data, "interleaved", 3, **kw)
    b = tm.train_one(data, "interleaved", 3, **kw)
    c = tm.train_one(data, "interleaved", 4, **kw)
    assert a["weights_sha256"] == b["weights_sha256"]
    assert a["weights_sha256"] != c["weights_sha256"]
    assert a["history"][-1]["train_loss"] < a["history"][0]["train_loss"]
    for split in m4.SPLITS:
        r = tm.train_one(data, split, 0, **{**kw, "epochs": 2})
        assert r["train_count"] > 0 and r["val_count"] > 0


def test_realized_metrics_ignore_uncounted_slots():
    # One pose, one cell, slots: 100, 90, 0 (slot 2 uncounted -> invalid).
    # Oracle over valid slots = 90; global best slot 0 = 100; pick slot 1 = 90.
    import torch
    costs = np.array([[[100.0, 90.0, 0.0]]])
    valid = np.array([True, True, False])
    logits = torch.tensor([[[0.0, 1.0, 5.0]]])  # slot 2 scores highest but the
    logits[..., 2] = -1e9                        # graph masks it with a bias
    m = tm.realized_metrics(logits, costs, 0, valid)
    assert m["oracle_gain_vs_global_best_pct"] == pytest.approx(10.0)
    assert m["realized_gain_vs_global_best_pct"] == pytest.approx(10.0)
    assert m["regret_vs_oracle_pct"] == pytest.approx(0.0)


def test_ablations_prepare(rec):
    ds = gs.read_gradient_records(rec)
    base = tm.prepare(ds, "W_ray", {}, False)
    nolook = tm.prepare(ds, "W_ray", {}, True)
    assert len(nolook["pose"]) == int((ds.poses["lookOffsetIdx"] == 0).sum()) < len(base["pose"])
    scaled = tm.prepare(ds, "W_ray", tm.parse_weight_scales(["ci=10"]), False)
    assert not np.allclose(scaled["costs"], base["costs"])
    with pytest.raises(ValueError):
        tm.parse_weight_scales(["bogus=1"])


# ------------------------------------------------------------------ Gate 1

def _verdict(tmp_path, verdict, gain, idea="10_partitioner_gradient_whole_view"):
    f = tmp_path / "verdict.json"
    f.write_text(json.dumps({"idea": idea, "verdict": verdict,
                             "key_metrics": {"netGainPct_pooled_W_ray": 0.0,
                                             "netGainPct_pooled_W_cull": gain}}), encoding="utf-8")
    return f


def test_gate1_check(tmp_path):
    ok = m4.check_gate1(_verdict(tmp_path, "PASS", 2.0), "whole-view", "W_cull")
    assert ok.ok
    assert not m4.check_gate1(_verdict(tmp_path, "PASS", 0.84), "whole-view", "W_cull").ok
    assert not m4.check_gate1(_verdict(tmp_path, "PASS", 2.0), "whole-view", "W_ray").ok
    assert not m4.check_gate1(_verdict(tmp_path, "FAIL", 2.0), "whole-view", "W_cull").ok
    assert not m4.check_gate1(_verdict(tmp_path, "PASS", 2.0), "mesh-chunks", "W_cull").ok
    assert not m4.check_gate1(tmp_path / "missing.json", "whole-view", "W_cull").ok
    # json accepts NaN; a NaN gain must refuse, not pass.
    assert not m4.check_gate1(_verdict(tmp_path, "PASS", float("nan")), "whole-view", "W_cull").ok
    rules = tmp_path / "gate1_rules.json"
    rules.write_text(json.dumps({"variant": "whole-view", "survivingWorkloads": ["W_cull"],
                                 "allNothingToLearn": False}), encoding="utf-8")
    assert m4.check_gate1(rules, "whole-view", "W_cull").ok
    assert not m4.check_gate1(rules, "whole-view", "W_ray").ok


def test_train_cli_refuses_nothing_to_learn(rec, tmp_path, capsys):
    verdict = _verdict(tmp_path, "FAIL", 0.84)
    out = tmp_path / "out"
    args = ["--dataset", str(rec), "--gate1-verdict", str(verdict), "--variant", "whole-view",
            "--workload", "W_ray", "--out", str(out), "--seeds", "0", "--splits", "interleaved",
            "--epochs", "2", "--hidden", "8"]
    assert tm.main(args) == 3
    assert "REFUSED" in capsys.readouterr().err
    assert not out.exists()  # nothing trained, nothing written
    assert tm.main(args + ["--force"]) == 2  # no reason
    assert tm.main(args + ["--force", "--force-reason", "unit test: plumbing only"]) == 0
    rec_json = json.loads((out / tm.OVERRIDE_NAME).read_text(encoding="utf-8"))
    assert rec_json["reason"] == "unit test: plumbing only"
    ck = torch.load(out / "interleaved" / "seed0" / tm.CHECKPOINT_NAME, map_location="cpu", weights_only=True)
    assert "plumbing only" in ck["gate_override"]


# ------------------------------------------------------------------ export

def test_export_and_ort_parity(rec, tmp_path):
    pytest.importorskip("onnx")
    ort = pytest.importorskip("onnxruntime")
    verdict = _verdict(tmp_path, "PASS", 2.0)
    out = tmp_path / "out"
    assert tm.main(["--dataset", str(rec), "--gate1-verdict", str(verdict), "--variant", "whole-view",
                    "--workload", "W_cull", "--out", str(out), "--seeds", "0", "--splits", "interleaved",
                    "--epochs", "2", "--hidden", "8"]) == 0
    ckpt = out / "interleaved" / "seed0" / tm.CHECKPOINT_NAME
    onnx_path = tmp_path / "m4.onnx"
    assert em.main(["--checkpoint", str(ckpt), "--dataset", str(rec), "--out", str(onnx_path)]) == 0

    from onnx_provenance import read_onnx_provenance
    props = read_onnx_provenance(onnx_path)
    assert props["nosp.model4.version"] == "1"
    assert props["nosp.model4.workload"] == "W_cull"
    assert props["nosp.model4.slots"] == str(N)
    assert json.loads(props["nosp.model4.slot_mask"]) == [1, 1, 1, 0]
    assert props["nosp.dataset_sha256"] == gs.read_gradient_records(rec).sha256

    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    assert [i.name for i in sess.get_inputs()] == ["camera_pose", "depth_level"]
    x = np.random.default_rng(1).standard_normal((5, 7)).astype(np.float32)
    d = np.array([[0], [1], [2], [0], [1]], np.float32)
    got = sess.run(["structure_logits"], {"camera_pose": x, "depth_level": d})[0]
    assert got.shape == (5, C, N)
    assert (got.argmax(-1) < 3).all()  # masked slot never selected

    # an unbound dataset is refused
    other = tmp_path / "other"
    other.mkdir()
    raw = write_records(other / "records.bin")
    data = bytearray(other.joinpath("records.bin").read_bytes())
    data[-5] ^= 0xFF  # change a payload byte, then fix the CRC
    data[-4:] = struct.pack("<I", zlib.crc32(bytes(data[:-4])) & 0xFFFFFFFF)
    other.joinpath("records.bin").write_bytes(bytes(data))
    assert em.main(["--checkpoint", str(ckpt), "--dataset", str(other), "--out", str(tmp_path / "x.onnx")]) == 2
