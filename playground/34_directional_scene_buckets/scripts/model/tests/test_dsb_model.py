"""Model D tests: tiny synthetic data only."""
import struct
import sys
import zlib
from pathlib import Path

import numpy as np
import pytest
import torch

MODEL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODEL_DIR))

import dsb_dataset as dd  # noqa: E402
import dsb_model as dm  # noqa: E402
import export_dsb_onnx as ex  # noqa: E402
import train_dsb as tr  # noqa: E402


class Det:
    """SplitMix64 test-data generator (deterministic, no numpy / stdlib RNG: synthetic test inputs only)."""

    def __init__(self, seed):
        self.s = (seed * 0x9E3779B97F4A7C15 + 0x1234567) & 0xFFFFFFFFFFFFFFFF

    def u(self):
        self.s = (self.s + 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
        z = self.s
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
        return ((z ^ (z >> 31)) >> 11) / float(1 << 53)

    def normal(self, *shape):
        n = int(np.prod(shape))
        vals = [sum(self.u() for _ in range(12)) - 6.0 for _ in range(n)]      # Irwin-Hall, ~N(0, 1)
        return np.asarray(vals, np.float64).reshape(shape)

    def integers(self, lo, hi):
        return lo + int(self.u() * (hi - lo))


def make_ds(n=24, seed=0):
    rng = Det(seed)
    rows = []
    for i in range(n):
        desc = rng.normal(35).astype(np.float32)
        win = dd.compose(1 + i % 3, int(rng.integers(0, 19)), int(rng.integers(0, 5)), int(rng.integers(0, 3)))
        if i % 4 == 0:
            win = dd.compose(0, 0, 1, 2)
        ties = sorted({win, dd.compose(0, 0, 0, 0)}) if i % 2 else [win]
        cands = np.zeros(3, dd.CAND_DTYPE)
        cands["id"] = [win, 0, 5]
        cands["ray"] = [1.0, 2.0, 3.0]
        rows.append(dd.DsbRow(f"S{i:02d}", i % 6, bytes([i]) * 32, desc, cands, win, 5.0, 6.0, ties))
    return dd.DsbDataset(1, 35, 870, b"\x01" * 32, b"\x02" * 32, rows)


@pytest.fixture
def dsb_path(tmp_path):
    p = tmp_path / "t.nospdsb"
    dd.write_dsb(p, make_ds())
    return p


def test_layout_constants():
    assert dd.CAND_DTYPE.itemsize == 21 and dd.CANDIDATE_SPACE == 870
    assert dd.decompose(dd.compose(2, 7, 3, 1)) == (2, 7, 3, 1)
    assert dd.decompose(0) == (0, -1, 0, 0)
    assert dd.compose(3, 18, 4, 2) == 869


def test_reader_round_trip(dsb_path):
    src = make_ds()
    got = dd.read_dsb(dsb_path)
    assert len(got.rows) == len(src.rows) and got.config_hash == src.config_hash
    for a, b in zip(src.rows, got.rows):
        assert (a.scene_id, a.face, a.winner, a.tie_ids) == (b.scene_id, b.face, b.winner, b.tie_ids)
        assert np.array_equal(a.descriptor, b.descriptor) and np.array_equal(a.searched, b.searched)


def test_train_ignores_eval_rows(tmp_path):
    """Rows whose scene id ends in "@E" (Gate-0 / benchmark evaluation rows) are never trained on or predicted."""
    ds = make_ds(16, 0)
    ev = make_ds(6, 9)
    for i, r in enumerate(ev.rows):
        r.scene_id = f"S{i + 1:02d}@E"
        r.scene_hash = bytes([100 + i]) * 32
    mixed = dd.DsbDataset(1, 35, 870, ds.config_hash, ds.binary_sha256, ds.rows + ev.rows)
    p = tmp_path / "mixed.nospdsb"
    dd.write_dsb(p, mixed)
    assert len(dd.read_dsb(p).rows) == 22 and len(dd.drop_eval_rows(dd.read_dsb(p)).rows) == 16
    assert dd.drop_eval_rows(dd.read_dsb(p)).file_sha256 == dd.read_dsb(p).file_sha256
    out = tmp_path / "o"
    assert tr.main(["--train", str(p), "--out-dir", str(out), "--epochs", "2", "--batch", "8", "--seeds", "0"]) == 0
    lines = (out / "predictions_seed0.csv").read_text().splitlines()
    assert len(lines) == 1 + 16 and not any("@E" in ln for ln in lines)
    # the same file trained after deleting the @E rows gives the same weights (they had no influence)
    clean = tmp_path / "clean.nospdsb"
    dd.write_dsb(clean, dd.DsbDataset(1, 35, 870, ds.config_hash, ds.binary_sha256, ds.rows))
    out2 = tmp_path / "o2"
    assert tr.main(["--train", str(clean), "--out-dir", str(out2), "--epochs", "2", "--batch", "8", "--seeds", "0"]) == 0
    a = torch.load(out / "model_seed0.pt", weights_only=False)["weights_sha256"]
    b = torch.load(out2 / "model_seed0.pt", weights_only=False)["weights_sha256"]
    assert a == b


def test_reader_refuses_corruption(dsb_path):
    data = bytearray(dsb_path.read_bytes())
    def fix(d):
        d[-4:] = struct.pack("<I", zlib.crc32(bytes(d[:-4])) & 0xFFFFFFFF)
        return bytes(d)
    flipped = bytearray(data); flipped[100] ^= 0xFF
    with pytest.raises(dd.DsbFormatError, match="CRC"):
        dd.parse_dsb(bytes(flipped))
    for off, val, msg in ((0, 0x58, "magic"), (8, 2, "version"), (12, 34, "dims"), (16, 871, "candidate space")):
        d = bytearray(data)
        if off == 0:
            d[0] = val
        else:
            d[off:off + 4] = struct.pack("<I", val)
        with pytest.raises(dd.DsbFormatError, match=msg):
            dd.parse_dsb(fix(d))
    with pytest.raises(dd.DsbFormatError):
        dd.parse_dsb(fix(bytearray(data[:-8]) + b"\0\0\0\0"))


def test_tie_loss_singleton_equals_ce():
    torch.manual_seed(0)
    logits = torch.as_tensor(Det(11).normal(6, 5), dtype=torch.float32)
    y = torch.tensor([0, 4, 2, 2, 1, 3])
    mask = torch.nn.functional.one_hot(y, 5).float()
    assert torch.allclose(dm.tie_set_nll(logits, mask), torch.nn.functional.cross_entropy(logits, y, reduction="none"), atol=1e-6)


def test_tie_loss_minimal_on_tie_set():
    mask = torch.tensor([[1., 0, 1, 0]])
    def nll(l): return float(dm.tie_set_nll(torch.tensor([l]), mask))
    inside_split = nll([5., -9, 5., -9])      # mass spread over both tie members
    one_member = nll([9., -9, -9., -9])       # all mass on one member
    outside = nll([-9., 9., -9., -9])
    assert inside_split < 1e-3 and one_member < 1e-3      # any tie member is fully correct
    assert outside > 10


def test_loss_masks_t_for_sah_winner():
    ds = make_ds()
    tg = dm.build_targets(ds)
    sah = [i for i, r in enumerate(ds.rows) if dd.decompose(r.winner)[0] == 0]
    assert sah and all(tg.t_valid[i, 0] == 0 for i in sah)
    k = len(sah)
    out = (torch.zeros(k, 4), torch.full((k, 1), 0.9), torch.zeros(k, 5), torch.zeros(k, 3))
    _, (_, lt, _, _) = dm.dsb_loss(out, tg, torch.tensor(sah))
    assert float(lt) == 0.0


def _train(ds, seed):
    return tr.train_one(ds, seed, epochs=3, batch=8, lr=1e-3, log=lambda *_: None)


def test_determinism_and_learning():
    ds = make_ds()
    a, b, c = _train(ds, 1), _train(ds, 1), _train(ds, 2)
    assert dm.weights_sha256(a) == dm.weights_sha256(b)
    assert dm.weights_sha256(a) != dm.weights_sha256(c)


def test_train_cli_writes_all_rows(tmp_path):
    tp, hp = tmp_path / "tr.nospdsb", tmp_path / "ho.nospdsb"
    dd.write_dsb(tp, make_ds(16, 0))
    held = make_ds(6, 5)
    for i, r in enumerate(held.rows):
        r.scene_hash = bytes([200 + i]) * 32
    dd.write_dsb(hp, held)
    out = tmp_path / "o"
    rc = tr.main(["--train", str(tp), "--heldout", str(hp), "--out-dir", str(out), "--epochs", "2", "--batch", "8"])
    assert rc == 0
    for s in (0, 1, 2):
        lines = (out / f"predictions_seed{s}.csv").read_text().splitlines()
        assert len(lines) == 1 + 16 + 6
        assert (out / f"model_seed{s}.pt").is_file()
    assert (out / "train.log").is_file() and (out / "metrics.json").is_file()
    # heldout sharing a scene hash is refused
    dd.write_dsb(hp, make_ds(6, 5))
    assert tr.main(["--train", str(tp), "--heldout", str(hp), "--out-dir", str(out), "--epochs", "1"]) == 2


try:
    import onnx
    import onnxruntime as ort
    HAVE_ORT = True
except ImportError:
    HAVE_ORT = False
needs_ort = pytest.mark.skipif(not HAVE_ORT, reason="onnx / onnxruntime missing")


@needs_ort
def test_onnx_export_parity_and_contract(tmp_path, dsb_path):
    ds = dd.read_dsb(dsb_path)
    model = _train(ds, 0)
    ck = tmp_path / "m.pt"
    tr.save_checkpoint(ck, model, ds, 0, 3, 1e-3)
    onnx_path = tmp_path / "m.onnx"
    assert ex.main(["--checkpoint", str(ck), "--dataset", str(dsb_path), "--out", str(onnx_path)]) == 0
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    assert [i.name for i in sess.get_inputs()] == ["scene_face_descriptor"]
    assert [o.name for o in sess.get_outputs()] == ["root_mode_logits", "root_t", "alpha_logits", "leaf_logits"]
    x = Det(3).normal(6, 35).astype(np.float32) * 10
    outs = sess.run(None, {"scene_face_descriptor": x})
    assert [o.shape for o in outs] == [(6, 4), (6, 1), (6, 5), (6, 3)]
    assert (outs[1] >= 0.1).all() and (outs[1] <= 0.9).all()
    assert sess.run(None, {"scene_face_descriptor": x[:1]})[0].shape == (1, 4)    # dynamic batch
    meta = {p.key: p.value for p in onnx.load(str(onnx_path)).metadata_props}
    assert meta["nosp.dsb.descriptor_dims"] == "35" and meta["nosp.dsb.candidate_space"] == "870"
    assert meta["nosp.dataset_sha256"] == ds.file_sha256 and meta["nosp.dsb.config_hash"] == "01" * 32


@needs_ort
def test_export_refuses_mismatch(tmp_path, dsb_path):
    ds = dd.read_dsb(dsb_path)
    ck = tmp_path / "m.pt"
    tr.save_checkpoint(ck, _train(ds, 0), ds, 0, 3, 1e-3)
    other = tmp_path / "other.nospdsb"
    dd.write_dsb(other, make_ds(10, 9))
    assert ex.main(["--checkpoint", str(ck), "--dataset", str(other), "--out", str(tmp_path / "x.onnx")]) == 2
    assert not (tmp_path / "x.onnx").exists()


def test_snap_rounds_midpoints_like_the_cpp_decode():
    assert [dd.round_half_up(x) for x in (0.5, 1.5, 2.5, 2.49)] == [1, 2, 3, 2]
    assert dd.snap_t_step(dd.t_value(0)) == 0
    assert dd.snap_t_step(dd.t_value(dd.ROOT_T_STEPS - 1)) == dd.ROOT_T_STEPS - 1
