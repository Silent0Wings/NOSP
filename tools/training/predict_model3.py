"""
Run an exported Model 3 ONNX on a split's held-out views and write the CSV v1
tree predictions `nosp_pred_eval --hier` scores (mode=tree, family 0, params
{axis, t, 0, 0}, heap slot order; model3_depth_plane.tree_rows).

    python tools/training/predict_model3.py --onnx M.onnx --dataset D.nospdp
        --strategy interleaved --out preds.csv [--views all]

The pose features are normalized with the ONNX's own stamped normalization
(`nosp.pose_norm_center` / `nosp.pose_norm_radius`), i.e. exactly as trained. The
header carries train_dataset_sha256 (the ONNX's nosp.dataset_sha256),
eval_dataset_sha256 (sha256 of the dataset's views; for the evaluator this is the
.nospds labels of the same views, passed with --eval-dataset) and model_sha256.
Exit 0 ok, 2 usage / unbound model, 3 missing dependency.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import model3_depth_plane as m3  # noqa: E402
from dataset_preprocessor import NormalizationStats  # noqa: E402
from nosp_depthplane_schema import read_dataset  # noqa: E402


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="predict_model3", description=__doc__.split("\n\n")[0])
    p.add_argument("--onnx", required=True)
    p.add_argument("--dataset", required=True, help="the .nospdp whose views are predicted")
    p.add_argument("--eval-dataset", default=None,
                   help="the .nospds labels nosp_pred_eval scores against (default: --dataset)")
    p.add_argument("--strategy", default="interleaved", choices=["interleaved", "cap_holdout", "distance_holdout"])
    p.add_argument("--views", default="test", choices=["test", "all"])
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)
    try:
        import onnxruntime as ort
    except ImportError as exc:
        print(f"[model3-predict] missing dependency: {exc}", file=sys.stderr)
        return 3
    from onnx_provenance import KEY_DATASET, is_bound, read_onnx_provenance
    meta = read_onnx_provenance(args.onnx)
    if not is_bound(meta) or "nosp.pose_norm_center" not in meta:
        print("[model3-predict] the ONNX is unbound or lacks its pose normalization: refusing", file=sys.stderr)
        return 2
    stats = NormalizationStats.from_dict({
        "center": [float(c) for c in meta["nosp.pose_norm_center"].split()],
        "radius": float(meta["nosp.pose_norm_radius"])})
    ds = read_dataset(args.dataset)
    idx = np.arange(len(ds)) if args.views == "all" else m3.splits_for(ds.records, args.strategy).test
    x = m3.pose_features(ds.records[idx], stats)
    sess = ort.InferenceSession(args.onnx, providers=["CPUExecutionProvider"])
    depth_logits, axis_logits, offset, _present = sess.run(list(m3.OUTPUT_NAMES), {m3.INPUT_NAME: x})
    _depth, axis, t = m3.decode(depth_logits, axis_logits, offset)
    view_ids = [int(v) for v in ds.records["viewpointId"][idx]]
    rows = m3.tree_rows(view_ids, axis, t)
    eval_ds = args.eval_dataset or args.dataset
    m3.write_tree_csv(Path(args.out), rows, model_sha256=m3.sha256_file(args.onnx), train_sha256=meta[KEY_DATASET],
                      eval_sha256=m3.sha256_file(eval_ds))
    print(f"[model3-predict] {len(view_ids)} views, {len(rows)} rows -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
