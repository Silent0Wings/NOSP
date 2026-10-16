"""
Build the Model 3 test fixture the C++ predictor test reads
(`tests/neural/test_depth_plane_predictor.cpp`), from REAL tiny data:

    python tools/training/make_model3_fixture.py --datagen BIN/nosp_depthplane_datagen.exe --out DIR

Writes DIR/fixture.nospdp (8 views, 16x16 rays), trains Model 3 for 1 epoch
(train_model3.py), exports DIR/m3.onnx (export_model3_onnx.py), writes
DIR/m3_unbound.onnx (the same graph with every nosp.* metadata key removed) and
DIR/expected.json: 16 seeded 7-D poses and the ONNX Runtime decode of each under
the contract's decode rules (depth argmax ties -> lowest, axis argmax ties ->
lowest, offset clamped to [0.05, 0.95], present = i < 2^depth - 1), plus the
dataset sha256. Exit 0 ok, 1 failure, 3 missing dependency.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="make_model3_fixture")
    p.add_argument("--datagen", required=True)
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)
    try:
        import onnx
        import onnxruntime as ort
    except ImportError as exc:
        print(f"[m3-fixture] missing dependency: {exc}", file=sys.stderr)
        return 3
    import export_model3_onnx
    import model3_depth_plane as m3
    import train_model3

    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    ds = out / "fixture.nospdp"
    r = subprocess.run([str(Path(args.datagen).resolve()), "--out", str(ds), "--views", "8", "--rays", "16", "--seed", "1337",
                        "--radius-scales", "1,2", "--max-budget", "3"], capture_output=True, text=True)
    if r.returncode != 0:
        print(f"[m3-fixture] datagen exited {r.returncode}: {r.stderr[-300:]}", file=sys.stderr)
        return 1
    import io
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = train_model3.main(["--dataset", str(ds), "--strategy", "interleaved", "--seeds", "1337",
                                "--out-dir", str(out / "runs"), "--epochs", "1"])
    runs = [ln.split(": ", 1)[1].strip() for ln in buf.getvalue().splitlines() if ln.startswith("[model3] run dir: ")]
    if rc != 0 or len(runs) != 1:
        print("[m3-fixture] training failed", file=sys.stderr)
        return 1
    onnx_path = out / "m3.onnx"
    if export_model3_onnx.main(["--run", runs[0], "--out", str(onnx_path)]) != 0:
        return 1
    model = onnx.load(str(onnx_path))
    del model.metadata_props[:]
    onnx.save(model, str(out / "m3_unbound.onnx"))

    rng = np.random.default_rng(20261016)
    poses = rng.standard_normal((16, 7)).astype(np.float32)
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    dl, al, off, pres = sess.run(list(m3.OUTPUT_NAMES), {m3.INPUT_NAME: poses})
    expected = []
    for b in range(len(poses)):
        depth = int(np.argmax(dl[b]))  # numpy argmax keeps the first maximum
        planes = (0, 1, 3, 7)[depth]
        axis = [int(np.argmax(al[b, i])) if i < planes else -1 for i in range(7)]
        expected.append({"pose": [float(x) for x in poses[b]], "depth": depth, "axis": axis,
                         "offset": [float(np.clip(off[b, i], 0.05, 0.95)) for i in range(7)],
                         "present_model": [float(x) for x in pres[b]]})
    (out / "expected.json").write_text(json.dumps({"dataset_sha256": m3.sha256_file(ds), "poses": expected},
                                                  indent=1), encoding="utf-8")
    # The same decodes as plain text for the C++ test (no JSON parser needed there):
    # line 1 = dataset sha256; then per pose: 7 pose floats, depth, 7 axes, 7 offsets.
    lines = [m3.sha256_file(ds)]
    for e in expected:
        lines.append(" ".join([*(f"{x:.9g}" for x in e["pose"]), str(e["depth"]), *(str(a) for a in e["axis"]),
                               *(f"{x:.9g}" for x in e["offset"])]))
    (out / "expected.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[m3-fixture] wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
