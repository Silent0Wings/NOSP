#!/usr/bin/env python3
"""
Model 4 (structure selector) training CLI (tools/training/train_model4.py).

Trains nosp_train/model4_structure_selector.Model4 on the records.bin written by
nosp_partitioner_gradient (read by nosp_gradient_schema) with the expected-cost
loss, over seeds x splits.

    python tools/training/train_model4.py --dataset DIR(or records.bin) \
        --gate1-verdict playground/_output/10_.../full/verdict.json \
        --variant whole-view --workload W_cull --out OUT

Gate 1 refusal: the verdict JSON the playground wrote is read first; when it
says NOTHING TO LEARN (verdict not PASS, or pooled net oracle gain < 1 % for the
chosen workload, or the file is missing / for another variant) the run is
REFUSED with exit 3 and nothing is trained. `--force --force-reason "..."`
overrides it; the reason is written to OUT/gate_override.json and into every
checkpoint and train_log.json.

Ablations: --no-depth (depth input zeroed in the graph), --no-look-offsets
(only records with lookOffsetIdx == 0), --weight-scale KEY=FACTOR (repeatable,
KEY in ct|ci|cn|co; rescales the stored counters' weights before labelling the
costs).

Determinism: seeded torch/numpy, torch.use_deterministic_algorithms(True), one
thread, seeded Generator shuffles, CPU. The state_dict SHA-256 is logged.

Exit codes: 0 ok, 2 usage / dataset error, 3 refused by Gate 1.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
for p in (str(HERE), str(HERE.parents[1])):
    if p not in sys.path:
        sys.path.insert(0, p)

from nosp_gradient_schema import (  # noqa: E402
    WORKLOADS,
    GradientDataset,
    GradientFormatError,
    read_gradient_records,
)
from nosp_train.model4_structure_selector import (  # noqa: E402
    SPLITS,
    VARIANTS,
    Gate1Refused,
    Model4,
    camera_pose_features,
    check_gate1,
    expected_cost_loss,
    make_split,
    normalized_costs,
    state_hash,
)

CHECKPOINT_NAME = "model4.pt"
LOG_NAME = "train_log.json"
OVERRIDE_NAME = "gate_override.json"
SUMMARY_NAME = "summary.json"
WEIGHT_KEYS = ("ct", "ci", "cn", "co")


def parse_weight_scales(items: Sequence[str]) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for item in items:
        key, _, val = item.partition("=")
        if key not in WEIGHT_KEYS or not val:
            raise ValueError(f"--weight-scale expects KEY=FACTOR with KEY in {WEIGHT_KEYS}, got {item!r}")
        out[key] = float(val)
    return out


def prepare(ds: GradientDataset, workload: str, scales: Dict[str, float],
            no_look_offsets: bool) -> Dict[str, Any]:
    """Tensors for one (workload, ablation) configuration."""
    keep = np.ones(ds.pose_count, bool)
    if no_look_offsets:
        keep &= ds.poses["lookOffsetIdx"] == 0
    weights = {k: ds.weights[k] * scales.get(k, 1.0) for k in WEIGHT_KEYS}
    valid = ds.valid_slot_mask()
    costs = ds.costs(workload, weights)[keep]
    poses = ds.poses[keep]
    return {
        "pose": camera_pose_features(poses["pos"], poses["target"]),
        "depth": poses["depthLevel"].astype(np.float32).reshape(-1, 1),
        "regret": normalized_costs(costs, valid),
        "costs": costs,
        "valid": valid,
        "pos": poses["pos"], "target": poses["target"],
        "depth_level": poses["depthLevel"], "distance": poses["distance"],
        "pos_scale": float(np.abs(poses["pos"]).max(initial=1.0)),
    }


def realized_metrics(logits: torch.Tensor, costs: np.ndarray, global_best: int,
                     valid: np.ndarray) -> Dict[str, float]:
    """Realized cost of the argmax slot vs the oracle and the single global-best slot.

    Uncounted slots (``valid`` False) cost +inf, so neither the oracle nor the pick
    can land on a structure that was never measured.
    """
    pick = logits.argmax(dim=-1).numpy()
    c = np.where(valid, costs, np.inf)
    realized = np.take_along_axis(c, pick[..., None], axis=-1).sum()
    oracle = c.min(axis=-1).sum()
    glob = c[..., global_best].sum()
    pct = lambda a, b: float(100.0 * (1.0 - a / b)) if b > 0 else 0.0  # noqa: E731
    return {
        "realized_gain_vs_global_best_pct": pct(realized, glob),
        "oracle_gain_vs_global_best_pct": pct(oracle, glob),
        "regret_vs_oracle_pct": float(100.0 * (realized / oracle - 1.0)) if oracle > 0 else 0.0,
    }


def train_one(data: Dict[str, Any], split: str, seed: int, *, cells: int, slots: int, levels: int,
              epochs: int = 200, lr: float = 3e-3, batch: int = 256, hidden: int = 64,
              depth: int = 2, use_depth: bool = True) -> Dict[str, Any]:
    """Train one (split, seed). Returns the model, the log and the metrics."""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(1)

    val = make_split(split, data["pos"], data["target"], data["depth_level"], data["distance"])
    tr = ~val
    if not tr.any() or not val.any():
        raise ValueError(f"split {split} leaves an empty train or validation set")
    model = Model4(cells, slots, levels, data["pos_scale"], data["valid"], hidden=hidden,
                   depth=depth, use_depth=use_depth)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    pose = torch.from_numpy(data["pose"])
    dep = torch.from_numpy(data["depth"])
    reg = torch.from_numpy(data["regret"])
    mask = torch.from_numpy(data["valid"])
    tr_idx = np.flatnonzero(tr)
    gen = torch.Generator().manual_seed(seed)

    history: List[Dict[str, float]] = []
    for epoch in range(epochs):
        model.train()
        order = tr_idx[torch.randperm(len(tr_idx), generator=gen).numpy()]
        total = 0.0
        for s in range(0, len(order), batch):
            idx = torch.from_numpy(order[s:s + batch])
            opt.zero_grad()
            loss = expected_cost_loss(model(pose[idx], dep[idx]), reg[idx], mask)
            loss.backward()
            opt.step()
            total += float(loss.detach()) * len(idx)
        model.eval()
        with torch.no_grad():
            vi = torch.from_numpy(np.flatnonzero(val))
            vloss = float(expected_cost_loss(model(pose[vi], dep[vi]), reg[vi], mask))
        history.append({"epoch": epoch, "train_loss": total / len(tr_idx), "val_loss": vloss})

    model.eval()
    with torch.no_grad():
        vi = np.flatnonzero(val)
        logits = model(pose[vi], dep[vi])
    totals = data["costs"][tr][..., data["valid"]].sum(axis=(0, 1))
    global_best = int(np.flatnonzero(data["valid"])[int(np.argmin(totals))])
    metrics = realized_metrics(logits, data["costs"][vi], global_best, data["valid"])
    metrics["val_expected_cost"] = history[-1]["val_loss"]
    return {"model": model, "history": history, "metrics": metrics, "val_count": int(val.sum()),
            "train_count": int(tr.sum()), "global_best_slot": global_best, "weights_sha256": state_hash(model)}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="train_model4", description=__doc__.split("\n\n")[0])
    ap.add_argument("--dataset", required=True, help="records.bin or the directory holding it")
    ap.add_argument("--gate1-verdict", required=True,
                    help="playground verdict.json (or gate1_rules.json) for the chosen variant")
    ap.add_argument("--variant", required=True, choices=VARIANTS)
    ap.add_argument("--workload", required=True, choices=WORKLOADS)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--splits", nargs="+", default=list(SPLITS), choices=SPLITS)
    ap.add_argument("--epochs", type=int, default=200)
    ap.add_argument("--lr", type=float, default=3e-3)
    ap.add_argument("--batch", type=int, default=256)
    ap.add_argument("--hidden", type=int, default=64)
    ap.add_argument("--no-depth", action="store_true", help="ablation: depth input zeroed")
    ap.add_argument("--no-look-offsets", action="store_true", help="ablation: lookOffsetIdx == 0 only")
    ap.add_argument("--weight-scale", action="append", default=[], metavar="KEY=FACTOR")
    ap.add_argument("--force", action="store_true", help="train despite a NOTHING TO LEARN verdict")
    ap.add_argument("--force-reason", default="", help="required with --force; recorded")
    args = ap.parse_args(argv)

    out = Path(args.out)
    decision = check_gate1(Path(args.gate1_verdict), args.variant, args.workload)
    override: Optional[Dict[str, Any]] = None
    if not decision.ok:
        if not args.force:
            print(f"[model4-train] REFUSED by Gate 1: {decision.reason} ({decision.source}); "
                  f"nothing trained. Use --force --force-reason to override.", file=sys.stderr)
            return 3
        if not args.force_reason.strip():
            print("[model4-train] --force requires a non-empty --force-reason", file=sys.stderr)
            return 2
        override = {"forced": True, "reason": args.force_reason.strip(),
                    "gate1_reason": decision.reason, "gate1_source": decision.source}
        out.mkdir(parents=True, exist_ok=True)
        (out / OVERRIDE_NAME).write_text(json.dumps(override, indent=2), encoding="utf-8")
        print(f"[model4-train] WARNING Gate 1 overridden: {args.force_reason.strip()}", file=sys.stderr)

    try:
        scales = parse_weight_scales(args.weight_scale)
        ds = read_gradient_records(args.dataset)
    except (ValueError, GradientFormatError) as exc:
        print(f"[model4-train] {exc}", file=sys.stderr)
        return 2
    if ds.variant_name != args.variant:
        print(f"[model4-train] dataset variant {ds.variant_name} != --variant {args.variant}", file=sys.stderr)
        return 2

    data = prepare(ds, args.workload, scales, args.no_look_offsets)
    summary: List[Dict[str, Any]] = []
    for split in args.splits:
        for seed in args.seeds:
            try:
                res = train_one(data, split, seed, cells=ds.cell_count, slots=ds.slot_count,
                                levels=ds.level_count, epochs=args.epochs, lr=args.lr, batch=args.batch,
                                hidden=args.hidden, use_depth=not args.no_depth)
            except ValueError as exc:
                print(f"[model4-train] {exc}", file=sys.stderr)
                return 2
            run_dir = out / split / f"seed{seed}"
            run_dir.mkdir(parents=True, exist_ok=True)
            cfg = {"variant": args.variant, "workload": args.workload, "split": split, "seed": seed,
                   "no_depth": args.no_depth, "no_look_offsets": args.no_look_offsets,
                   "weight_scale": scales, "hidden": args.hidden, "epochs": args.epochs}
            torch.save({
                "state_dict": res["model"].state_dict(),
                "cells": ds.cell_count, "slots": ds.slot_count, "levels": ds.level_count,
                "hidden": args.hidden, "depth": 2, "use_depth": not args.no_depth,
                "pos_scale": data["pos_scale"], "slot_mask": [bool(v) for v in data["valid"]],
                "slot_labels": list(ds.slot_labels),
                "dataset_sha256": ds.sha256, "mesh_hash": int(ds.mesh_hash),
                "variant": args.variant, "workload": args.workload, "split": split, "seed": seed,
                "weights_sha256": res["weights_sha256"], "config": json.dumps(cfg),
                "gate_override": json.dumps(override) if override else "",
            }, run_dir / CHECKPOINT_NAME)
            row = {**cfg, "weights_sha256": res["weights_sha256"], "train_count": res["train_count"],
                   "val_count": res["val_count"], "global_best_slot": res["global_best_slot"],
                   **res["metrics"]}
            (run_dir / LOG_NAME).write_text(json.dumps(
                {**row, "gate_override": override, "history": res["history"]}, indent=2), encoding="utf-8")
            summary.append(row)
            print(f"[model4-train] {split} seed{seed}: val E[cost]={row['val_expected_cost']:.4f} "
                  f"realized gain vs global best {row['realized_gain_vs_global_best_pct']:.3f} % "
                  f"(oracle {row['oracle_gain_vs_global_best_pct']:.3f} %) hash {row['weights_sha256'][:12]}")
    out.mkdir(parents=True, exist_ok=True)
    (out / SUMMARY_NAME).write_text(json.dumps({"dataset_sha256": ds.sha256, "gate_override": override,
                                                "runs": summary}, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
