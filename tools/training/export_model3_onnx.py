"""
Export a trained Model 3 run to the frozen ONNX contract
(`.ignore/implementation/depthplane_frozen_contract.md` section 4).

    python tools/training/export_model3_onnx.py --run RUN_DIR --out nosp_model3_depth_plane.onnx

Graph: input `camera_pose` float32 [B, 7]; outputs `depth_logits` [B, 4],
`node_axis_logits` [B, 7, 3], `node_offset` [B, 7] (in [0.1, 0.9] by
construction), `node_present` [B, 7] (slot < 2^argmax(depth) - 1). B is dynamic,
opset 17. Metadata: the run's dataset binding (onnx_provenance: dataset / mesh /
checkpoint sha256, scene source), `nosp.budget_mode=symmetric`, `nosp.version=1`,
and the pose normalization (`nosp.pose_features=p_hat_quat7`,
`nosp.pose_norm_center`, `nosp.pose_norm_radius`, Model 1's keys). After export
the graph is run in ONNX Runtime on 64 seeded poses and compared with torch
(max abs diff <= 1e-5; node_present exactly equal). Exit 0 ok, 1 export or
parity failure, 2 usage / unbound run, 3 missing dependency.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import model3_depth_plane as m3  # noqa: E402

OPSET = 17


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="export_model3_onnx", description=__doc__.split("\n\n")[0])
    p.add_argument("--run", required=True, help="a train_model3.py run directory")
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)
    try:
        import onnx  # noqa: F401
        import onnxruntime as ort
        import torch
    except ImportError as exc:
        print(f"[model3-export] missing dependency: {exc}", file=sys.stderr)
        return 3
    run = Path(args.run)
    man_path, ckpt_path, stats_path = run / "manifest.json", run / "checkpoint.pt", run / "norm_stats.json"
    for f in (man_path, ckpt_path, stats_path):
        if not f.is_file():
            print(f"[model3-export] missing {f}", file=sys.stderr)
            return 2
    man = json.loads(man_path.read_text(encoding="utf-8"))
    ds = Path((man.get("dataset") or {}).get("path", ""))
    if not ds.is_file() or m3.sha256_file(ds) != (man.get("dataset") or {}).get("sha256"):
        print(f"[model3-export] the run's dataset {ds} is missing or no longer has the trained sha256: "
              f"refusing to export an unbound model", file=sys.stderr)
        return 2
    ck = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    model = m3.build_model(int(ck["hidden"]), int(ck["depth"]))
    model.load_state_dict(ck["state_dict"])
    model.eval()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    dummy = torch.zeros(2, 7, dtype=torch.float32)
    dyn = {m3.INPUT_NAME: {0: "B"}, **{n: {0: "B"} for n in m3.OUTPUT_NAMES}}
    torch.onnx.export(model, (dummy,), str(out), input_names=[m3.INPUT_NAME], output_names=list(m3.OUTPUT_NAMES),
                      dynamic_axes=dyn, opset_version=OPSET, dynamo=False)

    from onnx_provenance import provenance_for_dataset, stamp_onnx, read_onnx_provenance
    stats = m3.load_stats(stats_path)
    props = dict(provenance_for_dataset(ds, ckpt_path))
    props.update({"nosp.budget_mode": "symmetric", "nosp.version": "1", "nosp.pose_features": "p_hat_quat7",
                  "nosp.pose_norm_center": " ".join(f"{float(c):.9g}" for c in stats.center),
                  "nosp.pose_norm_radius": f"{float(stats.radius):.9g}"})
    stamp_onnx(out, props)
    back = read_onnx_provenance(out)
    if any(back.get(k) != v for k, v in props.items()):
        print("[model3-export] metadata did not round-trip", file=sys.stderr)
        return 1

    # ORT vs torch on seeded poses (dynamic batch 64).
    rng = np.random.default_rng(1337)
    x = rng.standard_normal((64, 7)).astype(np.float32)
    sess = ort.InferenceSession(str(out), providers=["CPUExecutionProvider"])
    got = sess.run(list(m3.OUTPUT_NAMES), {m3.INPUT_NAME: x})
    with torch.no_grad():
        want = [t.numpy() for t in model(torch.from_numpy(x))]
    for name, g, w in zip(m3.OUTPUT_NAMES, got, want):
        if g.shape != w.shape:
            print(f"[model3-export] {name}: shape {g.shape} != torch {w.shape}", file=sys.stderr)
            return 1
        diff = float(np.max(np.abs(g - w))) if g.size else 0.0
        if (name == "node_present" and not np.array_equal(g, w)) or diff > 1e-5:
            print(f"[model3-export] {name}: ORT vs torch max |diff| {diff}", file=sys.stderr)
            return 1
    off = got[2]
    if off.size and (off.min() < m3.OFFSET_LO - 1e-6 or off.max() > m3.OFFSET_LO + m3.OFFSET_HI + 1e-6):
        print("[model3-export] node_offset left [0.1, 0.9]", file=sys.stderr)
        return 1
    print(f"[model3-export] wrote {out} (bound to dataset {props['nosp.dataset_sha256'][:16]}...; "
          f"ORT == torch on 64 poses)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
