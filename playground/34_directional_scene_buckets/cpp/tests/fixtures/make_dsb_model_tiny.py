"""Regenerate the Model D test fixtures for tests/test_dsb_scene_start.cpp.

    tools/training/.venv/Scripts/python make_dsb_model_tiny.py            # (re)make dsb_model_tiny.onnx
    NOSP_DSB_DUMP_DESCRIPTORS=<this dir>/dsb_tiny_scene_descriptors.bin <test_dsb_scene_start binary>
    tools/training/.venv/Scripts/python make_dsb_model_tiny.py --expected # write dsb_model_tiny_expected.txt

Step 1 trains a tiny Model D (150 epochs, seed 0, so the heads are not all trivially Sah) on the SAME synthetic 24-row .nospdsb the Python model tests use
(scripts/model/tests/test_dsb_model.py::make_ds), saves a checkpoint and exports it with export_dsb_onnx.py
(parity vs torch is checked there). Step 2 (the C++ test with NOSP_DSB_DUMP_DESCRIPTORS) writes the 6 x 35 float32
descriptors RunSceneStart computes for the test's hand-built scene. Step 3 runs the ONNX file under onnxruntime on
those descriptors and decodes exactly like DsbSceneStart.cpp (argmax per head, first index wins ties; t clamped to
[0.1, 0.9] and snapped to the nearest of 19 steps) into dsb_model_tiny_expected.txt: one line per face
"face mode rootT alpha leaf". The C++ test fails (not skips) if its descriptors drift from the committed ones.
"""
import argparse
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
MODEL = HERE.parents[2] / "scripts" / "model"
sys.path.insert(0, str(MODEL))
sys.path.insert(0, str(MODEL / "tests"))

DESC = HERE / "dsb_tiny_scene_descriptors.bin"
ONNX = HERE / "dsb_model_tiny.onnx"
EXPECTED = HERE / "dsb_model_tiny_expected.txt"
DIMS = 35


def snap_t(t: float) -> float:
    s = int(np.floor((min(max(t, 0.1), 0.9) - 0.1) / 0.8 * 18 + 0.5))   # C++ std::round (half away from zero)
    s = min(max(s, 0), 18)
    return float(np.float32(0.1) + np.float32(0.8) * np.float32(s) / np.float32(18))


# face -> (mode, t step, alpha, leaf) the synthetic labels teach; the face one-hot (descriptor dims 29..34) is the
# only signal, so the trained heads emit a different forced root / alpha / leaf per face on any real descriptor.
FACE_LABEL = {0: (1, 4, 2, 0), 1: (1, 14, 3, 2), 2: (2, 9, 1, 1), 3: (0, 0, 4, 2), 4: (3, 2, 0, 0), 5: (2, 16, 2, 1)}


def make_synthetic(n_per_face: int = 8):
    import dsb_dataset as dd
    rng = np.random.default_rng(0)
    rows = []
    for i in range(6 * n_per_face):
        f = i % 6
        desc = rng.standard_normal(DIMS).astype(np.float32)
        desc[29:35] = 0.0
        desc[29 + f] = 1.0
        mode, ts, a, lf = FACE_LABEL[f]
        win = dd.compose(mode, ts if mode else 0, a, lf)
        cands = np.zeros(2, dd.CAND_DTYPE)
        cands["id"] = [win, 1]
        cands["ray"] = [1.0, 2.0]
        rows.append(dd.DsbRow(f"S{i:02d}", f, bytes([i]) * 32, desc, cands, win, 5.0, 6.0, [win]))
    return dd.DsbDataset(1, DIMS, 870, b"" * 32, b"" * 32, rows)


def make_onnx() -> int:
    import dsb_dataset as dd
    import export_dsb_onnx as ex
    import train_dsb as tr
    ds = make_synthetic()
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        dsb = td / "tiny.nospdsb"
        dd.write_dsb(dsb, ds)
        ds = dd.read_dsb(dsb)
        model = tr.train_one(ds, 0, epochs=150, batch=8, lr=3e-3, log=lambda *_: None)
        ck = td / "m.pt"
        tr.save_checkpoint(ck, model, ds, 0, 150, 3e-3)
        return ex.main(["--checkpoint", str(ck), "--dataset", str(dsb), "--out", str(ONNX)])


def make_expected() -> int:
    import onnxruntime as ort
    x = np.fromfile(DESC, dtype="<f4")
    if x.size != 6 * DIMS:
        print(f"{DESC} must hold 6 x {DIMS} float32 (run the C++ test with NOSP_DSB_DUMP_DESCRIPTORS)", file=sys.stderr)
        return 2
    x = x.reshape(6, DIMS)
    sess = ort.InferenceSession(str(ONNX), providers=["CPUExecutionProvider"])
    mode, t, alpha, leaf = sess.run(["root_mode_logits", "root_t", "alpha_logits", "leaf_logits"],
                                    {"scene_face_descriptor": x})
    lines = [f"{f} {int(np.argmax(mode[f]))} {snap_t(float(t[f, 0])):.9g} {int(np.argmax(alpha[f]))} "
             f"{int(np.argmax(leaf[f]))}" for f in range(6)]
    EXPECTED.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--expected", action="store_true", help="only (re)write the expected-params file")
    sys.exit(make_expected() if ap.parse_args().expected else make_onnx())
