"""
Model 2 memorization on a real ordered path (backlog `model2-learned-lut`).

model2_learned_lut.extract_trajectory_from_dataset sorts scattered Fibonacci views by
azimuth, so idea 15's "trajectory" jumps in elevation between neighbours. This script
trains the same model with the same regime on a dataset collected along a path
(`nosp_datagen --path great_circle` or `helix`), keeping the file's record order, and
reports the path's own step size next to what the azimuth sort gives on the same count
of scattered views. It is a new file on purpose: idea 15's verdict hashes the imported
module, so editing that module would stale the verdict.

Usage:
    python tools/training/model2_path_memorization.py --dataset PATH.nospds --out-dir DIR
        [--scatter-dataset PATH.nospds] [--epochs 250] [--lr 3e-3] [--hidden 128]
        [--depth 2] [--seed 1337]

Exit codes: 0 memorization targets met, 4 not met, 2 bad input.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[2]
_TRAINING_DIR = _REPO_ROOT / "tools" / "training"
for _path in (str(_TRAINING_DIR), str(_REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import dataset_preprocessor as dp  # noqa: E402
import feature_encoder  # noqa: E402
import model2_learned_lut as m2  # noqa: E402

ORDERED_KINDS = ("great_circle", "helix")
LOG = "[model2_path]"


def mean_step_deg(positions: np.ndarray, center: np.ndarray, closed: bool) -> float:
    """Mean angle in degrees, seen from `center`, between consecutive positions."""
    d = positions - center
    d = d / np.linalg.norm(d, axis=1, keepdims=True)
    nxt = np.roll(d, -1, axis=0) if closed else d[1:]
    cur = d if closed else d[:-1]
    cos = np.clip(np.sum(cur * nxt, axis=1), -1.0, 1.0)
    return float(np.degrees(np.arccos(cos)).mean())


def azimuth_sort_order(positions: np.ndarray, count: int) -> np.ndarray:
    """The selection extract_trajectory_from_dataset makes; kept here so it can be measured."""
    thetas = np.arctan2(positions[:, 2], positions[:, 0])
    order = np.argsort(thetas)
    if len(order) > count:
        order = order[:: max(1, len(order) // count)][:count]
    return order


def read_provenance(dataset: Path) -> Dict[str, Any]:
    side = Path(str(dataset) + ".provenance.json")
    if not side.is_file():
        raise ValueError(f"no provenance beside {dataset}")
    return json.loads(side.read_text(encoding="utf-8"))


def scene_sphere(prov: Dict[str, Any]) -> "tuple[np.ndarray, float]":
    """Bounds centre and half-diagonal: the sphere the runtime's encoder is given."""
    lo = np.array([prov["aabb_min_x"], prov["aabb_min_y"], prov["aabb_min_z"]], dtype=np.float64)
    hi = np.array([prov["aabb_max_x"], prov["aabb_max_y"], prov["aabb_max_z"]], dtype=np.float64)
    return (lo + hi) * 0.5, float(np.linalg.norm(hi - lo) * 0.5)


def load_path(dataset: Path) -> Dict[str, Any]:
    """Records in file order, which nosp_datagen documents as path order."""
    prov = read_provenance(dataset)
    kind = prov.get("orbit_path_kind", "scatter")
    if kind not in ORDERED_KINDS:
        raise ValueError(f"{dataset} was collected as '{kind}', not an ordered path {ORDERED_KINDS}")
    _, records = dp.read_dataset(dataset)
    if len(records) == 0:
        raise ValueError(f"{dataset} has no records")
    center, radius = scene_sphere(prov)
    px, py, pz = records["pose"]["posX"], records["pose"]["posY"], records["pose"]["posZ"]
    features = feature_encoder.encode_pose_numpy(
        px, py, pz,
        target_x=float(center[0]), target_y=float(center[1]), target_z=float(center[2]),
        bounding_radius=radius,
        fov_degrees=records["pose"]["fov"],
        include_fourier=True,
        fourier_bands=4,
    )
    return {
        "kind": kind,
        "center": center,
        "radius": radius,
        "positions": np.column_stack([px, py, pz]).astype(np.float64),
        "features": features,
        "best_axis": np.asarray(records["bestAxis"], dtype=np.int64),
        "best_t": np.asarray(records["bestT"], dtype=np.float32),
        "best_depth": np.asarray(records["viewDepthBestDistance"], dtype=np.float32),
        "cost_vector": np.asarray(records["costVector"], dtype=np.float64),
        "best_cost": np.asarray(records["bestCost"], dtype=np.float64),
        "sah_cost": np.asarray(records["sahCost"], dtype=np.float64),
    }


def priced_cost(path: Dict[str, Any], pred_axis: np.ndarray, pred_t: np.ndarray) -> Dict[str, Any]:
    """Each prediction's cell in the measured cost vector, snapped to the 0.02 grid."""
    cells = pred_axis * 51 + np.clip(np.rint(pred_t * 50.0).astype(np.int64), 0, 50)
    costs = path["cost_vector"][np.arange(len(cells)), cells]
    finite = np.isfinite(costs)
    return {
        "non_finite_cells": int((~finite).sum()),
        "mean_c_pred_over_c_best": float((costs[finite] / path["best_cost"][finite]).mean()) if finite.any() else None,
        "mean_c_pred_over_c_sah": float((costs[finite] / path["sah_cost"][finite]).mean()) if finite.any() else None,
        "mean_c_best_over_c_sah": float((path["best_cost"] / path["sah_cost"]).mean()),
    }


def run(dataset: Path, out_dir: Path, scatter: Optional[Path], epochs: int, lr: float, hidden: int, depth: int,
        seed: int) -> Dict[str, Any]:
    import torch

    torch.manual_seed(seed)
    np.random.seed(seed)
    path = load_path(dataset)
    views = len(path["best_axis"])

    report: Dict[str, Any] = {
        "dataset": str(dataset),
        "path_kind": path["kind"],
        "views": views,
        "path_mean_step_deg": mean_step_deg(path["positions"], path["center"], closed=path["kind"] == "great_circle"),
        "distinct_best_axes": int(len(np.unique(path["best_axis"]))),
        "best_axis_changes_along_path": int((path["best_axis"][1:] != path["best_axis"][:-1]).sum()),
        "hparams": {"epochs": epochs, "lr": lr, "hidden": hidden, "depth": depth, "seed": seed},
    }
    if scatter is not None:
        _, recs = dp.read_dataset(scatter)
        pos = np.column_stack([recs["pose"]["posX"], recs["pose"]["posY"], recs["pose"]["posZ"]]).astype(np.float64)
        order = azimuth_sort_order(pos, views)
        sc_center, _ = scene_sphere(read_provenance(scatter))
        report["azimuth_sort_mean_step_deg"] = mean_step_deg(pos[order], sc_center, closed=True)
        report["azimuth_sort_source"] = str(scatter)

    model = m2.Model2LearnedLUT(in_dim=m2.INPUT_FEATURE_DIM, hidden_width=hidden, depth=depth)
    train = m2.train_memorized_lut(model, path["features"], path["best_axis"], path["best_t"], path["best_depth"],
                                   epochs=epochs, lr=lr)
    verify = m2.verify_lut_memorization(model, path["features"], path["best_axis"], path["best_t"], path["best_depth"])
    report["train"] = {k: v for k, v in train.items() if isinstance(v, (int, float, bool))}
    report["verify"] = {k: v for k, v in verify.items() if isinstance(v, (int, float, bool))}

    model.eval()
    with torch.no_grad():
        out, _ = model(torch.as_tensor(path["features"], dtype=torch.float32))
    report["cost"] = priced_cost(path, out[:, :3].argmax(dim=1).numpy(), out[:, 3].numpy())
    report["memorization_targets_met"] = bool(verify["passed"])

    out_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = out_dir / "model2_path.onnx"
    budget = m2.measure_size_and_latency_budget(model, onnx_path=onnx_path)
    report["onnx"] = str(onnx_path)
    report["file_size_mb"] = float(budget["file_size_mb"])
    (out_dir / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--scatter-dataset", type=Path, default=None,
                    help="scattered dataset; reports the azimuth sort's step on it for comparison")
    ap.add_argument("--epochs", type=int, default=250)
    ap.add_argument("--lr", type=float, default=3e-3)
    ap.add_argument("--hidden", type=int, default=128)
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--seed", type=int, default=1337)
    args = ap.parse_args()
    if not args.dataset.is_file():
        print(f"{LOG} no dataset at {args.dataset}", file=sys.stderr)
        return 2
    try:
        report = run(args.dataset, args.out_dir, args.scatter_dataset, args.epochs, args.lr, args.hidden, args.depth, args.seed)
    except ValueError as exc:
        print(f"{LOG} {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["memorization_targets_met"] else 4


if __name__ == "__main__":
    sys.exit(main())
