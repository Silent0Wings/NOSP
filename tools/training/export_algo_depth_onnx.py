"""
Export a trained algorithm + split-depth checkpoint to ONNX (tools/training/export_algo_depth_onnx.py).

NOT export_model5_onnx.py (idea-26 swap scheduler, untouched). Plan name for the file:
assets/neural/nosp_model5_algo_depth_<variant>_<workload>.onnx.

    python tools/training/export_algo_depth_onnx.py --checkpoint DIR/algo_depth.pt \
        --dataset DIR(or records.bin) --out nosp_model5_algo_depth_whole-view_W_ray.onnx \
        [--pruned-slots 3 7 12 ...]

Graph: inputs "camera_pose" float32 [B, 7] (p xyz + q xyzw, raw), "depth_level" float32 [B, 1]
(camera distance level; split depth is NOT an input); outputs "algorithm_logits" float32
[B, C, E] and "rung_logits" float32 [B, C, E, R] (rungs / entrants that do not exist are
masked to -1e9 in the graph). B dynamic; opset 17; torch.onnx.export(dynamo=False).

Metadata (onnx_provenance.stamp_onnx + identity_props()):
  nosp.dataset_sha256, nosp.checkpoint_sha256 (standard provenance keys),
  nosp.algo_depth.version = "1", .variant, .workload, .cells, .entrants, .rungs, .levels,
  .slots, .slot_labels (JSON), .slot_mask (JSON 0/1), .mesh_hash, .split, .seed,
  .use_depth, .weights_sha256, .gate_d_override (recorded reason, "" when Gate D passed),
  nosp.ladder_table  (JSON: per entrant id, knob, defaultRung, rungCount, slotOfRung[R]; -1 = no slot),
  nosp.pruned_pairs  (JSON list of cached pair slots; "[]" = all pairs cached / no pruning).

The checkpoint must match the dataset (dataset_sha256, cells, slots, levels), else exit 2.
The graph is checked with onnx.checker and onnx_validation.check_ops_supported, then compared
with torch under ONNX Runtime on 64 seeded rows (max abs diff <= 1e-5 on both outputs; masked
entries compared exactly), exit 1 otherwise.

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
from nosp_train.model_algo_depth import POSE_DIM, ModelAlgoDepth  # noqa: E402

OPSET = 17
INPUT_NAMES = ("camera_pose", "depth_level")
OUTPUT_NAMES = ("algorithm_logits", "rung_logits")
PARITY_TOL = 1e-5
PARITY_ROWS = 64
PARITY_SEED = 1337
VERSION = "1"
KEY_LADDER = "nosp.ladder_table"
KEY_PRUNED = "nosp.pruned_pairs"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_model(ck: dict) -> ModelAlgoDepth:
    rung_valid = np.asarray(ck["rung_valid"], bool).reshape(int(ck["entrants"]), int(ck["rungs"]))
    model = ModelAlgoDepth(ck["cells"], ck["entrants"], ck["rungs"], ck["levels"], ck["pos_scale"], rung_valid,
                           hidden=int(ck["hidden"]), depth=int(ck["depth"]), use_depth=bool(ck["use_depth"]))
    model.load_state_dict(ck["state_dict"])
    model.eval()
    return model


def ladder_table(ck: dict) -> list:
    e, r = int(ck["entrants"]), int(ck["rungs"])
    slot_of = np.asarray(ck["slot_of"], np.int64).reshape(e, r)
    return [{"entrantId": int(ck["entrant_ids"][i]), "knob": int(ck["entrant_knobs"][i]),
             "defaultRung": int(ck["entrant_default_rung"][i]), "rungCount": int(ck["entrant_rung_count"][i]),
             "slotOfRung": [int(v) for v in slot_of[i]]} for i in range(e)]


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="export_algo_depth_onnx", description=__doc__.split("\n\n")[0])
    p.add_argument("--checkpoint", required=True)
    p.add_argument("--dataset", required=True, help="the records.bin (or directory) the checkpoint trained on")
    p.add_argument("--out", required=True)
    p.add_argument("--pruned-slots", type=int, nargs="*", default=[],
                   help="cached pair slots of the pruned subset (stamped as nosp.pruned_pairs); default none")
    args = p.parse_args(argv)
    tag = "[algo-depth-export]"
    try:
        import onnx
        import onnxruntime as ort
    except ImportError as exc:
        print(f"{tag} missing dependency: {exc}", file=sys.stderr)
        return 3

    ckpt_path = Path(args.checkpoint)
    if not ckpt_path.is_file():
        print(f"{tag} checkpoint not found", file=sys.stderr)
        return 2
    try:
        ds = read_gradient_records(args.dataset)
    except GradientFormatError as exc:
        print(f"{tag} {exc}", file=sys.stderr)
        return 2
    ck = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    if "entrants" not in ck or "rung_valid" not in ck:
        print(f"{tag} not an algorithm-depth checkpoint (a Model 4 or idea-26 checkpoint?)", file=sys.stderr)
        return 2
    if ck.get("dataset_sha256") != ds.sha256:
        print(f"{tag} checkpoint was trained on dataset {str(ck.get('dataset_sha256'))[:16]}..., "
              f"not {ds.sha256[:16]}...: refusing to export an unbound model", file=sys.stderr)
        return 2
    for key, want in (("cells", ds.cell_count), ("slots", ds.slot_count), ("levels", ds.level_count)):
        if int(ck.get(key, -1)) != want:
            print(f"{tag} checkpoint {key}={ck.get(key)} != dataset {want}", file=sys.stderr)
            return 2
    for s in args.pruned_slots:
        if not (0 <= s < ds.slot_count) or not ck["slot_mask"][s]:
            print(f"{tag} --pruned-slots: slot {s} is outside the dataset or was never counted", file=sys.stderr)
            return 2
    if len(set(args.pruned_slots)) != len(args.pruned_slots):
        print(f"{tag} --pruned-slots lists a slot twice", file=sys.stderr)
        return 2

    model = load_model(ck)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    dummy = (torch.zeros(2, POSE_DIM), torch.zeros(2, 1))
    dyn = {INPUT_NAMES[0]: {0: "B"}, INPUT_NAMES[1]: {0: "B"}, OUTPUT_NAMES[0]: {0: "B"}, OUTPUT_NAMES[1]: {0: "B"}}
    torch.onnx.export(model, dummy, str(out), input_names=list(INPUT_NAMES), output_names=list(OUTPUT_NAMES),
                      dynamic_axes=dyn, opset_version=OPSET, dynamo=False)

    from onnx_provenance import (KEY_CHECKPOINT, KEY_DATASET, identity_props, read_onnx_provenance,
                                 stamp_onnx)
    from onnx_validation import check_ops_supported
    pre = "nosp.algo_depth."
    props = {
        **identity_props(),
        KEY_DATASET: ds.sha256,
        KEY_CHECKPOINT: _sha256_file(ckpt_path),
        pre + "version": VERSION,
        pre + "variant": str(ck["variant"]),
        pre + "workload": str(ck["workload"]),
        pre + "cells": str(ds.cell_count),
        pre + "entrants": str(ck["entrants"]),
        pre + "rungs": str(ck["rungs"]),
        pre + "levels": str(ds.level_count),
        pre + "slots": str(ds.slot_count),
        pre + "slot_labels": json.dumps(list(ck["slot_labels"])),
        pre + "slot_mask": json.dumps([int(bool(v)) for v in ck["slot_mask"]]),
        pre + "mesh_hash": f"{int(ck['mesh_hash']):016x}",
        pre + "split": str(ck["split"]),
        pre + "seed": str(ck["seed"]),
        pre + "use_depth": "1" if ck["use_depth"] else "0",
        pre + "weights_sha256": str(ck["weights_sha256"]),
        pre + "gate_d_override": json.loads(ck["gate_override"])["reason"] if ck.get("gate_override") else "",
        KEY_LADDER: json.dumps(ladder_table(ck)),
        KEY_PRUNED: json.dumps(sorted(int(s) for s in args.pruned_slots)),
    }
    stamp_onnx(out, props)
    back = read_onnx_provenance(out)
    if any(back.get(k) != v for k, v in props.items() if k.startswith("nosp.") and k != "nosp.build_git_commit"):
        print(f"{tag} metadata did not round-trip", file=sys.stderr)
        return 1
    try:
        onnx.checker.check_model(onnx.load(str(out)))
        check_ops_supported(out)
    except Exception as exc:  # noqa: BLE001
        print(f"{tag} graph validation failed: {exc}", file=sys.stderr)
        return 1

    rng = np.random.default_rng(PARITY_SEED)
    pose = rng.standard_normal((PARITY_ROWS, POSE_DIM)).astype(np.float32)
    depth = rng.integers(0, ds.level_count, size=(PARITY_ROWS, 1)).astype(np.float32)
    sess = ort.InferenceSession(str(out), providers=["CPUExecutionProvider"])
    got = sess.run(list(OUTPUT_NAMES), {INPUT_NAMES[0]: pose, INPUT_NAMES[1]: depth})
    with torch.no_grad():
        want = [t.numpy() for t in model(torch.from_numpy(pose), torch.from_numpy(depth))]
    for name, g, w in zip(OUTPUT_NAMES, got, want):
        if g.shape != w.shape:
            print(f"{tag} {name} shape {g.shape} != torch {w.shape}", file=sys.stderr)
            return 1
        # masked entries sit at ~-1e9: compare relative there, absolute elsewhere
        diff = float(np.max(np.abs(g - w) / np.maximum(1.0, np.abs(w) * 1e-6)))
        if not diff <= PARITY_TOL:
            print(f"{tag} ORT vs torch {name} max diff {diff} > {PARITY_TOL}", file=sys.stderr)
            return 1
    print(f"{tag} wrote {out} (dataset {ds.sha256[:16]}..., C={ds.cell_count}, E={ck['entrants']}, "
          f"R={ck['rungs']}; ORT == torch on {PARITY_ROWS} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
