"""Export a Model D checkpoint to ONNX (opset 17).

    python export_dsb_onnx.py --checkpoint DIR/model_seed0.pt --dataset train.nospdsb --out model_d.onnx

Contract (matches cpp/src/DsbSceneStart.cpp): input "scene_face_descriptor" float32 [B,35] (dynamic B,
standardization baked in); outputs "root_mode_logits" [B,4], "root_t" [B,1] in [0.1,0.9], "alpha_logits"
[B,5], "leaf_logits" [B,3].
Metadata: nosp.dsb.version, descriptor_dims, candidate_space, config_hash, dataset_sha256 (+ standard
nosp.dataset_sha256 / nosp.checkpoint_sha256), weights_sha256, seed, plus identity_props().
Parity vs torch under ONNX Runtime on ALL dataset rows, max abs diff <= 1e-5.
Exit codes: 0 ok, 1 export / validation / parity failure, 2 usage or unbound checkpoint, 3 missing dependency.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path
from typing import List, Optional

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
TRAINING = HERE.parents[3] / "tools" / "training"       # read-only import of provenance helpers
for _p in (HERE, TRAINING):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from dsb_dataset import DESCRIPTOR_DIMS, DsbFormatError, drop_eval_rows, read_dsb  # noqa: E402
from dsb_model import INPUT_NAME, OUTPUT_NAMES, DsbModel, weights_sha256  # noqa: E402

OPSET = 17
PARITY_TOL = 1e-5
VERSION = "1"


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_model(ck: dict) -> DsbModel:
    m = DsbModel(np.asarray(ck["mean"], np.float32), np.asarray(ck["std"], np.float32),
                 hidden=int(ck["hidden"]), depth=int(ck["depth"]))
    m.load_state_dict(ck["state_dict"])
    m.eval()
    return m


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="export_dsb_onnx", description=__doc__.split("\n\n")[0])
    p.add_argument("--checkpoint", required=True)
    p.add_argument("--dataset", required=True)
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)
    try:
        import onnx
        import onnxruntime as ort
        from onnx_provenance import KEY_CHECKPOINT, KEY_DATASET, identity_props, read_onnx_provenance, stamp_onnx
    except ImportError as exc:
        print(f"[dsb-export] missing dependency: {exc}", file=sys.stderr)
        return 3
    ckpt_path = Path(args.checkpoint)
    if not ckpt_path.is_file():
        print("[dsb-export] checkpoint not found", file=sys.stderr)
        return 2
    try:
        ds = drop_eval_rows(read_dsb(args.dataset))
    except (DsbFormatError, OSError) as exc:
        print(f"[dsb-export] {exc}", file=sys.stderr)
        return 2
    ck = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    if ck.get("dataset_sha256") != ds.file_sha256:
        print("[dsb-export] checkpoint was not trained on this dataset: refusing to export an unbound model",
              file=sys.stderr)
        return 2
    for key, want in (("descriptor_dims", ds.descriptor_dims), ("candidate_space", ds.candidate_space)):
        if int(ck.get(key, -1)) != want:
            print(f"[dsb-export] checkpoint {key}={ck.get(key)} != dataset {want}", file=sys.stderr)
            return 2
    if ck.get("config_hash") != ds.config_hash.hex():
        print("[dsb-export] checkpoint config hash != dataset config hash", file=sys.stderr)
        return 2

    model = load_model(ck)
    if weights_sha256(model) != ck.get("weights_sha256"):
        print("[dsb-export] checkpoint weights do not match their recorded hash", file=sys.stderr)
        return 2
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    dyn = {INPUT_NAME: {0: "B"}, **{n: {0: "B"} for n in OUTPUT_NAMES}}
    torch.onnx.export(model, (torch.zeros(2, DESCRIPTOR_DIMS),), str(out), input_names=[INPUT_NAME],
                      output_names=list(OUTPUT_NAMES), dynamic_axes=dyn, opset_version=OPSET, dynamo=False)
    props = {
        **identity_props(),
        KEY_DATASET: ds.file_sha256,
        KEY_CHECKPOINT: _sha256_file(ckpt_path),
        "nosp.dsb.version": VERSION,
        "nosp.dsb.descriptor_dims": str(ds.descriptor_dims),
        "nosp.dsb.candidate_space": str(ds.candidate_space),
        "nosp.dsb.config_hash": ds.config_hash.hex(),
        "nosp.dsb.weights_sha256": str(ck["weights_sha256"]),
        "nosp.dsb.seed": str(ck["seed"]),
    }
    stamp_onnx(out, props)
    back = read_onnx_provenance(out)
    if any(back.get(k) != v for k, v in props.items() if k != "nosp.build_git_commit"):
        print("[dsb-export] metadata did not round-trip", file=sys.stderr)
        return 1
    try:
        onnx.checker.check_model(onnx.load(str(out)))
    except Exception as exc:  # noqa: BLE001
        print(f"[dsb-export] graph validation failed: {exc}", file=sys.stderr)
        return 1

    x = ds.descriptors()
    sess = ort.InferenceSession(str(out), providers=["CPUExecutionProvider"])
    got = sess.run(list(OUTPUT_NAMES), {INPUT_NAME: x})
    with torch.no_grad():
        want = model(torch.as_tensor(x))
    worst = max(float(np.abs(g - w.numpy()).max()) for g, w in zip(got, want))
    print(f"[dsb-export] parity max abs diff {worst:.3e} over {len(x)} rows (tol {PARITY_TOL:g})")
    if not worst <= PARITY_TOL:
        return 1
    print(f"[dsb-export] wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
