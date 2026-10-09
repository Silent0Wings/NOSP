"""
Recursive node-wise predictor training CLI
(tools/training/train_recursive_predictor.py).

Contract: ``playground/09_recursive_node_wise_predictor/CONTRACT.md`` §3.5.

    python tools/training/train_recursive_predictor.py \\
        --hier PATH.hier --mesh external/3d/bunny.obj.txt \\
        --out-dir out/recursive --seeds 1337,7 --epochs 30

What it trains: the labeler's own greedy decisions, imitated node by node. Every
node of every TRAINING view contributes the record's label ``(axis, t, is_leaf)``
and the loss is

    L = CE(axis_logits, axis) + MSE(t_offset, t) + BCE(is_leaf, is_leaf)

The axis cross-entropy and the offset MSE are computed over INTERNAL nodes only:
a leaf record carries ``axis == -1`` and a placeholder ``t``, so it has no axis
class to imitate and no meaningful offset -- imitating it would teach the head a
label the labeler never produced. The leaf flag is supervised on EVERY node,
which is where leaf records carry their information.

Held-out views
--------------
``--views-holdout`` (default 12, contract §3.5) views are removed before
training. The split is by view INDEX with a fixed seed (``SPLIT_SEED``), so it is
reproducible and independent of any training seed, and held-out views are never
seen by the optimizer.

Outputs, per seed, under ``<out-dir>/seed<seed>/``:

    model.onnx    the frozen §4 step graph (``models_recursive.export_onnx``)
    metrics.json  losses, held-out accuracy, counts, timing
    run.json      seed, epochs, dataset fingerprint, held-out view indices

and one ``[recursive] run dir: <dir>`` line on stdout per seed -- the line the
playground's ``_shared/stages.py`` stage greps for.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]  # tools/training/train_recursive_predictor.py
TRAINING_DIR = REPO_ROOT / "tools" / "training"
for _extra in (str(TRAINING_DIR), str(REPO_ROOT)):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from nosp_hier_features import (HIER_MAX_DEPTH, NODE_FEATURE_COUNT,  # noqa: E402
                               ViewSamples, build_dataset_samples)
from nosp_hier_schema import HierDatasetError, load_hier_dataset  # noqa: E402
from nosp_train.models_recursive import (DEFAULT_LEVELS, DEFAULT_MAX_NODES,  # noqa: E402
                                        RecursiveNodeModel, count_parameters,
                                        export_onnx)

#: Fixed seed for the held-out view split. Deliberately NOT a CLI flag: the split
#: must be identical across seeds so seed-to-seed variance is training variance.
SPLIT_SEED = 1337
#: Contract §3.5 default: 12 of 48 views.
DEFAULT_VIEWS_HOLDOUT = 12
#: Epochs per seed when ``--epochs`` is not given.
DEFAULT_EPOCHS = 30
#: ``--quick`` (contract §5): 2 epochs, 2 held-out views, still end to end.
QUICK_EPOCHS = 2
QUICK_VIEWS_HOLDOUT = 2

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_MISSING_INPUT = 3


DEFAULT_MESH = REPO_ROOT / "external" / "3d" / "bunny.obj.txt"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="train_recursive_predictor",
        description="Train the recursive node-wise split predictor on a .hier tree dataset.")
    p.add_argument("--hier", required=True,
                   help="NOSPHIE v1 dataset from nosp_hier_datagen (--out PATH.hier)")
    p.add_argument("--mesh", default=str(DEFAULT_MESH),
                   help=f"source OBJ the .hier was built from "
                        f"(default: the canonical {DEFAULT_MESH.name}; the C++ CLIs use "
                        f"the same default when given no --mesh)")
    p.add_argument("--out-dir", required=True,
                   help="output directory; with --seeds one seed<seed>/ subdirectory per "
                        "seed, with --seed this directory IS the run directory")
    p.add_argument("--seed", type=int, default=None,
                   help="single training seed; writes straight into --out-dir (this is "
                        "what the playground flow's train stage passes)")
    p.add_argument("--seeds", default=None,
                   help="comma-separated training seeds (one run dir per seed)")
    p.add_argument("--epochs", type=int, default=None,
                   help=f"epochs per seed (default {DEFAULT_EPOCHS}; --quick uses {QUICK_EPOCHS})")
    p.add_argument("--views-holdout", type=int, default=None,
                   help=f"held-out view count (default {DEFAULT_VIEWS_HOLDOUT}); "
                        f"--quick uses {QUICK_VIEWS_HOLDOUT}")
    p.add_argument("--device", default="cpu", help="torch device (default cpu)")
    p.add_argument("--levels", type=int, default=DEFAULT_LEVELS,
                   help=f"levels unrolled in the exported graph (default {DEFAULT_LEVELS})")
    p.add_argument("--max-nodes", type=int, default=DEFAULT_MAX_NODES,
                   help=f"static batch of the exported graph (default {DEFAULT_MAX_NODES})")
    p.add_argument("--lr", type=float, default=1e-3, help="Adam learning rate")
    p.add_argument("--quick", action="store_true",
                   help="fast end-to-end smoke: 2 epochs, 2 held-out views")
    return p


def parse_seeds(text: str) -> List[int]:
    seeds: List[int] = []
    for chunk in str(text).split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        try:
            seeds.append(int(chunk))
        except ValueError as exc:
            raise ValueError(f"--seeds must be comma-separated integers, got {text!r}") from exc
    if not seeds:
        raise ValueError("--seeds must contain at least one integer")
    return seeds


def resolve_seeds(args) -> Tuple[List[int], bool]:
    """
    ``(seeds, flat_run_dir)``.

    ``--seed S`` (what the playground flow's train stage passes) means "this
    ``--out-dir`` IS the run directory", so a single seed writes ``model.onnx`` /
    ``metrics.json`` / ``run.json`` directly there. ``--seeds a,b`` keeps the
    contract §3.5 shape of one ``seed<seed>/`` subdirectory per seed. Giving both
    is refused rather than silently preferring one.
    """
    if args.seed is not None and args.seeds is not None:
        raise ValueError("give either --seed or --seeds, not both")
    if args.seed is not None:
        return [int(args.seed)], True
    if args.seeds is not None:
        return parse_seeds(args.seeds), False
    return [1337], True


def sha256_of(path: Path) -> str:
    """SHA-256 of a file, as the run's dataset fingerprint (never estimated)."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def split_views(view_count: int, holdout: int) -> Tuple[List[int], List[int]]:
    """
    Deterministic train/held-out view split by view INDEX (``SPLIT_SEED``).

    Returns ``(train_indices, holdout_indices)``. At least one view always stays
    in training, and ``holdout`` is clamped to ``view_count - 1``.
    """
    if view_count < 2:
        raise HierDatasetError(
            f"the dataset has {view_count} view(s); a train/held-out split needs "
            f"at least 2 -- regenerate with nosp_hier_datagen --views N (N >= 4)")
    holdout = max(1, min(int(holdout), view_count - 1))
    order = np.random.default_rng(SPLIT_SEED).permutation(view_count)
    holdout_indices = sorted(int(i) for i in order[:holdout])
    train_indices = sorted(int(i) for i in order[holdout:])
    return train_indices, holdout_indices


def _to_tensors(samples: Sequence[ViewSamples], device: str):
    """One tensor batch per view (parent indices are per-tree, so views never merge)."""
    import torch

    batches = []
    for sample in samples:
        batches.append({
            "features": torch.as_tensor(sample.features, dtype=torch.float32, device=device),
            "camera": torch.as_tensor(sample.camera, dtype=torch.float32, device=device),
            "parent_index": torch.as_tensor(sample.parent_index, dtype=torch.int64, device=device),
            "axis": torch.as_tensor(sample.axis, dtype=torch.int64, device=device),
            "t": torch.as_tensor(sample.t, dtype=torch.float32, device=device),
            "is_leaf": torch.as_tensor(sample.is_leaf, dtype=torch.float32, device=device),
            "internal": torch.as_tensor(sample.axis >= 0, dtype=torch.bool, device=device),
        })
    return batches


def compute_loss(model: RecursiveNodeModel,
                 batches: Sequence[Dict],
                 levels: int):
    """
    ``L = CE(axis) + MSE(t) + BCE(is_leaf)`` over the whole training split.

    Returns ``(total, parts)`` where ``parts`` carries the three raw terms and the
    counts they were averaged over. Axis CE and offset MSE use the internal-node
    mask; a split with no internal node contributes a graph-connected zero rather
    than a NaN.
    """
    import torch
    import torch.nn.functional as F

    from nosp_train.models_recursive import batched_recursive_forward

    zero = torch.zeros((), dtype=torch.float32)
    n_internal = 0
    n_nodes = 0
    ce_sum = zero
    mse_sum = zero
    bce_sum = zero

    for batch in batches:
        axis_logits, t_offset, is_leaf, _hidden = batched_recursive_forward(
            model, batch["features"], batch["camera"], batch["parent_index"],
            levels=levels)
        mask = batch["internal"]
        count = int(mask.sum().item())
        if count > 0:
            ce_sum = ce_sum + F.cross_entropy(axis_logits[mask], batch["axis"][mask],
                                              reduction="sum")
            mse_sum = mse_sum + F.mse_loss(t_offset[mask], batch["t"][mask].reshape(-1, 1),
                                           reduction="sum")
            n_internal += count
        bce_sum = bce_sum + F.binary_cross_entropy(
            is_leaf.reshape(-1), batch["is_leaf"].reshape(-1), reduction="sum")
        n_nodes += int(batch["is_leaf"].numel())

    axis_ce = ce_sum / n_internal if n_internal else zero
    t_mse = mse_sum / n_internal if n_internal else zero
    leaf_bce = bce_sum / n_nodes if n_nodes else zero
    total = axis_ce + t_mse + leaf_bce
    parts = {
        "axis_ce": float(axis_ce.detach().item()),
        "t_mse": float(t_mse.detach().item()),
        "leaf_bce": float(leaf_bce.detach().item()),
        "total": float(total.detach().item()),
        "internal_nodes": n_internal,
        "nodes": n_nodes,
    }
    return total, parts


def evaluate(model: RecursiveNodeModel,
             batches: Sequence[Dict],
             levels: int) -> Dict[str, float]:
    """Held-out metrics: axis accuracy, offset MAE and leaf accuracy."""
    import torch

    from nosp_train.models_recursive import batched_recursive_forward

    model.eval()
    internal_total = 0
    axis_correct = 0
    t_abs_error = 0.0
    leaf_total = 0
    leaf_correct = 0
    with torch.no_grad():
        for batch in batches:
            axis_logits, t_offset, is_leaf, _hidden = batched_recursive_forward(
                model, batch["features"], batch["camera"], batch["parent_index"],
                levels=levels)
            mask = batch["internal"]
            count = int(mask.sum().item())
            if count > 0:
                predicted = axis_logits[mask].argmax(dim=1)
                target = batch["axis"][mask]
                axis_correct += int((predicted == target).sum().item())
                t_abs_error += float((t_offset[mask].reshape(-1)
                                      - batch["t"][mask].reshape(-1)).abs().sum().item())
                internal_total += count
            leaf_pred = (is_leaf.reshape(-1) >= 0.5).to(torch.float32)
            leaf_correct += int((leaf_pred == batch["is_leaf"].reshape(-1)).sum().item())
            leaf_total += int(batch["is_leaf"].numel())
    model.train()
    return {
        "axis_accuracy": (axis_correct / internal_total) if internal_total else 0.0,
        "t_mae": (t_abs_error / internal_total) if internal_total else 0.0,
        "leaf_accuracy": (leaf_correct / leaf_total) if leaf_total else 0.0,
        "internal_nodes": internal_total,
        "nodes": leaf_total,
    }


def run_seed(seed: int,
             train_batches: Sequence[Dict],
             holdout_batches: Sequence[Dict],
             *,
             epochs: int,
             levels: int,
             max_nodes: int,
             lr: float,
             device: str) -> Tuple[RecursiveNodeModel, Dict[str, float], Dict[str, float]]:
    """Train one seed. Returns ``(model, first_epoch_parts, last_epoch_parts)``."""
    import torch

    torch.manual_seed(int(seed))
    np.random.seed(int(seed) % (1 << 32))
    model = RecursiveNodeModel().to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=float(lr))

    model.train()
    first_parts: Dict[str, float] = {}
    last_parts: Dict[str, float] = {}
    for epoch in range(int(epochs)):
        optimizer.zero_grad(set_to_none=True)
        total, parts = compute_loss(model, train_batches, levels)
        if parts["nodes"]:
            total.backward()
            optimizer.step()
        if epoch == 0:
            first_parts = parts
        last_parts = parts
    model.eval()
    return model, first_parts, last_parts


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    out_dir = Path(args.out_dir)
    hier_path = Path(args.hier)
    mesh_path = Path(args.mesh)

    if not hier_path.is_file():
        print(f"[recursive] MISSING INPUT: hierarchical dataset {hier_path} does not exist.",
              file=sys.stderr)
        print("[recursive] Build it with the C++ tool: "
              "nosp_hier_datagen --mesh external/3d/bunny.obj.txt --out "
              f"{hier_path}", file=sys.stderr)
        return EXIT_MISSING_INPUT
    if not mesh_path.is_file():
        print(f"[recursive] MISSING INPUT: mesh {mesh_path} does not exist "
              f"(the canonical asset is external/3d/bunny.obj.txt).", file=sys.stderr)
        return EXIT_MISSING_INPUT

    try:
        seeds, flat_run_dir = resolve_seeds(args)
    except ValueError as exc:
        print(f"[recursive] {exc}", file=sys.stderr)
        return EXIT_USAGE

    # --quick must finish in well under a minute on CPU (contract §5): 2 epochs
    # and 2 held-out views unless the caller pinned either explicitly.
    default_epochs = QUICK_EPOCHS if args.quick else DEFAULT_EPOCHS
    epochs = int(args.epochs) if args.epochs is not None else default_epochs
    views_holdout = args.views_holdout
    if views_holdout is None:
        views_holdout = QUICK_VIEWS_HOLDOUT if args.quick else DEFAULT_VIEWS_HOLDOUT

    try:
        import torch  # noqa: F401  (fails fast with a clear message)
    except ImportError:
        print("[recursive] torch is not installed; run this with "
              "tools\\training\\.venv\\Scripts\\python.exe", file=sys.stderr)
        return EXIT_MISSING_INPUT

    try:
        header, _views, _nodes = load_hier_dataset(hier_path)
        train_indices, holdout_indices = split_views(header.view_count, views_holdout)
        print(f"[recursive] dataset={hier_path} views={header.view_count} "
              f"nodes={header.node_count} train_views={len(train_indices)} "
              f"holdout_views={len(holdout_indices)} split_seed={SPLIT_SEED}")
        build_started = time.perf_counter()
        train_samples = build_dataset_samples(hier_path, mesh_path, train_indices)
        holdout_samples = build_dataset_samples(hier_path, mesh_path, holdout_indices)
        build_seconds = time.perf_counter() - build_started
    except (HierDatasetError, ValueError, OSError) as exc:
        print(f"[recursive] FAILED to build features: {exc}", file=sys.stderr)
        return EXIT_MISSING_INPUT

    train_batches = _to_tensors(train_samples, args.device)
    holdout_batches = _to_tensors(holdout_samples, args.device)
    train_nodes = sum(s.node_count for s in train_samples)
    holdout_nodes = sum(s.node_count for s in holdout_samples)
    print(f"[recursive] features built in {build_seconds:.3f}s "
          f"train_nodes={train_nodes} holdout_nodes={holdout_nodes} "
          f"featureDim={NODE_FEATURE_COUNT} maxDepth={HIER_MAX_DEPTH}")

    fingerprint = sha256_of(hier_path)
    mesh_fingerprint = sha256_of(mesh_path)
    out_dir.mkdir(parents=True, exist_ok=True)

    for seed in seeds:
        run_dir = out_dir if flat_run_dir else (out_dir / f"seed{seed}")
        run_dir.mkdir(parents=True, exist_ok=True)
        started = time.perf_counter()
        model, first_parts, last_parts = run_seed(
            seed, train_batches, holdout_batches,
            epochs=epochs, levels=int(args.levels), max_nodes=int(args.max_nodes),
            lr=float(args.lr), device=args.device)
        train_seconds = time.perf_counter() - started

        holdout_metrics = evaluate(model, holdout_batches, int(args.levels))

        onnx_path = export_onnx(model, run_dir / "model.onnx",
                                levels=int(args.levels), max_nodes=int(args.max_nodes))
        onnx_sha = sha256_of(onnx_path)

        metrics = {
            "seed": int(seed),
            "epochs": int(epochs),
            # Top-level aliases the playground flow's train stage reads directly
            # (scripts/stages_recursive.py greps exactly these two names).
            "best_holdout_axis_accuracy": float(holdout_metrics["axis_accuracy"]),
            "final_loss": float(last_parts.get("total", float("nan"))),
            "best_loss": float(last_parts.get("total", float("nan"))),
            "levels": int(args.levels),
            "max_nodes": int(args.max_nodes),
            "device": str(args.device),
            "quick": bool(args.quick),
            "parameters": count_parameters(model),
            "train": {
                "views": len(train_indices),
                "nodes": train_nodes,
                "internal_nodes": last_parts.get("internal_nodes", 0),
                "first_epoch": first_parts,
                "last_epoch": last_parts,
            },
            "holdout": {
                "views": len(holdout_indices),
                "nodes": holdout_nodes,
                **holdout_metrics,
            },
            "timing": {
                "feature_build_seconds": round(build_seconds, 6),
                "train_seconds": round(train_seconds, 6),
            },
        }
        run_record = {
            "seed": int(seed),
            "epochs": int(epochs),
            "levels": int(args.levels),
            "max_nodes": int(args.max_nodes),
            "lr": float(args.lr),
            "device": str(args.device),
            "quick": bool(args.quick),
            "hier": str(hier_path),
            "hier_sha256": fingerprint,
            "mesh": str(mesh_path),
            "mesh_sha256": mesh_fingerprint,
            "view_count": int(header.view_count),
            "node_count": int(header.node_count),
            "holdout_view_indices": holdout_indices,
            "train_view_indices": train_indices,
            "split_seed": SPLIT_SEED,
            "model_onnx": str(onnx_path),
            "model_onnx_sha256": onnx_sha,
        }
        (run_dir / "metrics.json").write_text(
            json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (run_dir / "run.json").write_text(
            json.dumps(run_record, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        print(f"[recursive] run dir: {run_dir}")
        print(f"[recursive] seed={seed} epochs={epochs} params={metrics['parameters']} "
              f"loss {first_parts.get('total', float('nan')):.6f} -> "
              f"{last_parts.get('total', float('nan')):.6f} "
              f"(axis_ce={last_parts.get('axis_ce', 0.0):.6f}, "
              f"t_mse={last_parts.get('t_mse', 0.0):.6f}, "
              f"leaf_bce={last_parts.get('leaf_bce', 0.0):.6f})")
        print(f"[recursive] seed={seed} holdout axisAccuracy_holdout="
              f"{holdout_metrics['axis_accuracy']:.4f} "
              f"t_mae={holdout_metrics['t_mae']:.4f} "
              f"leaf_accuracy={holdout_metrics['leaf_accuracy']:.4f} "
              f"views={len(holdout_indices)} nodes={holdout_nodes}")
        print(f"[recursive] seed={seed} wrote {onnx_path.name} "
              f"(sha256={onnx_sha[:16]}, {onnx_path.stat().st_size} bytes) "
              f"in {train_seconds:.3f}s")

    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
