"""
Export a conditional `.nospfield` (K = 1) to `nosp_svm_surface.onnx`
(plan_svm_curved_occlusion_split.md §4.5, Stage 2 Item 5).

    in  "pose"           [N, 7] float32 (dynamic N)
    out "surface_coeffs" [N, 2D + 2] float32 = [a, b0, w*cos(u), w*sin(u)]
    u = H omega + S rho + Phi,  omega = (p - c)/|p - c|,  rho = log(|p - c| / R_b)

The quaternion columns are never read (pose[:, :3] only): a point's occlusion
from an eye at p does not depend on the camera's rotation.

    python tools/training/export_svm_surface_onnx.py --field F.nospfield --out M.onnx
        [--labels L.nospvis] [--parity 1000]

Parity: ONNX Runtime vs the float64 numpy closed form on `--parity` poses
(the label file's poses when given, otherwise random poses on a shell), with
max abs error <= 1e-5 (relative to 1 + |theta|), else exit 4. Metadata
(D, sigmas, rff seed, tau, labels CRC) goes in the ONNX metadata_props.
Exit codes: 0 ok, 2 usage, 3 missing dependency, 4 parity failure.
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

from train_svm_surface import FieldFile, read_field  # noqa: E402

PARITY_TOL = 1e-5


def closed_form(ff: FieldFile, pose: np.ndarray) -> np.ndarray:
    """theta for every row of pose (N, 7), float64."""
    p = pose[:, :3].astype(np.float64)
    d = p - ff.center
    ln = np.maximum(np.linalg.norm(d, axis=1), 1e-12)
    omega = d / ln[:, None]
    rho = np.log(ln / ff.radius)
    u = omega @ ff.H.astype(np.float64).T + rho[:, None] * ff.S.astype(np.float64) + ff.Phi.astype(np.float64)
    ws = ff.weights[0].astype(np.float64)
    w = ws[2:]
    n = pose.shape[0]
    return np.concatenate([np.full((n, 1), ws[0]), np.full((n, 1), ws[1]), w * np.cos(u), w * np.sin(u)], axis=1)


def build_module(ff: FieldFile):
    import torch

    class SurfaceCoeffs(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.register_buffer("c", torch.tensor(ff.center, dtype=torch.float32))
            self.register_buffer("H", torch.tensor(ff.H.T.copy(), dtype=torch.float32))
            self.register_buffer("S", torch.tensor(ff.S, dtype=torch.float32))
            self.register_buffer("Phi", torch.tensor(ff.Phi, dtype=torch.float32))
            self.register_buffer("w", torch.tensor(ff.weights[0, 2:], dtype=torch.float32))
            self.register_buffer("ab", torch.tensor(ff.weights[0, :2], dtype=torch.float32))
            self.inv_r = float(1.0 / ff.radius)

        def forward(self, pose):
            d = pose[:, 0:3] - self.c
            ln = torch.clamp(torch.sqrt((d * d).sum(dim=1, keepdim=True)), min=1e-12)
            omega = d / ln
            rho = torch.log(ln * self.inv_r)
            u = omega @ self.H + rho * self.S + self.Phi
            ab = self.ab.unsqueeze(0).expand(pose.shape[0], 2)
            return torch.cat([ab, self.w * torch.cos(u), self.w * torch.sin(u)], dim=1)

    return SurfaceCoeffs().eval()


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--field", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--labels", default=None, help="label file whose poses drive the parity check")
    ap.add_argument("--parity", type=int, default=1000)
    ap.add_argument("--opset", type=int, default=17)
    a = ap.parse_args(argv)
    try:
        import onnx
        import onnxruntime as ort
        import torch
    except ImportError as exc:
        print(f"[svm-export] missing dependency: {exc}", file=sys.stderr)
        return 3
    try:
        ff = read_field(a.field)
    except (OSError, ValueError) as exc:
        print(f"[svm-export] {exc}", file=sys.stderr)
        return 2
    if ff.weights.shape[0] != 1:
        print(f"[svm-export] field has K={ff.weights.shape[0]} weight sets; export needs a conditional field (K=1)",
              file=sys.stderr)
        return 2
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    mod = build_module(ff)
    dummy = torch.zeros(1, 7)
    dummy[0, 2] = float(ff.center[2] + 3.0 * ff.radius)
    torch.onnx.export(mod, (dummy,), str(out), input_names=["pose"], output_names=["surface_coeffs"],
                      dynamic_axes={"pose": {0: "N"}, "surface_coeffs": {0: "N"}}, opset_version=a.opset,
                      dynamo=False)
    model = onnx.load(str(out))
    labels_crc = ""
    poses: np.ndarray
    if a.labels:
        from svm_surface_dataset import read_labels
        d = read_labels(a.labels)
        labels_crc = str(d.payload_crc32)
        poses = d.pose[: a.parity].astype(np.float32)
    else:
        rng = np.random.default_rng(0)
        dirs = rng.normal(size=(a.parity, 3))
        dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
        pos = ff.center + dirs * ff.radius * rng.uniform(2.0, 6.0, (a.parity, 1))
        poses = np.concatenate([pos, np.tile([1.0, 0.0, 0.0, 0.0], (a.parity, 1))], axis=1).astype(np.float32)
    meta = {"nosp_contract": "svm_surface_v1", "D": str(ff.D), "sigma_x": repr(ff.sigma_x),
            "sigma_omega": repr(ff.sigma_omega), "sigma_rho": repr(ff.sigma_rho),
            "rff_seed": str(ff.rff_seed), "tau": repr(ff.tau), "labels_crc32": labels_crc,
            "coeff_count": str(2 * ff.D + 2)}
    for k, v in meta.items():
        p = model.metadata_props.add()
        p.key, p.value = k, v
    onnx.save(model, str(out))
    onnx.checker.check_model(str(out))
    sess = ort.InferenceSession(str(out), providers=["CPUExecutionProvider"])
    got = sess.run(["surface_coeffs"], {"pose": poses})[0].astype(np.float64)
    ref = closed_form(ff, poses)
    err = float(np.max(np.abs(got - ref) / (1.0 + np.abs(ref))))
    report = {"onnx": str(out), "poses": int(poses.shape[0]), "max_rel_err": err, "tol": PARITY_TOL,
              "coeff_count": 2 * ff.D + 2, "metadata": meta}
    out.with_suffix(".parity.json").write_text(json.dumps(report, indent=2), "utf-8")
    print(f"[svm-export] wrote {out}; parity max rel err {err:.3g} on {poses.shape[0]} poses")
    return 0 if err <= PARITY_TOL else 4


if __name__ == "__main__":
    sys.exit(main())
