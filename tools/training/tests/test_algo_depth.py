"""Algorithm + split-depth model (plan "Model 5" of partitioner-gradient-algorithm-depth).

NOT the idea-26 swap scheduler (tests/test_model5.py). The synthetic records v2 file is
packed here with struct from the layout in nosp_gradient_schema / GradientRecordsV2.hpp.
Tiny data only; nothing here trains on real data.

Entrants (ids 0, 2, 5), ladders of length 3 / 2 / 2, pair slots in (entrant, rung) order:
    slot 0..2 = (id0, r0..r2)   slot 3..4 = (id2, r0..r1)   slot 5 = (id5, r0)
    slot 6 = (id5, r1) never counted (all-zero counters) -> invalid, masked
C = 2 cells, n = 7 slots, E = 3, R = 3, 3 distance levels, P = 30 poses.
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
import train_algo_depth as ta  # noqa: E402
import export_algo_depth_onnx as ea  # noqa: E402
from nosp_train import model_algo_depth as md  # noqa: E402

C, N, E, R, LEVELS, P = 2, 7, 3, 3, 3, 30
CT, CI, CN, CO = 1.0, 2.0, 0.5, 1.5
ENTRANT_IDS = [0, 2, 5]
LADDER = [3, 2, 2]
SLOT_ENTRANT = [0, 0, 0, 2, 2, 5, 5]
SLOT_RUNG = [0, 1, 2, 0, 1, 0, 1]
UNCOUNTED = 6
MAXS, MAXE = 32, 16


def _poses():
    rng = np.random.default_rng(7)
    pos = rng.uniform(-2, 2, size=(P, 3)).astype(np.float32)
    return pos, np.zeros((P, 3), np.float32), (np.arange(P) % LEVELS).astype(np.uint8)


def _winner_slot(pos, p, c):
    if c == 0:
        return 1 if pos[p, 0] > 0 else 3   # (id0,r1) or (id2,r0)
    return 5 if pos[p, 1] > 0 else 2       # (id5,r0) or (id0,r2)


def _counts(pos):
    cnt = np.zeros((P, C, N, 4), np.uint64)
    for p in range(P):
        for c in range(C):
            win = _winner_slot(pos, p, c)
            for s in range(N - 1):
                v = 100 + 50 * (s != win) + 3 * s
                cnt[p, c, s] = (v, v, v, v)
    return cnt


def write_records_v2(path: Path, *, version=2) -> bytes:
    pos, tgt, depth = _poses()
    cnt = _counts(pos)
    ovh = np.full((P, C, 4), 3, np.uint64)

    def cost(p, c, s, ray):
        if ray:
            return CT * (int(cnt[p, c, s, 0]) + 3) + CI * (int(cnt[p, c, s, 1]) + 3)
        return CN * (int(cnt[p, c, s, 2]) + 3) + CO * (int(cnt[p, c, s, 3]) + 3)

    valid = [s for s in range(N) if s != UNCOUNTED]
    labels = b"".join(f"slot{s}".encode().ljust(48, b"\0") for s in range(N)) + b"\0" * 48 * (MAXS - N)
    pad = lambda xs, n: list(xs) + [0] * (n - len(xs))  # noqa: E731
    flags = [1 if SLOT_RUNG[s] == 0 else 0 for s in range(N)]
    head = struct.pack(
        "<8s10I4dQ8fII" + "16H" * 4 + f"{MAXS * 48}s" + "32H" * 5 + "32Q",
        b"NSPGRD01", version, 0, C, N, P, LEVELS, 8, 4, 1, 4,
        CT, CI, CN, CO, 0xDEADBEEFCAFE, 0.4, 1.0, 8.0, 0, 0, 0, 0, 0,
        E, 0,
        *pad(ENTRANT_IDS, MAXE), *pad([1, 1, 2], MAXE), *pad([0, 0, 0], MAXE), *pad(LADDER, MAXE),
        labels,
        *pad(SLOT_ENTRANT, MAXS), *pad(SLOT_RUNG, MAXS), *pad([0] * N, MAXS), *pad([5] * N, MAXS),
        *pad(flags, MAXS), *pad([1000] * N, MAXS),
    )
    assert len(head) == gs.HEADER_SIZE_V2
    body = b""
    for p in range(P):
        body += struct.pack("<7fBBHI", *pos[p], *tgt[p], 1.5, int(depth[p]), p % 2, p % 4, p)
        for c in range(C):
            for s in range(N):
                body += struct.pack("<4Q", *[int(v) for v in cnt[p, c, s]])
        for c in range(C):
            body += struct.pack("<4Q", *[int(v) for v in ovh[p, c]])
        best = {True: [], False: []}
        for ray in (True, False):
            for c in range(C):
                costs = {s: cost(p, c, s, ray) for s in valid}
                w = min(costs, key=lambda s: (costs[s], s))
                body += struct.pack("<HIfd", w, 1 << w, 10.0, costs[w])
                row = []
                for eid in ENTRANT_IDS:
                    cand = [s for s in valid if SLOT_ENTRANT[s] == eid]
                    row.append(SLOT_RUNG[min(cand, key=lambda s: (costs[s], s))])
                best[ray].append(row)
        for ray in (True, False):
            body += bytes(v for row in best[ray] for v in row)
    raw = head + body
    path.write_bytes(raw + struct.pack("<I", zlib.crc32(raw) & 0xFFFFFFFF))
    return raw


@pytest.fixture()
def rec(tmp_path):
    write_records_v2(tmp_path / "records.bin")
    return tmp_path


def _audit(tmp_path, worth=True, workload="W_ray", valid=True):
    f = tmp_path / f"depth_audit_{workload}.json"
    f.write_text(json.dumps({"name": "x", "workload": workload, "valid": valid,
                             "verdict": "depth worth learning" if worth else "fixed rungs suffice",
                             "depth_worth_learning": worth, "levels_reaching_threshold": 2 if worth else 0}),
                 encoding="utf-8")
    return f


# ------------------------------------------------------------------ reader / layout

def test_v2_reader_and_layout(rec):
    ds = gs.read_gradient_records(rec)
    assert ds.is_pairs and (ds.cell_count, ds.slot_count) == (C, N)
    assert ds.entrant_ids == tuple(ENTRANT_IDS) and ds.entrant_rung_count == tuple(LADDER)
    valid = ds.valid_slot_mask()
    assert list(valid) == [True] * 6 + [False]
    lay = md.build_layout(ds.slot_entrant_ids, ds.slot_rungs, ds.entrant_ids, ds.entrant_rung_count, valid)
    assert (lay.entrants, lay.rungs) == (E, R)
    assert lay.slot_of.tolist() == [[0, 1, 2], [3, 4, -1], [5, -1, -1]]
    assert lay.entrant_valid.tolist() == [True, True, True]
    # stored best rung agrees with an independent recomputation from the counters
    costs = ds.costs("W_ray")
    for p in (0, 7, 13):
        for c in range(C):
            for e, eid in enumerate(ENTRANT_IDS):
                cand = [s for s in range(6) if SLOT_ENTRANT[s] == eid]
                want = SLOT_RUNG[min(cand, key=lambda s: costs[p, c, s])]
                assert ds.best_rung_ray[p, c, e] == want


def test_prepare_rejects_v1(tmp_path):
    import test_model4 as t4
    t4.write_records(tmp_path / "records.bin")
    ds = gs.read_gradient_records(tmp_path)
    with pytest.raises(ValueError, match="version 1"):
        ta.prepare(ds, "W_ray", {}, False)
    assert ta.main(["--dataset", str(tmp_path), "--gate-d-verdict", str(_audit(tmp_path)),
                    "--variant", "whole-view", "--workload", "W_ray", "--out", str(tmp_path / "o"),
                    "--seeds", "0", "--splits", "interleaved", "--epochs", "1"]) == 2


# ------------------------------------------------------------------ shapes, masks, loss

def test_shapes_masks_loss(rec):
    ds = gs.read_gradient_records(rec)
    data = ta.prepare(ds, "W_ray", {}, False)
    lay = data["layout"]
    model = md.ModelAlgoDepth(C, E, R, LEVELS, data["pos_scale"], lay.rung_valid)
    a, r = model(torch.from_numpy(data["pose"]), torch.from_numpy(data["depth"]))
    assert a.shape == (P, C, E) and r.shape == (P, C, E, R)
    # rungs with no valid pair are masked in the graph and never decoded, even with wild weights
    assert (r[..., ~torch.from_numpy(lay.rung_valid)] < -1e8).all()
    with torch.no_grad():
        for prm in model.parameters():
            prm.add_(torch.randn_like(prm) * 5)
    a, r = model(torch.from_numpy(data["pose"]), torch.from_numpy(data["depth"]))
    slots = ta.decode_argmax(a.detach(), r.detach(), lay.slot_of)
    assert (slots >= 0).all() and (slots != UNCOUNTED).all()
    assert (lay.slot_of[2, 1] == -1)  # the uncounted pair (id5, r1) has no slot

    # perfect logits -> zero loss; uniform -> larger
    reg = torch.from_numpy(data["regret"])
    mask = model.pair_mask
    best = reg.masked_fill(~mask, float('inf')).reshape(P, C, -1).argmin(-1)
    ev, er = best // R, best % R
    pa = torch.nn.functional.one_hot(ev, E).float() * 50
    pr = torch.zeros(P, C, E, R)
    for v in range(E):
        pr[..., v, :] = torch.nn.functional.one_hot(er, R).float() * 50
    assert float(md.joint_expected_cost_loss(pa, pr, reg, mask)) == pytest.approx(0.0, abs=1e-6)
    assert float(md.joint_expected_cost_loss(torch.zeros(P, C, E), torch.zeros(P, C, E, R), reg, mask)) > 0.01


def test_joint_loss_matches_hand_value():
    # E=2, R=2, pair (1,1) absent. p(v)=[.5,.5]; p(r|0)=[.5,.5]; p(r|1)=[1,0]
    # loss = .5*(.5*0 + .5*1) + .5*(1*2) = 1.25 (the absent pair's regret 9 gets zero mass)
    mask = torch.tensor([[True, True], [True, False]])
    reg = torch.tensor([[[[0.0, 1.0], [2.0, 9.0]]]])
    a = torch.zeros(1, 1, 2)
    r = torch.zeros(1, 1, 2, 2)
    r[..., 1, 1] = md.MASK_BIAS
    assert float(md.joint_expected_cost_loss(a, r, reg, mask)) == pytest.approx(1.25, rel=1e-6)
    # also without the graph bias: the loss masks again
    assert float(md.joint_expected_cost_loss(a, torch.zeros(1, 1, 2, 2), reg, mask)) == pytest.approx(1.25, rel=1e-6)


def test_every_algorithms_rung_head_gets_gradient_from_every_cell(rec):
    ds = gs.read_gradient_records(rec)
    data = ta.prepare(ds, "W_ray", {}, False)
    lay = data["layout"]
    mask = torch.from_numpy(lay.rung_valid)
    torch.manual_seed(0)
    a = torch.randn(P, C, E, requires_grad=True)
    r = (torch.randn(P, C, E, R) * 0.5 + torch.where(mask, 0.0, md.MASK_BIAS)).requires_grad_(True)
    ce_a, ce_r = md.auxiliary_loss(a, r, torch.from_numpy(data["algo_target"]),
                                   torch.from_numpy(data["best_rung"]), mask)
    ce_r.backward()
    g = r.grad
    # entrants 0 and 1 have >= 2 valid rungs: each gets gradient at EVERY (pose, cell), winner or not
    for v in (0, 1):
        per_cell = g[:, :, v, :].abs().sum(-1)
        assert (per_cell > 0).all(), f"entrant {v} misses a cell"
    # entrant 2's winning cells are a subset of all cells, yet it also learns from all of them if it
    # had a choice; here it has one valid rung, so zero gradient is right (CE of a single class)
    assert g[:, :, 2, :].abs().sum() == 0
    # masked rungs never receive gradient
    assert g[..., ~mask].abs().sum() == 0
    assert float(ce_a) > 0


# ------------------------------------------------------------------ decode

def test_decode_pairs_cache_and_fallback(rec):
    ds = gs.read_gradient_records(rec)
    lay = md.build_layout(ds.slot_entrant_ids, ds.slot_rungs, ds.entrant_ids, ds.entrant_rung_count,
                          ds.valid_slot_mask())
    m = md.MASK_BIAS
    a = np.array([[[1.0, 3.0, 2.0], [0.0, 6.0, 0.0]]])                     # [1, C=2, E]
    r = np.zeros((1, C, E, R))
    r[0, 0, 0] = [0, 1, 0]
    r[0, 0, 1] = [0, 2, m]
    r[0, 0, 2] = [0, m, m]
    r[0, 1, 1] = [0, 2, m]
    r[0, 1] += np.where(lay.rung_valid, 0.0, m)
    # all cached: cell 0 -> (id2, r1) = slot 4 ; cell 1 -> (id2, r1) = slot 4
    s, u = md.decode_pairs(a, r, lay)
    assert s.tolist() == [[4, 4]] and not u.any()
    # cache {1, 3, 5}: both cells decode slot 4 -> uncached, joint-probability fallback.
    # cell 0: j(0,1) = 1-lseA + 1-ln(2+e)  <  j(1,0)=3-lseA+0-ln(1+e^2)  <  j(2,0)=2-lseA  -> slot 5
    # cell 1: entrant 1 dominates (gap 6) -> (1,0) = slot 3
    s, u = md.decode_pairs(a, r, lay, cached_slots=[1, 3, 5])
    assert s.tolist() == [[5, 3]] and u.all()
    # nothing cached that the logits allow -> hold (-1)
    # An empty list means all cached (the C++ decoder and the ONNX stamp agree).
    s_all, _ = md.decode_pairs(a, r, lay)
    s_empty, _ = md.decode_pairs(a, r, lay, cached_slots=[])
    assert (s_empty == s_all).all()
    with pytest.raises(ValueError):
        md.decode_pairs(a, r, lay, cached_slots=[10_000])
    s, u = md.decode_pairs(a, r, lay, cached_slots=[0])
    assert s[0, 1] == 0 or s[0, 1] == -1  # entrant 0 rows are uniform over valid rungs: pair (0,0) is cached
    assert u.all()


# ------------------------------------------------------------------ Gate D

def test_gate_d_check(tmp_path):
    assert md.check_gate_d(_audit(tmp_path, True), "W_ray").ok
    assert md.check_gate_d(tmp_path, "W_ray").ok                       # directory form
    assert not md.check_gate_d(_audit(tmp_path, False), "W_ray").ok
    assert not md.check_gate_d(_audit(tmp_path, True), "W_cull").ok    # wrong workload
    assert not md.check_gate_d(_audit(tmp_path, True, valid=False), "W_ray").ok
    assert not md.check_gate_d(tmp_path / "missing.json", "W_ray").ok
    f = _audit(tmp_path, True)
    doc = json.loads(f.read_text())
    doc["depth_worth_learning"] = "true"                               # a string is not a bool: fail closed
    f.write_text(json.dumps(doc))
    assert not md.check_gate_d(f, "W_ray").ok
    f.write_text("[1, 2]")
    assert not md.check_gate_d(f, "W_ray").ok


def test_refuses_when_depth_not_worth_learning(rec, tmp_path, capsys):
    verdict = _audit(tmp_path, worth=False)
    out = tmp_path / "out"
    args = ["--dataset", str(rec), "--gate-d-verdict", str(verdict), "--variant", "whole-view",
            "--workload", "W_ray", "--out", str(out), "--seeds", "0", "--splits", "interleaved",
            "--epochs", "2", "--hidden", "8"]
    assert ta.main(args) == 3
    assert "REFUSED" in capsys.readouterr().err
    assert not out.exists()
    assert ta.main(args + ["--force"]) == 2
    assert ta.main(args + ["--force", "--force-reason", "unit test: plumbing only"]) == 0
    over = json.loads((out / ta.OVERRIDE_NAME).read_text(encoding="utf-8"))
    assert over["reason"] == "unit test: plumbing only"
    ck = torch.load(out / "interleaved" / "seed0" / ta.CHECKPOINT_NAME, map_location="cpu", weights_only=True)
    assert "plumbing only" in ck["gate_override"]


# ------------------------------------------------------------------ training

def test_deterministic_training_and_splits(rec):
    ds = gs.read_gradient_records(rec)
    data = ta.prepare(ds, "W_ray", {}, False)
    kw = dict(cells=C, levels=LEVELS, epochs=40, batch=8, hidden=16)
    a = ta.train_one(data, "interleaved", 3, **kw)
    b = ta.train_one(data, "interleaved", 3, **kw)
    c = ta.train_one(data, "interleaved", 4, **kw)
    assert a["weights_sha256"] == b["weights_sha256"] and a["weights_sha256"] != c["weights_sha256"]
    assert a["metrics"] == b["metrics"]
    assert a["history"][-1]["train_loss"] < a["history"][0]["train_loss"]
    for k in ("algorithm_top1", "rung_top1_given_correct_algorithm", "realized_gain_vs_global_best_pct"):
        assert k in a["metrics"]
    for split in ta.SPLITS:
        r = ta.train_one(data, split, 0, **{**kw, "epochs": 1})
        assert r["train_count"] > 0 and r["val_count"] > 0
    off = ta.train_one(data, "interleaved", 3, **kw, aux_weight=0.0)       # --no-aux ablation
    assert off["weights_sha256"] != a["weights_sha256"]


# ------------------------------------------------------------------ export

def test_export_ort_parity_and_metadata(rec, tmp_path):
    pytest.importorskip("onnx")
    ort = pytest.importorskip("onnxruntime")
    out = tmp_path / "out"
    assert ta.main(["--dataset", str(rec), "--gate-d-verdict", str(_audit(tmp_path)), "--variant", "whole-view",
                    "--workload", "W_ray", "--out", str(out), "--seeds", "0", "--splits", "interleaved",
                    "--epochs", "2", "--hidden", "8"]) == 0
    ckpt = out / "interleaved" / "seed0" / ta.CHECKPOINT_NAME
    onnx_path = tmp_path / "ad.onnx"
    assert ea.main(["--checkpoint", str(ckpt), "--dataset", str(rec), "--out", str(onnx_path),
                    "--pruned-slots", "1", "3", "5"]) == 0
    # same checkpoint twice -> identical graph (determinism of the export)
    again = tmp_path / "ad2.onnx"
    assert ea.main(["--checkpoint", str(ckpt), "--dataset", str(rec), "--out", str(again),
                    "--pruned-slots", "1", "3", "5"]) == 0
    import onnx
    g1, g2 = onnx.load(str(onnx_path)).graph, onnx.load(str(again)).graph
    assert g1.SerializeToString(deterministic=True) == g2.SerializeToString(deterministic=True)

    from onnx_provenance import read_onnx_provenance
    props = read_onnx_provenance(onnx_path)
    assert props["nosp.algo_depth.version"] == "1"
    assert props["nosp.algo_depth.workload"] == "W_ray"
    assert props["nosp.algo_depth.entrants"] == str(E) and props["nosp.algo_depth.rungs"] == str(R)
    assert json.loads(props["nosp.algo_depth.slot_mask"]) == [1, 1, 1, 1, 1, 1, 0]
    assert json.loads(props["nosp.pruned_pairs"]) == [1, 3, 5]
    table = json.loads(props["nosp.ladder_table"])
    assert [t["entrantId"] for t in table] == ENTRANT_IDS
    assert table[1]["slotOfRung"] == [3, 4, -1] and table[1]["rungCount"] == 2
    assert props["nosp.dataset_sha256"] == gs.read_gradient_records(rec).sha256

    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    assert [i.name for i in sess.get_inputs()] == ["camera_pose", "depth_level"]
    assert [o.name for o in sess.get_outputs()] == ["algorithm_logits", "rung_logits"]
    x = np.random.default_rng(1).standard_normal((5, 7)).astype(np.float32)
    d = np.array([[0], [1], [2], [0], [1]], np.float32)
    a, r = sess.run(["algorithm_logits", "rung_logits"], {"camera_pose": x, "depth_level": d})
    assert a.shape == (5, C, E) and r.shape == (5, C, E, R)
    lay_mask = np.asarray(ea.load_model(torch.load(ckpt, map_location="cpu", weights_only=True)).pair_mask)
    assert (r[..., ~lay_mask] < -1e8).all()                       # masked rungs stay masked in the graph

    # an unbound dataset is refused; so is a slot that was never counted
    other = tmp_path / "other"
    other.mkdir()
    write_records_v2(other / "records.bin")
    data = bytearray((other / "records.bin").read_bytes())
    data[-5] ^= 0xFF
    data[-4:] = struct.pack("<I", zlib.crc32(bytes(data[:-4])) & 0xFFFFFFFF)
    (other / "records.bin").write_bytes(bytes(data))
    assert ea.main(["--checkpoint", str(ckpt), "--dataset", str(other), "--out", str(tmp_path / "x.onnx")]) == 2
    assert ea.main(["--checkpoint", str(ckpt), "--dataset", str(rec), "--out", str(tmp_path / "y.onnx"),
                    "--pruned-slots", str(UNCOUNTED)]) == 2
