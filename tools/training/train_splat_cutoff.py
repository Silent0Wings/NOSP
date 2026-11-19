"""
Gaussian-splat view-cutoff predictor (plan_gaussian_splat_view_culling.md, Stage 2 Item 7;
playground idea 33, playground/33_gaussian_splat_view_culling/).

Reads the dataset written by `nosp_splat_datagen` (splat_dataset.csv, one row per view in
ring order) and learns, from the camera pose alone, the depth cutoff that the C++ oracle
found for that view:

  * t_scalar   one cutoff per view                       -> head [B, 1]
  * t_grid     one cutoff per cell of an 8x8 screen grid  -> head [B, 64]

Network: the `nosp_train` pose lift (PoseFourierEncoder) and residual MLP trunk (ResMLPBlock,
from nosp_train/model1_architecture.py), with two sigmoid heads. Targets are the oracle cutoffs
t in [0, 1]; a row with any value outside [0, 1] is refused, never clipped.

Input features (FEATURE_DIM = 14): nosp_train/feature_encoder.encode_pose_numpy on
(pos, tgt) with bounding_radius = the median camera distance of the TRAINING views (the
distance is normalised by that constant, `r_norm`), without its Fourier columns and without
its constant fov column (11 columns), followed by the unit up vector (3 columns). The
Fourier lift is done in-graph by PoseFourierEncoder.

Dataset columns: only the named columns below are read (DictReader, no column-count check), so the
absolute-depth columns z_scalar and z_grid_00..63 (which may be "inf") are ignored here.

Grid targets for screen cells with no visible content are the scalar oracle's t (a "don't care"
fill set by the C++ tool). The loss is NOT masked on those cells: they are trained like any other
cell, on that fill value.

Loss: SmoothL1 per head, where a prediction BELOW its target (a nearer cutoff, which culls
more and can break the image) costs UNDER_CUT_WEIGHT (= 4) times a prediction above it.

Calibration (conformal margin on the validation views): for each head,
    delta = max(0, quantile_0.99(t_target - t_pred))
The margin is ADDED to the prediction. The safe side is a farther cutoff (a larger t, which
culls less): adding delta moves the predictions to the safe side, subtracting it would move
them to the over-culling side. The scalar and grid heads have their own deltas (the grid
delta is shared by all 64 cells). The deltas are constants inside the exported graph:

    t_scalar = clamp(sigmoid(z_s) + delta_s, 0, 1)     [N, 1]
    t_grid   = clamp(sigmoid(z_g) + delta_g, 0, 1)     [N, 64]

so what the flow scores is what the deployed ONNX predicts.

Held-out split (view_id is the ring-order id from the dataset):
  test  = (view_id % 5 == 0)  OR  polar cap (camera direction y > cos 25 deg, from the target)
  val   = not test and view_id % 5 == 1           (calibration; no early stop on test)
  train = everything else
The polar-cap views are never trained on, which makes them an extrapolation test (idea 01's
cap_holdout style). The median distance and the margins come from the training / validation
views only.

Exit codes: 0 ok; 1 bad dataset or a failed ONNX parity check; 3 torch (or onnx /
onnxruntime) missing in this interpreter. Exit 3 means no model exists; nothing is
substituted for it (PLAYGROUND_RULES.md rule 9).

  python tools/training/train_splat_cutoff.py --dataset <splat_dataset.csv> --out <DIR>
         [--epochs 200] [--seed 1337] [--smoke]
"""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

import numpy as np

TRAINING = Path(__file__).resolve().parent
if str(TRAINING) not in sys.path:
    sys.path.insert(0, str(TRAINING))

from feature_encoder import encode_pose_numpy  # noqa: E402
from onnx_provenance import (  # noqa: E402
    KEY_CHECKPOINT, KEY_DATASET, KEY_MESH, KEY_SCENE_SOURCE, stamp_onnx)

try:
    import torch
    import torch.nn.functional as F
    TORCH_AVAILABLE = True
except ImportError:  # pragma: no cover - exit 3 from run()
    TORCH_AVAILABLE = False

EXIT_OK, EXIT_ERROR, EXIT_MISSING = 0, 1, 3

GRID_CELLS = 64
GRID_SIDE = 8
FEATURE_DIM = 14
FEATURE_CONTRACT = "pose14_v1"
ENCODER_FOV_DEG = 45.0          # the splat datasets are all at fov 45 deg (plan §1.3)
INTERLEAVE_MODULUS = 5          # every 5th view_id is held out
VALIDATION_RESIDUE = 1          # view_id % 5 == 1 (not held out) -> validation
CAP_HALF_ANGLE_DEG = 25.0       # polar cap: direction y > cos(25 deg)
UNDER_CUT_WEIGHT = 4.0          # pred < target costs 4x (over-cutting)
CONFORMAL_QUANTILE = 0.99
DEFAULT_HIDDEN = 128
DEFAULT_DEPTH = 4
DEFAULT_FOURIER_BANDS = 4
LEARNING_RATE = 1e-3
WEIGHT_DECAY = 1e-4
BATCH_SIZE = 64
SMOKE_EPOCHS = 3
PARITY_ROWS = 256
PARITY_TOL = 1e-5
OPSET = 17
INPUT_NAME = "features"
OUTPUT_NAMES = ("t_scalar", "t_grid")
SCENE_SOURCE_DEFAULT = "unknown"

REQUIRED_COLUMNS = (("view_id", "pos_x", "pos_y", "pos_z", "tgt_x", "tgt_y", "tgt_z",
                     "up_x", "up_y", "up_z", "t_scalar")
                    + tuple(f"t_grid_{i:02d}" for i in range(GRID_CELLS)))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# -- data ---------------------------------------------------------------------------------

def _columns(rows: Sequence[Dict[str, str]], cols: Sequence[str]) -> np.ndarray:
    return np.array([[float(r[c]) for c in cols] for r in rows], dtype=np.float64)


def load_rows(path: Path) -> Dict[str, Any]:
    """Parse splat_dataset.csv in row order (= ring order). Refuses duplicate view ids and
    targets outside [0, 1]; nothing is clipped."""
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        header = reader.fieldnames or []
        missing = [c for c in REQUIRED_COLUMNS if c not in header]
        if missing:
            raise ValueError(f"{path.name}: missing columns {missing[:6]}{' ...' if len(missing) > 6 else ''}")
        rows = list(reader)
    if not rows:
        raise ValueError(f"{path.name}: no rows")
    view_id = np.array([int(r["view_id"]) for r in rows], dtype=np.int64)
    if len(np.unique(view_id)) != len(view_id):
        raise ValueError("view_id is not unique; the split and the predictions are keyed by view_id")
    data = {
        "view_id": view_id,
        "pos": _columns(rows, ("pos_x", "pos_y", "pos_z")),
        "tgt": _columns(rows, ("tgt_x", "tgt_y", "tgt_z")),
        "up": _columns(rows, ("up_x", "up_y", "up_z")),
        "t_scalar": _columns(rows, ("t_scalar",)),
        "t_grid": _columns(rows, tuple(f"t_grid_{i:02d}" for i in range(GRID_CELLS))),
        "mesh_sha": rows[0].get("mesh_sha", "") or "",
    }
    for key in ("pos", "tgt", "up"):
        if not np.all(np.isfinite(data[key])):
            raise ValueError(f"{key} has non-finite values")
    for key in ("t_scalar", "t_grid"):
        arr = data[key]
        if not np.all(np.isfinite(arr)) or float(arr.min()) < 0.0 or float(arr.max()) > 1.0:
            raise ValueError(f"{key} must be finite and inside [0, 1]")
    return data


def distances(data: Dict[str, Any]) -> np.ndarray:
    return np.linalg.norm(data["pos"] - data["tgt"], axis=1)


def make_split(data: Dict[str, Any]) -> Dict[str, np.ndarray]:
    """Row indices of train / val / test (see the module docstring)."""
    vid = data["view_id"]
    dist = distances(data)
    if np.any(dist <= 1e-12):
        raise ValueError("a view sits on its target; the direction is undefined")
    unit_y = (data["pos"][:, 1] - data["tgt"][:, 1]) / dist
    cap = unit_y > math.cos(math.radians(CAP_HALF_ANGLE_DEG))
    interleaved = (vid % INTERLEAVE_MODULUS) == 0
    test = interleaved | cap
    val = (~test) & ((vid % INTERLEAVE_MODULUS) == VALIDATION_RESIDUE)
    train = ~(test | val)
    split = {"train": np.flatnonzero(train), "val": np.flatnonzero(val), "test": np.flatnonzero(test)}
    empty = [k for k, v in split.items() if v.size == 0]
    if empty:
        raise ValueError(f"empty split(s) {empty}: the dataset has too few views")
    split["_interleaved"] = int(interleaved.sum())
    split["_polar_cap"] = int(cap.sum())
    return split


def pose_features(pos: np.ndarray, tgt: np.ndarray, up: np.ndarray, median_distance: float) -> np.ndarray:
    """(N, FEATURE_DIM) float32 input of the network and of the deployed ONNX."""
    if not median_distance > 0.0:
        raise ValueError("median_distance must be positive")
    enc = encode_pose_numpy(pos[:, 0], pos[:, 1], pos[:, 2], tgt[:, 0], tgt[:, 1], tgt[:, 2],
                            bounding_radius=median_distance, fov_degrees=ENCODER_FOV_DEG,
                            include_fourier=False)
    enc = np.asarray(enc, dtype=np.float64)          # (N, 12); column 11 is the constant fov
    up_norm = np.linalg.norm(up, axis=1, keepdims=True)
    if np.any(up_norm < 1e-9):
        raise ValueError("a view has a zero up vector")
    feats = np.concatenate([enc[:, :11], up / up_norm], axis=1)
    return feats.astype(np.float32)


# -- network (torch only) ------------------------------------------------------------------

if TORCH_AVAILABLE:
    import torch.nn as nn
    from nosp_train.model1_architecture import PoseFourierEncoder, ResMLPBlock

    class SplatCutoffNet(nn.Module):
        """nosp_train pose lift + residual MLP trunk, two logit heads (scalar, 8x8 grid)."""

        def __init__(self, in_dim: int = FEATURE_DIM, hidden: int = DEFAULT_HIDDEN,
                     depth: int = DEFAULT_DEPTH, bands: int = DEFAULT_FOURIER_BANDS):
            super().__init__()
            self.encoder = PoseFourierEncoder(bands, in_dim, include_raw=True)
            self.stem = nn.Linear(self.encoder.out_dim, hidden)
            self.blocks = nn.ModuleList([ResMLPBlock(hidden) for _ in range(depth)])
            self.trunk_norm = nn.LayerNorm(hidden)
            self.scalar_head = nn.Linear(hidden, 1)
            self.grid_head = nn.Linear(hidden, GRID_CELLS)

        def forward(self, feats: "torch.Tensor"):
            h = self.stem(self.encoder(feats))
            for block in self.blocks:
                h = block(h)
            h = self.trunk_norm(h)
            return self.scalar_head(h), self.grid_head(h)   # logits

    class DeployedCutoffNet(nn.Module):
        """The graph that is exported: sigmoid heads plus the calibrated margins, clamped to [0, 1]."""

        def __init__(self, net: SplatCutoffNet, delta_scalar: float, delta_grid: float):
            super().__init__()
            self.net = net
            self.register_buffer("delta_scalar", torch.tensor(float(delta_scalar), dtype=torch.float32))
            self.register_buffer("delta_grid", torch.tensor(float(delta_grid), dtype=torch.float32))

        def forward(self, feats: "torch.Tensor"):
            z_s, z_g = self.net(feats)
            t_s = torch.clamp(torch.sigmoid(z_s) + self.delta_scalar, 0.0, 1.0)
            t_g = torch.clamp(torch.sigmoid(z_g) + self.delta_grid, 0.0, 1.0)
            return t_s, t_g

    def asymmetric_smooth_l1(pred: "torch.Tensor", target: "torch.Tensor") -> "torch.Tensor":
        """SmoothL1; an under-prediction (pred < target: a nearer, over-culling cutoff) costs
        UNDER_CUT_WEIGHT times an over-prediction."""
        base = F.smooth_l1_loss(pred, target, reduction="none")
        weight = torch.where(pred < target, torch.full_like(pred, UNDER_CUT_WEIGHT),
                             torch.ones_like(pred))
        return (weight * base).mean()

    def _batch_loss(net: "SplatCutoffNet", feats, t_s, t_g) -> "torch.Tensor":
        z_s, z_g = net(feats)
        return asymmetric_smooth_l1(torch.sigmoid(z_s), t_s) + asymmetric_smooth_l1(torch.sigmoid(z_g), t_g)

    def _sigmoid_heads(net: "SplatCutoffNet", feats) -> tuple:
        with torch.no_grad():
            z_s, z_g = net(feats)
            return (torch.sigmoid(z_s).numpy().astype(np.float64),
                    torch.sigmoid(z_g).numpy().astype(np.float64))


def _margin(diff: np.ndarray) -> float:
    """delta = max(0, 0.99 quantile of (target - prediction)) over every value of a head."""
    return max(0.0, float(np.quantile(diff.reshape(-1), CONFORMAL_QUANTILE)))


def _scene_source(dataset: Path) -> str:
    side = dataset.with_suffix(".json")
    if side.is_file():
        try:
            return str(json.loads(side.read_text(encoding="utf-8")).get("scene_source") or SCENE_SOURCE_DEFAULT)
        except (OSError, ValueError):
            pass
    return SCENE_SOURCE_DEFAULT


# -- run ----------------------------------------------------------------------------------

def run(args: argparse.Namespace) -> int:
    if not TORCH_AVAILABLE:
        print("[splat-cutoff] torch is not importable in this interpreter (tools/training/.venv). "
              "No model is trained and no stand-in predictions are written.", flush=True)
        return EXIT_MISSING
    try:
        import onnx
        import onnxruntime as ort
    except ImportError as exc:
        print(f"[splat-cutoff] {exc}: ONNX export and parity need onnx and onnxruntime. "
              "No model is written.", flush=True)
        return EXIT_MISSING

    dataset = Path(args.dataset).resolve()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    epochs = min(int(args.epochs), SMOKE_EPOCHS) if args.smoke else int(args.epochs)
    if epochs < 1:
        print("[splat-cutoff] --epochs must be >= 1", flush=True)
        return EXIT_ERROR

    data = load_rows(dataset)
    split = make_split(data)
    dist = distances(data)
    median = float(np.median(dist[split["train"]]))
    feats = pose_features(data["pos"], data["tgt"], data["up"], median)
    idx = {k: split[k] for k in ("train", "val", "test")}
    x = {k: torch.from_numpy(feats[v]) for k, v in idx.items()}
    y_s = {k: torch.from_numpy(data["t_scalar"][v].astype(np.float32)) for k, v in idx.items()}
    y_g = {k: torch.from_numpy(data["t_grid"][v].astype(np.float32)) for k, v in idx.items()}
    print(f"[splat-cutoff] views: train {idx['train'].size}, val {idx['val'].size}, test {idx['test'].size} "
          f"(interleaved {split['_interleaved']}, polar cap {split['_polar_cap']}); "
          f"median distance {median:.6g}", flush=True)

    torch.manual_seed(int(args.seed))
    gen = torch.Generator().manual_seed(int(args.seed))
    net = SplatCutoffNet()
    opt = torch.optim.Adam(net.parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)

    history = []
    best_loss, best_epoch, best_state = math.inf, -1, None
    n_train = x["train"].shape[0]
    for epoch in range(1, epochs + 1):
        net.train()
        order = torch.randperm(n_train, generator=gen)
        total, count = 0.0, 0
        for start in range(0, n_train, BATCH_SIZE):
            b = order[start:start + BATCH_SIZE]
            loss = _batch_loss(net, x["train"][b], y_s["train"][b], y_g["train"][b])
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += float(loss) * b.numel()
            count += b.numel()
        net.eval()
        with torch.no_grad():
            val_loss = float(_batch_loss(net, x["val"], y_s["val"], y_g["val"]))
        history.append({"epoch": epoch, "train_loss": total / max(count, 1), "val_loss": val_loss})
        print(f"[splat-cutoff] epoch {epoch}/{epochs} train {total / max(count, 1):.6f} val {val_loss:.6f}",
              flush=True)
        if math.isfinite(val_loss) and val_loss < best_loss:
            best_loss, best_epoch = val_loss, epoch
            best_state = copy.deepcopy(net.state_dict())
    if best_state is None:
        print("[splat-cutoff] no finite validation loss; nothing to calibrate", flush=True)
        return EXIT_ERROR
    net.load_state_dict(best_state)
    net.eval()

    # Conformal margins on the validation views (never on test).
    pv_s, pv_g = _sigmoid_heads(net, x["val"])
    tv_s = data["t_scalar"][idx["val"]]
    tv_g = data["t_grid"][idx["val"]]
    delta_s = _margin(tv_s - pv_s)
    delta_g = _margin(tv_g - pv_g)
    calibration = {
        "scalar_covered_views": float(np.mean((pv_s + delta_s) >= tv_s)),
        "grid_covered_cells": float(np.mean((pv_g + delta_g) >= tv_g)),
        "grid_covered_views_all_cells": float(np.mean(np.all((pv_g + delta_g) >= tv_g, axis=1))),
        "scalar_covered_views_before_margin": float(np.mean(pv_s >= tv_s)),
    }

    ckpt = out / "splat_cutoff.pt"
    torch.save({"state_dict": net.state_dict(), "feature_dim": FEATURE_DIM, "grid_cells": GRID_CELLS,
                "median_distance": median, "seed": int(args.seed)}, ckpt)

    # ONNX export of the deployed graph (margins inside), then provenance and checks.
    deployed = DeployedCutoffNet(net, delta_s, delta_g).eval()
    onnx_path = out / "splat_cutoff.onnx"
    dummy = torch.zeros(1, FEATURE_DIM, dtype=torch.float32)
    torch.onnx.export(deployed, (dummy,), str(onnx_path), input_names=[INPUT_NAME],
                      output_names=list(OUTPUT_NAMES),
                      dynamic_axes={INPUT_NAME: {0: "N"}, "t_scalar": {0: "N"}, "t_grid": {0: "N"}},
                      opset_version=OPSET, dynamo=False)
    stamp_onnx(onnx_path, {
        KEY_DATASET: sha256_file(dataset),
        KEY_MESH: str(data["mesh_sha"]),
        KEY_CHECKPOINT: sha256_file(ckpt),
        KEY_SCENE_SOURCE: _scene_source(dataset),
        "nosp.splat_feature_contract": FEATURE_CONTRACT,
        "nosp.median_distance": repr(median),
    })
    onnx.checker.check_model(str(onnx_path))

    n_par = min(PARITY_ROWS, int(x["val"].shape[0]))
    x_par = x["val"][:n_par]
    with torch.no_grad():
        ref_s, ref_g = deployed(x_par)
    ref_s, ref_g = ref_s.numpy(), ref_g.numpy()
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    got_s, got_g = sess.run(list(OUTPUT_NAMES), {INPUT_NAME: x_par.numpy()})
    parity_err = max(float(np.max(np.abs(got_s - ref_s))), float(np.max(np.abs(got_g - ref_g))))
    np.savez(out / "parity_ref.npz", features=x_par.numpy(), t_scalar=ref_s, t_grid=ref_g)
    if parity_err > PARITY_TOL:
        print(f"[splat-cutoff] ONNX parity FAILED: max abs error {parity_err:.3g} > {PARITY_TOL:g}", flush=True)
        return EXIT_ERROR

    split_ids = {k: data["view_id"][idx[k]].tolist() for k in ("train", "val", "test")}
    (out / "split.json").write_text(json.dumps(split_ids, indent=2), encoding="utf-8")
    report = {
        "nosp_contract": "splat_cutoff_v1",
        "dataset": str(dataset),
        "dataset_sha256": sha256_file(dataset),
        "smoke": bool(args.smoke),
        "seed": int(args.seed),
        "epochs_requested": int(args.epochs),
        "epochs_run": epochs,
        "best_epoch": best_epoch,
        "best_val_loss": best_loss,
        "history": history,
        "architecture": {"feature_dim": FEATURE_DIM, "fourier_bands": DEFAULT_FOURIER_BANDS,
                         "hidden": DEFAULT_HIDDEN, "depth": DEFAULT_DEPTH, "grid_cells": GRID_CELLS},
        "loss": {"smooth_l1": True, "under_cut_weight": UNDER_CUT_WEIGHT},
        "optim": {"adam_lr": LEARNING_RATE, "weight_decay": WEIGHT_DECAY, "batch": BATCH_SIZE},
        "feature_contract": FEATURE_CONTRACT,
        "median_distance": median,
        "split_counts": {k: int(v.size) for k, v in idx.items()},
        "split_rule": {"interleave_modulus": INTERLEAVE_MODULUS, "validation_residue": VALIDATION_RESIDUE,
                       "polar_cap_half_angle_deg": CAP_HALF_ANGLE_DEG,
                       "interleaved_views": split["_interleaved"], "polar_cap_views": split["_polar_cap"]},
        "margin": {"quantile": CONFORMAL_QUANTILE, "sign": "added to the prediction (safe side = farther cutoff)",
                   "delta_scalar": delta_s, "delta_grid": delta_g, "calibration": calibration},
        "onnx": str(onnx_path),
        "onnx_sha256": sha256_file(onnx_path),
        "checkpoint": str(ckpt),
        "parity": {"rows": n_par, "max_abs_err": parity_err, "tol": PARITY_TOL},
        "torch_version": torch.__version__,
        "onnx_version": onnx.__version__,
    }
    (out / "model_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[splat-cutoff] wrote {onnx_path.name}: best epoch {best_epoch}, val loss {best_loss:.6f}, "
          f"delta scalar {delta_s:.4f}, delta grid {delta_g:.4f}, parity {parity_err:.2g}", flush=True)
    return EXIT_OK


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", required=True, help="splat_dataset.csv from nosp_splat_datagen")
    ap.add_argument("--out", required=True, help="output directory")
    ap.add_argument("--epochs", type=int, default=200)
    ap.add_argument("--seed", type=int, default=1337)
    ap.add_argument("--smoke", action="store_true", help=f"at most {SMOKE_EPOCHS} epochs (wiring check)")
    return run(ap.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
