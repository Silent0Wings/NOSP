"""
Generate the Python-ONNX-Runtime reference fixture for the C++ bridge test.

    tools\\training\\.venv\\Scripts\\python.exe tools/training/make_ort_reference.py

Runs the shipped Model 2 LUT graph (assets/neural/nosp_model2_lut.onnx) through
onnxruntime on a fixed, seeded set of 16 camera_pose rows and writes the inputs
and the reference outputs to tests/neural/fixtures/model2_ort_reference.txt.
tests/neural/test_ort_bridge_reference.cpp reads that file and requires the C++
OnnxRuntimeBridge to reproduce every output within 1e-6.

Fixture format (one record per line, '#' lines are comments):
    in  <row> <28 float32 values>                       Fourier features
    out <row> <axis_offset x4> <view_depth_distance x1> reference outputs

Values are written with %.9g, which round-trips every float32 exactly, so the
C++ side compares the same bits the Python side fed in.

The script is deterministic: the same model and the same onnxruntime build
always produce the same file. It never collects data and never trains.
Exit codes: 0 ok, 2 model or output contract mismatch.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]

DEFAULT_MODEL = REPO / "assets" / "neural" / "nosp_model2_lut.onnx"
DEFAULT_OUT = REPO / "tests" / "neural" / "fixtures" / "model2_ort_reference.txt"

SEED = 20261028
ROWS = 16
POSE_WIDTH = 28
INPUT_NAME = "camera_pose"
OUTPUT_NAMES = ("axis_offset", "view_depth_distance")
OUTPUT_WIDTHS = {"axis_offset": 4, "view_depth_distance": 1}


def fixed_inputs() -> np.ndarray:
    """16 seeded rows in [-1, 1]; row 0 is all zeros and row 1 all ones."""
    rng = np.random.default_rng(SEED)
    rows = rng.uniform(-1.0, 1.0, size=(ROWS, POSE_WIDTH)).astype(np.float32)
    rows[0, :] = 0.0
    rows[1, :] = 1.0
    return rows


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def make_session(model: Path) -> ort.InferenceSession:
    options = ort.SessionOptions()
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    return ort.InferenceSession(str(model), sess_options=options,
                                providers=["CPUExecutionProvider"])


def check_contract(session: ort.InferenceSession) -> None:
    inputs = session.get_inputs()
    outputs = session.get_outputs()
    if [i.name for i in inputs] != [INPUT_NAME]:
        raise SystemExit(f"model input names {[i.name for i in inputs]} != [{INPUT_NAME!r}]")
    if sorted(o.name for o in outputs) != sorted(OUTPUT_NAMES):
        raise SystemExit(f"model output names {[o.name for o in outputs]} != {list(OUTPUT_NAMES)}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)

    model = args.model.resolve()
    session = make_session(model)
    check_contract(session)

    inputs = fixed_inputs()
    lines = [
        "# model2_ort_reference v1",
        f"# model: {model.relative_to(REPO).as_posix()} sha256={sha256_of(model)}",
        f"# producer: tools/training/make_ort_reference.py onnxruntime={ort.__version__} "
        f"numpy={np.__version__} (ORT_ENABLE_ALL, intra_op_threads=1, sequential)",
        f"# seed={SEED} rows={ROWS} pose_width={POSE_WIDTH}",
        "# outputs: axis_offset[4] view_depth_distance[1]",
    ]

    for row in range(ROWS):
        pose = inputs[row:row + 1, :]
        result = dict(zip((o.name for o in session.get_outputs()),
                          session.run(None, {INPUT_NAME: pose})))
        values_in = " ".join(f"{float(v):.9g}" for v in pose[0])
        lines.append(f"in {row} {values_in}")
        parts = []
        for name in OUTPUT_NAMES:
            arr = np.asarray(result[name], dtype=np.float32).reshape(-1)
            if arr.size != OUTPUT_WIDTHS[name]:
                print(f"output {name} has {arr.size} values, expected {OUTPUT_WIDTHS[name]}",
                      file=sys.stderr)
                return 2
            parts.extend(f"{float(v):.9g}" for v in arr)
        lines.append(f"out {row} " + " ".join(parts))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    print(f"wrote {args.out} ({ROWS} rows, onnxruntime {ort.__version__})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
