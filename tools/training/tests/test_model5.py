"""Model 5 (swap-event network): .nospsws reader, expected-regret loss, training, ONNX parity.

The synthetic .nospsws is packed here with struct, field by field, from the
layout in include/nosp/spatial/SwapDataset.hpp (K = 5, N = 10, H = 3, F_in = 23,
2 runs: one R1NominalTrain, one R2Train). The reader is never used to build it,
so a reader bug cannot hide in the fixture. N = 10 gives the interleaved R1
split (s % 5 == 4) two validation segments, 4 and 9.

ONNX checks need onnx and onnxruntime (importorskip); the plot test needs
matplotlib (importorskip).
"""
from __future__ import annotations

import csv
import hashlib
import json
import struct
import zlib
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from nosp_train.model5_swap_scheduler import (  # noqa: E402
    Model5,
    SwapFormatError,
    ablation_feature_indices,
    expected_regret_loss,
    read_nospsws,
    row_dtype,
)
import train_model5 as tm  # noqa: E402  (tools/training is on sys.path via conftest.py)
import export_model5_onnx as em5  # noqa: E402

K, N, H = 5, 10, 3
F_IN = 18 + K
FRAMES = 20
MAGIC = b"NOSPSWS\x00"


def _with_crc(body: bytes) -> bytes:
    return body + struct.pack("<I", zlib.crc32(body) & 0xFFFFFFFF)


def _provenance(seed: int) -> bytes:
    rng = np.random.default_rng(1000 + seed)
    digests = [bytes(rng.integers(0, 256, size=32, dtype=np.uint8)) for _ in range(4)]
    # segments, gridResolution, alpha (exact in f32), kMin, builderKind, reserved
    return struct.pack("<32s32s32s32sIIfHBB", *digests, N, 16, 0.5, 2, 0, 0)


def _oracle_label(regret: np.ndarray) -> "tuple[int, int]":
    """(label_delta, label_to) of the minimum finite regret cell, C++ tie order.

    Ties prefer the d = H (no swap) block first, then lower d, then lower k_to.
    """
    best_key = None
    best = (0, 0)
    for d in range(H + 1):
        for k in range(K):
            value = float(regret[d, k])
            if not np.isfinite(value):
                continue
            key = (value, 0 if d == H else 1, d, k)
            if best_key is None or key < best_key:
                best_key, best = key, (d, k)
    return best


def test_oracle_label_tie_order():
    regret = np.full((H + 1, K), 2.0, dtype=np.float32)
    assert _oracle_label(regret) == (H, 0)  # all tied: no-swap block, lowest k_to
    regret[0, 2] = 1.0
    regret[1, 4] = 1.0
    assert _oracle_label(regret) == (0, 2)  # tie between d = 0 and d = 1: lower d
    regret[H, 1] = 1.0
    assert _oracle_label(regret) == (H, 1)  # tie with the no-swap block: no-swap first


def _synthetic_runs(seed: int) -> list:
    """Two runs: regime 0 (R1NominalTrain) and regime 2 (R2Train), N*K rows each."""
    rng = np.random.default_rng(seed)
    runs = []
    for regime, run_seed in ((0, 0), (2, 1)):
        rows = []
        for s in range(N):
            for k in range(K):
                features = rng.random(F_IN, dtype=np.float32)
                # Small integers so that exact ties (and the tie order) actually occur.
                regret = rng.integers(0, 3, size=(H + 1, K)).astype(np.float32)
                infeasible = rng.random((H + 1, K)) < 0.25
                infeasible[0, 0] = False  # every row keeps a finite minimum
                regret[infeasible] = np.float32(np.inf)
                best_d, best_k = _oracle_label(regret)
                rows.append({
                    "features": features,
                    "regret": regret,
                    "label_delta": best_d,
                    "label_to": best_k,
                    "active": (s + k) % K,
                    "valid": 1,
                })
        runs.append({
            "regime": regime,
            "seed": run_seed,
            "frames": FRAMES,
            "costs": [1.0 + run_seed, 2.0, 3.0, 4.0, 5.0],
            "best_single_tree": 1,
            "stalls": [1, 2, 3],  # oracle, greedy, lookup
            "fps": [FRAMES // N] * N,
            "segment_cost": rng.random((K + 1) * N).tolist(),
            "frame_cost": rng.random((K + 1) * FRAMES).tolist(),
            "rows": rows,
        })
    return runs


def pack_nospsws(seed: int = 0, flip_f_in: bool = False, run0_regime=None, fps_bump: int = 0) -> bytes:
    """Packs the synthetic dataset byte for byte (layout v1).

    run0_regime overrides the regime of run 0; fps_bump is added to its first
    framesPerSegment entry (so the sum no longer equals frames).
    """
    load_ms = [0.25 * (k + 1) for k in range(K)]
    f_in = F_IN + (1 if flip_f_in else 0)
    body = bytearray()
    body += MAGIC
    body += struct.pack("<II", 1, 1)                       # version, featureLayout
    body += struct.pack("<6I", K, N, H, f_in, 2, 0)        # K, N, H, F_in, runCount, reserved
    body += struct.pack("<dd", 0.75, 1000.0 / 60.0)        # lambda, frameMs
    body += struct.pack(f"<{K}d", *load_ms)
    body += _provenance(seed)
    for i, run in enumerate(_synthetic_runs(seed)):
        regime = run["regime"]
        fps = list(run["fps"])
        if i == 0:
            if run0_regime is not None:
                regime = run0_regime
            fps[0] += fps_bump
        body += struct.pack("<4I", regime, run["seed"], run["frames"], 0)
        body += struct.pack("<5d", *run["costs"])
        body += struct.pack("<4I", run["best_single_tree"], *run["stalls"])
        body += struct.pack(f"<{N}I", *fps)
        body += struct.pack(f"<{(K + 1) * N}d", *run["segment_cost"])
        body += struct.pack(f"<{(K + 1) * FRAMES}d", *run["frame_cost"])
        for row in run["rows"]:
            body += struct.pack(f"<{F_IN}f", *row["features"].tolist())
            body += struct.pack("<4B", row["label_delta"], row["label_to"], row["active"], row["valid"])
            body += struct.pack(f"<{(H + 1) * K}f", *row["regret"].ravel().tolist())
    return _with_crc(bytes(body))


def _write(tmp_path: Path, name: str, data: bytes) -> Path:
    p = tmp_path / name
    p.write_bytes(data)
    return p


def test_row_dtype_itemsize_matches_layout():
    dt = row_dtype(F_IN, H, K)
    assert dt.itemsize == 4 * F_IN + 4 + 4 * (H + 1) * K == 176


def test_reader_round_trip(tmp_path):
    data = pack_nospsws(seed=3)
    ds = read_nospsws(_write(tmp_path, "s.nospsws", data))
    assert (ds.k, ds.n, ds.horizon, ds.feature_count) == (K, N, H, F_IN)
    assert ds.sha256 == hashlib.sha256(data).hexdigest()
    assert ds.lambda_ == pytest.approx(0.75)
    assert len(ds.runs) == 2
    assert [r.regime for r in ds.runs] == [0, 2]
    prov = ds.provenance
    assert prov.segments == N and prov.k_min == 2
    assert prov.grid_resolution == 16 and prov.alpha == pytest.approx(0.5)
    assert prov.mesh_sha256 == _provenance(3)[:32].hex()
    assert prov.pose_sha256 == _provenance(3)[32:64].hex()
    assert prov.segmentation_fp == _provenance(3)[64:96].hex()
    assert ds.load_ms.shape == (K,) and ds.load_ms[2] == pytest.approx(0.75)
    run = ds.runs[0]
    assert run.features.shape == (N * K, F_IN) and run.features.dtype == np.float32
    assert run.regret.shape == (N * K, H + 1, K)
    assert run.segment_cost.shape == (K + 1, N) and run.frame_cost.shape == (K + 1, FRAMES)
    expected = _synthetic_runs(3)[0]["rows"]
    assert np.array_equal(run.features[7], expected[7]["features"])
    assert np.array_equal(run.regret[7], expected[7]["regret"], equal_nan=False)
    assert run.label_to[7] == expected[7]["label_to"]


def test_reader_refuses_crc_mismatch(tmp_path):
    data = bytearray(pack_nospsws())
    data[len(data) // 2] ^= 0x01
    with pytest.raises(SwapFormatError, match="CRC"):
        read_nospsws(_write(tmp_path, "bad.nospsws", bytes(data)))


def test_reader_refuses_bad_magic_and_truncation(tmp_path):
    data = bytearray(pack_nospsws())
    data[0:1] = b"X"
    with pytest.raises(SwapFormatError, match="magic"):
        read_nospsws(_write(tmp_path, "magic.nospsws", bytes(data)))
    with pytest.raises(SwapFormatError):
        read_nospsws(_write(tmp_path, "short.nospsws", pack_nospsws()[:-40]))


def test_reader_refuses_wrong_feature_count_even_with_valid_crc(tmp_path):
    body = pack_nospsws(flip_f_in=True)[:-4]
    with pytest.raises(SwapFormatError, match="F_in"):
        read_nospsws(_write(tmp_path, "fin.nospsws", _with_crc(body)))


def test_reader_regime_range_is_checked(tmp_path):
    # Regime 4 (R2Test) is the last valid value; 5 and 99 are refused with a valid CRC.
    ds = read_nospsws(_write(tmp_path, "r4.nospsws", pack_nospsws(run0_regime=4)))
    assert ds.runs[0].regime == 4
    for bad in (5, 99):
        path = _write(tmp_path, f"regime{bad}.nospsws", pack_nospsws(run0_regime=bad))
        with pytest.raises(SwapFormatError, match="regime"):
            read_nospsws(path)


def test_reader_refuses_frames_per_segment_sum_mismatch(tmp_path):
    ok = read_nospsws(_write(tmp_path, "fps0.nospsws", pack_nospsws()))
    assert int(ok.runs[0].frames_per_segment.sum()) == ok.runs[0].frames == FRAMES
    path = _write(tmp_path, "fps.nospsws", pack_nospsws(fps_bump=1))
    with pytest.raises(SwapFormatError, match="framesPerSegment"):
        read_nospsws(path)


def test_expected_regret_hand_table():
    # Uniform logits over H + 1 = 2 deltas and K = 2 trees: p(d) = p(k) = 1/2.
    # Row 0: regret [[1, 3], [2, inf]]; the penalty is 3 + 1 = 4.
    #   uniform over (d, k) in 2 x 2: (1 + 3 + 2 + 4) / 4 = 2.5
    # Row 1: regret [[0, 4], [inf, inf]]; the penalty is 4 + 1 = 5.
    #   (0 + 4 + 5 + 5) / 4 = 3.5
    regret = torch.tensor([[[1.0, 3.0], [2.0, float("inf")]],
                           [[0.0, 4.0], [float("inf"), float("inf")]]])
    zeros = torch.zeros(2, 2)
    labels = torch.zeros(2, dtype=torch.long)
    er = expected_regret_loss(zeros, zeros, regret, labels, labels, ce_weight=0.0)
    assert float(er) == pytest.approx(3.0, rel=1e-6)
    with_ce = expected_regret_loss(zeros, zeros, regret, labels, labels, ce_weight=0.1)
    assert float(with_ce) == pytest.approx(3.0 + 0.1 * 2 * np.log(2.0), rel=1e-6)


def test_expected_regret_skewed_probabilities():
    # One row, H = 1, K = 2. p(d) = [3/4, 1/4] from delta logits [log 3, 0]; target uniform.
    # Row regret [[1, 3], [2, inf]], penalty 4: mean over k is 2 for d = 0 and 3 for d = 1.
    # Expected = 0.75 * 2 + 0.25 * 3 = 2.25.
    regret = torch.tensor([[[1.0, 3.0], [2.0, float("inf")]]])
    delta = torch.tensor([[float(np.log(3.0)), 0.0]])
    target = torch.zeros(1, 2)
    labels = torch.zeros(1, dtype=torch.long)
    er = expected_regret_loss(delta, target, regret, labels, labels, ce_weight=0.0)
    assert float(er) == pytest.approx(2.25, rel=1e-6)


def test_ablation_feature_indices_and_mask_effect():
    assert ablation_feature_indices("none", K) == ()
    assert ablation_feature_indices("no_arc", K) == tuple(range(9, 16))
    assert ablation_feature_indices("no_active", K) == tuple(range(16, 16 + K))
    assert ablation_feature_indices("no_velocity", K) == (6, 7, 8)
    torch.manual_seed(0)
    model = Model5(F_IN, K, H, ablation="no_arc")
    x = torch.rand(3, F_IN)
    x2 = x.clone()
    x2[:, 9] += 5.0
    d1, t1 = model(x)
    d2, t2 = model(x2)
    assert torch.equal(d1, d2) and torch.equal(t1, t2)


def test_r1_split_is_interleaved_mod5(tmp_path):
    ds = read_nospsws(_write(tmp_path, "s.nospsws", pack_nospsws()))
    train, val = tm.split_rows(ds, "r1")
    val_segments = set(np.unique(val.segment).tolist())
    train_segments = set(np.unique(train.segment).tolist())
    # Every 5th segment (s % 5 == 4) is validation; all others are training.
    for s in range(N):
        assert (s in val_segments) == (s % 5 == 4), s
        assert (s in train_segments) == (s % 5 != 4), s
    assert val_segments == {4, 9}
    assert train_segments == {0, 1, 2, 3, 5, 6, 7, 8}
    # Segments near the end of the nominal path are in training.
    assert {7, 8} <= train_segments
    assert len(train) + len(val) == N * K
    assert len(val) == 2 * K


def test_r2_without_validation_regime_is_refused(tmp_path):
    ds = read_nospsws(_write(tmp_path, "s.nospsws", pack_nospsws()))
    train, val = tm.split_rows(ds, "r2")
    assert len(train) == N * K and len(val) == 0
    with pytest.raises(ValueError, match="validation split is empty"):
        tm.train_model5(train, val, k=K, horizon=H, seed=0, epochs=1)


def test_deterministic_training(tmp_path):
    ds = read_nospsws(_write(tmp_path, "s.nospsws", pack_nospsws()))
    train, val = tm.split_rows(ds, "r1")
    runs = [tm.train_model5(train, val, k=K, horizon=H, seed=7, epochs=2) for _ in range(2)]
    sd_a = runs[0]["model"].state_dict()
    sd_b = runs[1]["model"].state_dict()
    assert sd_a.keys() == sd_b.keys()
    for name in sd_a:
        assert torch.equal(sd_a[name], sd_b[name]), name
    assert runs[0]["history"] == runs[1]["history"]


def test_train_cli_writes_checkpoint_and_log(tmp_path):
    ds_path = _write(tmp_path, "s.nospsws", pack_nospsws())
    out = tmp_path / "run"
    rc = tm.main(["--dataset", str(ds_path), "--regime", "r1", "--seed", "0", "--epochs", "2",
                  "--out", str(out)])
    assert rc == 0
    log = json.loads((out / "train_log.json").read_text(encoding="utf-8"))
    assert log["ce_weight"] == pytest.approx(0.1)
    assert log["r1_split"] == "interleaved_mod5"
    assert log["n_val_rows"] == 2 * K and log["n_train_rows"] == (N - 2) * K
    assert log["epochs_run"] == 2 and len(log["history"]) == 2
    assert {"train_loss", "val_expected_regret"} <= set(log["history"][0])
    ck = torch.load(out / "model5.pt", map_location="cpu", weights_only=True)
    assert ck["k"] == K and ck["horizon"] == H and ck["f_in"] == F_IN
    assert ck["r1_split"] == "interleaved_mod5"


def test_onnx_parity_and_metadata(tmp_path):
    onnx = pytest.importorskip("onnx")
    ort = pytest.importorskip("onnxruntime")
    ds_path = _write(tmp_path, "s.nospsws", pack_nospsws())
    out = tmp_path / "run"
    assert tm.main(["--dataset", str(ds_path), "--regime", "r1", "--seed", "0", "--epochs", "1",
                    "--out", str(out)]) == 0
    onnx_path = tmp_path / "model5.onnx"
    assert em5.main(["--checkpoint", str(out / "model5.pt"), "--dataset", str(ds_path),
                     "--out", str(onnx_path)]) == 0

    model = onnx.load(str(onnx_path))
    meta = {p.key: p.value for p in model.metadata_props}
    ds = read_nospsws(ds_path)
    prov = ds.provenance
    assert meta["nosp.swap.k"] == str(K)
    assert meta["nosp.swap.horizon"] == str(H)
    assert meta["nosp.swap.feature_layout"] == "1"
    assert meta["nosp.swap.feature_count"] == str(F_IN)
    assert meta["nosp.swap.mesh_sha256"] == prov.mesh_sha256
    assert meta["nosp.swap.pose_sha256"] == prov.pose_sha256
    assert meta["nosp.swap.segments"] == str(N) == "10"
    assert meta["nosp.swap.grid"] == "16"
    assert meta["nosp.swap.alpha"] == "0.5" == f"{prov.alpha:.9g}"
    assert meta["nosp.swap.segmentation_fp"] == prov.segmentation_fp
    assert len(meta["nosp.swap.segmentation_fp"]) == 64
    assert meta["nosp.swap.lambda"] == "0.75" == repr(ds.lambda_)
    assert meta["nosp.swap.dataset_sha256"] == hashlib.sha256(ds_path.read_bytes()).hexdigest()
    assert meta["nosp.swap.regime"] == "r1"
    assert meta["nosp.swap.ablation"] == "none"
    assert meta["nosp.swap.version"] == "1"
    assert [i.name for i in model.graph.input] == ["swap_features"]
    assert [o.name for o in model.graph.output] == ["delta_logits", "target_logits"]

    ck = torch.load(out / "model5.pt", map_location="cpu", weights_only=True)
    net = Model5(F_IN, K, H, hidden=int(ck["hidden"]), depth=int(ck["depth"]))
    net.load_state_dict(ck["state_dict"])
    net.eval()
    x = np.random.default_rng(5).random((10, F_IN)).astype(np.float32)
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    got_d, got_t = sess.run(["delta_logits", "target_logits"], {"swap_features": x})
    with torch.no_grad():
        want_d, want_t = net(torch.from_numpy(x))
    assert float(np.max(np.abs(got_d - want_d.numpy()))) <= 1e-5
    assert float(np.max(np.abs(got_t - want_t.numpy()))) <= 1e-5


def test_export_refuses_checkpoint_from_other_dataset(tmp_path):
    pytest.importorskip("onnx")
    pytest.importorskip("onnxruntime")
    ds_a = _write(tmp_path, "a.nospsws", pack_nospsws(seed=0))
    ds_b = _write(tmp_path, "b.nospsws", pack_nospsws(seed=9))
    out = tmp_path / "run"
    assert tm.main(["--dataset", str(ds_a), "--regime", "r1", "--epochs", "1", "--out", str(out)]) == 0
    assert em5.main(["--checkpoint", str(out / "model5.pt"), "--dataset", str(ds_b),
                     "--out", str(tmp_path / "x.onnx")]) == 2


def _cost_matrix_bytes(n: int) -> bytes:
    rng = np.random.default_rng(4)
    c = rng.random((n, n)) + 0.5
    body = bytearray(b"NOSPSCM\x00") + struct.pack("<II", 1, n) + struct.pack("<dd", 1.0, 1.2)
    body += _provenance(0)
    body += struct.pack(f"<{n * n}d", *c.ravel().tolist())
    return _with_crc(bytes(body))


def _bucket_bytes(k: int, n: int) -> bytes:
    body = bytearray(b"NOSPSWB\x00") + struct.pack("<IIII", 1, k, n, 0) + _provenance(0)
    for e in range(k + 1):
        medoid = e if e < k else 0xFFFFFFFF
        body += struct.pack("<IIQQII", medoid, 0, 0, 0, 0, 0)
    body += struct.pack(f"<{n}I", *[s % k for s in range(n)])
    body += struct.pack(f"<{(k + 1) * n}d", *([1.0] * ((k + 1) * n)))
    return _with_crc(bytes(body))


def test_plots_from_small_outputs(tmp_path):
    pytest.importorskip("matplotlib")
    import plot_swap_schedule as ps  # noqa: E402  (imports matplotlib at module level)

    root = tmp_path / "swap"
    root.mkdir()
    (root / "cost_matrix.nospscm").write_bytes(_cost_matrix_bytes(N))
    (root / "bucket.nospswb").write_bytes(_bucket_bytes(2, N))
    with (root / "trace_r1.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["policy", "run", "frame", "segment", "resident_tree", "cost", "stall"])
        for policy in ("network", "lookup"):
            for frame in range(8):
                w.writerow([policy, 0, frame, frame // 2, int(frame >= 4), 1.0, int(frame == 5)])
    cells = [{"regime": "R2Test", "lambda": lam, "sum_oracle_J": 9.0, "sum_best_single_J": 10.0,
              "sum_whole_path_J": 10.5} for lam in (0.0, 1.0)]
    (root / "gate1.json").write_text(json.dumps({"cells": cells}), encoding="utf-8")
    assert ps.main([str(root)]) == 0
    for name in ("cost_heatmap.png", "timeline_r1.png", "regret_vs_lambda.png"):
        assert (root / "plots" / name).is_file(), name


def test_plots_skip_missing_inputs(tmp_path):
    pytest.importorskip("matplotlib")
    import plot_swap_schedule as ps  # noqa: E402

    assert ps.main([str(tmp_path)]) == 0
    assert not any((tmp_path / "plots").glob("*.png"))
