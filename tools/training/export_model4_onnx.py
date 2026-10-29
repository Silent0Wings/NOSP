"""
Export a trained Model 4 checkpoint to ONNX (tools/training/export_model4_onnx.py).

    python tools/training/export_model4_onnx.py --checkpoint DIR/model4.pt --dataset DIR(or records.bin) --out model4.onnx

Graph: inputs "camera_pose" float32 [B, 7] (p xyz + q xyzw, raw), "depth_level"
float32 [B, 1] (shell index); output "structure_logits" float32 [B, C, n].
B is dynamic; opset 17; torch.onnx.export(dynamo=False).

Metadata (stamped with onnx_provenance.stamp_onnx), plus identity_props():
  nosp.dataset_sha256, nosp.checkpoint_sha256 (standard provenance keys),
  nosp.model4.version = "1", nosp.model4.variant, nosp.model4.workload,
  nosp.model4.cells, nosp.model4.slots, nosp.model4.levels,
  nosp.model4.slot_labels (JSON list), nosp.model4.slot_mask (JSON list of 0/1),
  nosp.model4.mesh_hash (16 hex digits), nosp.model4.split, nosp.model4.seed,
  nosp.model4.use_depth, nosp.model4.weights_sha256,
  nosp.model4.gate1_override (the recorded reason, "" when Gate 1 passed).

The checkpoint must match the dataset (dataset_sha256, cells, slots, levels), else the
export is refused (exit 2). The graph is checked with onnx.checker and
onnx_validation.check_ops_supported, then compared with torch under ONNX Runtime on
64 seeded rows (max abs diff <= 1e-5, exit 1 otherwise).

Exit codes: 0 ok, 1 export / validation / parity failure, 2 usage or unbound checkpoint,
3 missing dependency.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import List, Optional

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from nosp_gradient_schema import GradientFormatError, read_gradient_records  # noqa: E402
from nosp_train.model4_structure_selector import POSE_DIM, Model4  # noqa: E402

OPSET = 17
INPUT_NAMES = ("camera_pose", "depth_level")
OUTPUT_NAME = "structure_logits"
PARITY_TOL = 1e-5
PARITY_ROWS = 64
PARITY_SEED = 1337
VERSION = "1"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_model(ck: dict) -> Model4:
    model = Model4(ck["cells"], ck["slots"], ck["levels"], ck["pos_scale"], np.asarray(ck["slot_mask"], bool),
                   hidden=int(ck["hidden"]), depth=int(ck["depth"]), use_depth=bool(ck["use_depth"]))
    model.load_state_dict(ck["state_dict"])
    model.eval()
    return model


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="export_model4_onnx", description=__doc__.split("\n\n")[0])
    p.add_argument("--checkpoint", required=True)
    p.add_argument("--dataset", required=True, help="the records.bin (or directory) the checkpoint trained on")
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)
    try:
        import onnx
        import onnxruntime as ort
    except ImportError as exc:
        print(f"[model4-export] missing dependency: {exc}", file=sys.stderr)
        return 3

    ckpt_path = Path(args.checkpoint)
    if not ckpt_path.is_file():
        print("[model4-export] checkpoint not found", file=sys.stderr)
        return 2
    try:
        ds = read_gradient_records(args.dataset)
    except GradientFormatError as exc:
        print(f"[model4-export] {exc}", file=sys.stderr)
        return 2
    ck = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    if ck.get("dataset_sha256") != ds.sha256:
        print(f"[model4-export] checkpoint was trained on dataset {str(ck.get('dataset_sha256'))[:16]}..., "
              f"not {ds.sha256[:16]}...: refusing to export an unbound model", file=sys.stderr)
        return 2
    for key, want in (("cells", ds.cell_count), ("slots", ds.slot_count), ("levels", ds.level_count)):
        if int(ck.get(key, -1)) != want:
            print(f"[model4-export] checkpoint {key}={ck.get(key)} != dataset {want}", file=sys.stderr)
            return 2

    model = load_model(ck)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    dummy = (torch.zeros(2, POSE_DIM), torch.zeros(2, 1))
    dyn = {INPUT_NAMES[0]: {0: "B"}, INPUT_NAMES[1]: {0: "B"}, OUTPUT_NAME: {0: "B"}}
    torch.onnx.export(model, dummy, str(out), input_names=list(INPUT_NAMES), output_names=[OUTPUT_NAME],
                      dynamic_axes=dyn, opset_version=OPSET, dynamo=False)

    from onnx_provenance import (KEY_CHECKPOINT, KEY_DATASET, identity_props, read_onnx_provenance,
                                 stamp_onnx)
    from onnx_validation import check_ops_supported
    props = {
        **identity_props(),
        KEY_DATASET: ds.sha256,
        KEY_CHECKPOINT: _sha256_file(ckpt_path),
        "nosp.model4.version": VERSION,
        "nosp.model4.variant": str(ck["variant"]),
        "nosp.model4.workload": str(ck["workload"]),
        "nosp.model4.cells": str(ds.cell_count),
        "nosp.model4.slots": str(ds.slot_count),
        "nosp.model4.levels": str(ds.level_count),
        "nosp.model4.slot_labels": json.dumps(list(ck["slot_labels"])),
        "nosp.model4.slot_mask": json.dumps([int(bool(v)) for v in ck["slot_mask"]]),
        "nosp.model4.mesh_hash": f"{int(ck['mesh_hash']):016x}",
        "nosp.model4.split": str(ck["split"]),
        "nosp.model4.seed": str(ck["seed"]),
        "nosp.model4.use_depth": "1" if ck["use_depth"] else "0",
        "nosp.model4.weights_sha256": str(ck["weights_sha256"]),
        "nosp.model4.gate1_override": json.loads(ck["gate_override"])["reason"] if ck.get("gate_override") else "",
    }
    stamp_onnx(out, props)
    back = read_onnx_provenance(out)
    if any(back.get(k) != v for k, v in props.items() if k.startswith("nosp.") and k != "nosp.build_git_commit"):
        print("[model4-export] metadata did not round-trip", file=sys.stderr)
        return 1
    try:
        onnx.checker.check_model(onnx.load(str(out)))
        check_ops_supported(out)
    except Exception as exc:  # noqa: BLE001
        print(f"[model4-export] graph validation failed: {exc}", file=sys.stderr)
        return 1

    rng = np.random.default_rng(PARITY_SEED)
    pose = rng.standard_normal((PARITY_ROWS, POSE_DIM)).astype(np.float32)
    depth = rng.integers(0, ds.level_count, size=(PARITY_ROWS, 1)).astype(np.float32)
    sess = ort.InferenceSession(str(out), providers=["CPUExecutionProvider"])
    got = sess.run([OUTPUT_NAME], {INPUT_NAMES[0]: pose, INPUT_NAMES[1]: depth})[0]
    with torch.no_grad():
        want = model(torch.from_numpy(pose), torch.from_numpy(depth)).numpy()
    if got.shape != want.shape:
        print(f"[model4-export] shape {got.shape} != torch {want.shape}", file=sys.stderr)
        return 1
    diff = float(np.max(np.abs(got - want)))
    if not diff <= PARITY_TOL:
        print(f"[model4-export] ORT vs torch max |diff| {diff} > {PARITY_TOL}", file=sys.stderr)
        return 1
    print(f"[model4-export] wrote {out} (dataset {ds.sha256[:16]}..., C={ds.cell_count}, n={ds.slot_count}; "
          f"ORT == torch on {PARITY_ROWS} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
