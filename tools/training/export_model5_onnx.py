"""
Export a trained Model 5 checkpoint to the swap scheduler ONNX contract
(include/nosp/neural/SwapScheduler.hpp, "ONNX contract (Model 5)").

    python tools/training/export_model5_onnx.py --checkpoint DIR/model5.pt --dataset DIR/schedule.nospsws --out DIR/model5.onnx

Graph: input "swap_features" float32 [B, F_in]; outputs "delta_logits" [B, H+1]
(index H = no swap within the horizon) and "target_logits" [B, K]. B is dynamic,
opset 17, exported with torch.onnx.export(dynamo=False).

Metadata (nosp.* keys, stamped with onnx_provenance.stamp_onnx):
  nosp.swap.k, nosp.swap.horizon, nosp.swap.feature_layout, nosp.swap.feature_count,
  nosp.swap.mesh_sha256, nosp.swap.pose_sha256   (the contract keys, from the
                                                  .nospsws provenance block)
  nosp.swap.segments     N, the dataset's segment count
  nosp.swap.grid         provenance gridResolution (decimal)
  nosp.swap.alpha        provenance alpha, f"{alpha:.9g}"
  nosp.swap.segmentation_fp  provenance segmentationFp, lowercase hex (64 digits)
  nosp.swap.lambda       the dataset's lambda, repr(float)
  nosp.swap.dataset_sha256 (sha256 of the .nospsws FILE bytes), nosp.swap.checkpoint_sha256,
  nosp.swap.regime, nosp.swap.ablation, nosp.swap.ce_weight, nosp.swap.version = "1"

The checkpoint must match the dataset: its dataset_sha256, K, H and F_in must
equal the dataset's, else the export is refused (exit 2). After export, the
graph runs in ONNX Runtime on 64 seeded feature rows and is compared with torch
(max abs diff <= 1e-5 on both heads; exit 1 otherwise).

Exit codes: 0 ok, 1 export or parity failure, 2 usage / unbound checkpoint,
3 missing dependency.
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
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from nosp_train.model5_swap_scheduler import (  # noqa: E402
    FEATURE_LAYOUT,
    Model5,
    SwapFormatError,
    read_nospsws,
)

OPSET = 17
INPUT_NAME = "swap_features"
OUTPUT_NAMES = ("delta_logits", "target_logits")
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


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="export_model5_onnx", description=__doc__.split("\n\n")[0])
    p.add_argument("--checkpoint", required=True, help="model5.pt written by train_model5.py")
    p.add_argument("--dataset", required=True, help="the .nospsws the checkpoint was trained on")
    p.add_argument("--out", required=True, help="output .onnx path")
    args = p.parse_args(argv)
    try:
        import onnx  # noqa: F401
        import onnxruntime as ort
    except ImportError as exc:
        print(f"[model5-export] missing dependency: {exc}", file=sys.stderr)
        return 3

    ckpt_path = Path(args.checkpoint)
    ds_path = Path(args.dataset)
    if not ckpt_path.is_file() or not ds_path.is_file():
        print("[model5-export] checkpoint or dataset file not found", file=sys.stderr)
        return 2
    try:
        dataset = read_nospsws(ds_path)
    except (OSError, SwapFormatError) as exc:
        print(f"[model5-export] {exc}", file=sys.stderr)
        return 2
    ck = torch.load(ckpt_path, map_location="cpu", weights_only=True)

    if ck.get("dataset_sha256") != dataset.sha256:
        print(f"[model5-export] checkpoint was trained on dataset {str(ck.get('dataset_sha256'))[:16]}..., "
              f"not {dataset.sha256[:16]}...: refusing to export an unbound model", file=sys.stderr)
        return 2
    for key, want in (("k", dataset.k), ("horizon", dataset.horizon), ("f_in", dataset.feature_count)):
        if int(ck.get(key, -1)) != want:
            print(f"[model5-export] checkpoint {key}={ck.get(key)} != dataset {want}", file=sys.stderr)
            return 2
    if int(ck.get("feature_layout", -1)) != FEATURE_LAYOUT:
        print("[model5-export] checkpoint feature layout is not v1", file=sys.stderr)
        return 2

    model = Model5(dataset.feature_count, dataset.k, dataset.horizon,
                   hidden=int(ck["hidden"]), depth=int(ck["depth"]), ablation=str(ck["ablation"]))
    model.load_state_dict(ck["state_dict"])
    model.eval()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    dummy = torch.zeros(2, dataset.feature_count, dtype=torch.float32)
    dyn = {INPUT_NAME: {0: "B"}, **{name: {0: "B"} for name in OUTPUT_NAMES}}
    torch.onnx.export(model, (dummy,), str(out), input_names=[INPUT_NAME], output_names=list(OUTPUT_NAMES),
                      dynamic_axes=dyn, opset_version=OPSET, dynamo=False)

    from onnx_provenance import read_onnx_provenance, stamp_onnx
    prov = dataset.provenance
    props = {
        "nosp.swap.k": str(dataset.k),
        "nosp.swap.horizon": str(dataset.horizon),
        "nosp.swap.feature_layout": str(FEATURE_LAYOUT),
        "nosp.swap.feature_count": str(dataset.feature_count),
        "nosp.swap.mesh_sha256": prov.mesh_sha256,
        "nosp.swap.pose_sha256": prov.pose_sha256,
        "nosp.swap.segments": str(dataset.n),
        "nosp.swap.grid": str(prov.grid_resolution),
        "nosp.swap.alpha": f"{prov.alpha:.9g}",
        "nosp.swap.segmentation_fp": prov.segmentation_fp,
        "nosp.swap.lambda": repr(float(dataset.lambda_)),
        "nosp.swap.dataset_sha256": dataset.sha256,
        "nosp.swap.checkpoint_sha256": _sha256_file(ckpt_path),
        "nosp.swap.regime": str(ck.get("regime", "")),
        "nosp.swap.ablation": str(ck["ablation"]),
        "nosp.swap.ce_weight": f"{float(ck.get('ce_weight', 0.0)):.9g}",
        "nosp.swap.version": VERSION,
    }
    stamp_onnx(out, props)
    back = read_onnx_provenance(out)
    if any(back.get(key) != value for key, value in props.items()):
        print("[model5-export] metadata did not round-trip", file=sys.stderr)
        return 1

    rng = np.random.default_rng(PARITY_SEED)
    x = rng.standard_normal((PARITY_ROWS, dataset.feature_count)).astype(np.float32)
    sess = ort.InferenceSession(str(out), providers=["CPUExecutionProvider"])
    got = sess.run(list(OUTPUT_NAMES), {INPUT_NAME: x})
    with torch.no_grad():
        want = [t.numpy() for t in model(torch.from_numpy(x))]
    for name, g, w in zip(OUTPUT_NAMES, got, want):
        if g.shape != w.shape:
            print(f"[model5-export] {name}: shape {g.shape} != torch {w.shape}", file=sys.stderr)
            return 1
        diff = float(np.max(np.abs(g - w))) if g.size else 0.0
        if not diff <= PARITY_TOL:
            print(f"[model5-export] {name}: ORT vs torch max |diff| {diff} > {PARITY_TOL}", file=sys.stderr)
            return 1
    print(f"[model5-export] wrote {out} (dataset {dataset.sha256[:16]}..., K={dataset.k}, H={dataset.horizon}, "
          f"ablation={ck['ablation']}; ORT == torch on {PARITY_ROWS} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
