#!/usr/bin/env python3
"""
Algorithm + split-depth model training CLI (tools/training/train_algo_depth.py).

This is the plan's "Model 5" of partitioner-gradient-algorithm-depth. It is NOT
the idea-26 swap scheduler (train_model5.py / export_model5_onnx.py /
nosp_train/model5_swap_scheduler.py), which is untouched.

Trains nosp_train/model_algo_depth.ModelAlgoDepth on a records v2 `records.bin`
(`nosp_partitioner_gradient --pairs`, read by nosp_gradient_schema) with the joint
expected-cost loss (+ optional algorithm / per-entrant-rung cross-entropy
auxiliaries), over seeds x splits.

    python tools/training/train_algo_depth.py --dataset DIR(or records.bin) \
        --gate-d-verdict AUDIT_DIR_or_depth_audit_W_ray.json \
        --variant whole-view --workload W_ray --out OUT

Gate D refusal: the JSON written by `nosp_partitioner_gradient --depth-audit`
(depth_audit_<workload>.json, or the directory holding it) is read first. When it
says depth is NOT worth learning ("fixed rungs suffice"), is invalid, is for
another workload, or is missing, the run is REFUSED with exit 3 and nothing is
trained. `--force --force-reason "..."` overrides it; the reason is written to
OUT/gate_override.json and into every checkpoint and train_log.json.

Ablations: --no-depth (distance-level input zeroed in the graph), --no-aux (no
cross-entropy auxiliaries), --no-look-offsets, --weight-scale KEY=FACTOR.

Determinism: seeded torch/numpy, torch.use_deterministic_algorithms(True), one
thread, seeded Generator shuffles, CPU. The state_dict SHA-256 is logged.

Exit codes: 0 ok, 2 usage / dataset error (v1 file included), 3 refused by Gate D.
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
from nosp_train.model_algo_depth import (  # noqa: E402
    SPLITS,
    VARIANTS,
    ModelAlgoDepth,
    algo_labels,
    auxiliary_loss,
    build_layout,
    camera_pose_features,
    check_gate_d,
    joint_expected_cost_loss,
    make_split,
    pair_regret,
    state_hash,
)

CHECKPOINT_NAME = "algo_depth.pt"
LOG_NAME = "train_log.json"
OVERRIDE_NAME = "gate_override.json"
SUMMARY_NAME = "summary.json"
WEIGHT_KEYS = ("ct", "ci", "cn", "co")
DEFAULT_SEEDS = (1337, 2024, 7)  # plan Stage 2 Item 5
DEFAULT_AUX_WEIGHT = 0.1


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
    """Tensors for one (workload, ablation) configuration. Needs a v2 (pair slots) dataset."""
    if not ds.is_pairs:
        raise ValueError("the algorithm-depth model needs a records v2 file (nosp_partitioner_gradient --pairs); "
                         "this one is version 1")
    keep = np.ones(ds.pose_count, bool)
    if no_look_offsets:
        keep &= ds.poses["lookOffsetIdx"] == 0
    weights = {k: ds.weights[k] * scales.get(k, 1.0) for k in WEIGHT_KEYS}
    valid = ds.valid_slot_mask()
    layout = build_layout(ds.slot_entrant_ids, ds.slot_rungs, ds.entrant_ids, ds.entrant_rung_count, valid)
    costs = ds.costs(workload, weights)[keep]
    poses = ds.poses[keep]
    winners = ds.winners(workload)[keep]
    return {
        "pose": camera_pose_features(poses["pos"], poses["target"]),
        "depth": poses["depthLevel"].astype(np.float32).reshape(-1, 1),
        "regret": pair_regret(costs, layout, valid),
        "costs": costs,
        "valid": valid,
        "layout": layout,
        "algo_target": algo_labels(winners, layout),
        "best_rung": ds.best_rungs(workload)[keep].astype(np.int64),
        "pos": poses["pos"], "target": poses["target"],
        "depth_level": poses["depthLevel"], "distance": poses["distance"],
        "pos_scale": float(np.abs(poses["pos"]).max(initial=1.0)),
    }


def decode_argmax(a: torch.Tensor, r: torch.Tensor, slot_of: np.ndarray) -> np.ndarray:
    """Plain (uncached) pair decode, vectorised: slots [B, C]."""
    v = a.argmax(dim=-1)
    rr = torch.gather(r, 2, v[..., None, None].expand(-1, -1, 1, r.shape[-1])).squeeze(2).argmax(dim=-1)
    return slot_of[v.numpy(), rr.numpy()]


def realized_metrics(a: torch.Tensor, r: torch.Tensor, data: Dict[str, Any], rows: np.ndarray,
                     global_best: int) -> Dict[str, float]:
    """Realized cost of the decoded pair vs the pair oracle and the single global-best pair, plus top-1s."""
    layout = data["layout"]
    valid = data["valid"]
    slots = decode_argmax(a, r, layout.slot_of)
    c = np.where(valid, data["costs"][rows], np.inf)
    realized = np.take_along_axis(c, slots[..., None], axis=-1).sum()
    oracle = c.min(axis=-1).sum()
    glob = c[..., global_best].sum()
    pct = lambda x, y: float(100.0 * (1.0 - x / y)) if y > 0 else 0.0  # noqa: E731
    best_slot = c.argmin(axis=-1)
    true_v = layout.entrant_of_slot[best_slot]
    pred_v = a.argmax(dim=-1).numpy()
    algo_top1 = float((pred_v == true_v).mean())
    br = data["best_rung"][rows]
    true_rung = np.take_along_axis(br, true_v[..., None], axis=-1)[..., 0]
    rung_pick = r.argmax(dim=-1).numpy()  # [B, C, E]
    pred_rung = np.take_along_axis(rung_pick, true_v[..., None], axis=-1)[..., 0]
    return {
        "realized_gain_vs_global_best_pct": pct(realized, glob),
        "oracle_gain_vs_global_best_pct": pct(oracle, glob),
        "regret_vs_oracle_pct": float(100.0 * (realized / oracle - 1.0)) if oracle > 0 else 0.0,
        "algorithm_top1": algo_top1,
        "rung_top1_given_correct_algorithm": float((pred_rung == true_rung).mean()),
    }


def train_one(data: Dict[str, Any], split: str, seed: int, *, cells: int, levels: int,
              epochs: int = 200, lr: float = 3e-3, batch: int = 256, hidden: int = 64,
              depth: int = 2, use_depth: bool = True,
              aux_weight: float = DEFAULT_AUX_WEIGHT) -> Dict[str, Any]:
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
    layout = data["layout"]
    model = ModelAlgoDepth(cells, layout.entrants, layout.rungs, levels, data["pos_scale"], layout.rung_valid,
                           hidden=hidden, depth=depth, use_depth=use_depth)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    pose = torch.from_numpy(data["pose"])
    dep = torch.from_numpy(data["depth"])
    reg = torch.from_numpy(data["regret"])
    tgt = torch.from_numpy(data["algo_target"])
    brung = torch.from_numpy(data["best_rung"])
    mask = model.pair_mask
    tr_idx = np.flatnonzero(tr)
    gen = torch.Generator().manual_seed(seed)

    def loss_fn(idx: torch.Tensor):
        a, r = model(pose[idx], dep[idx])
        loss = joint_expected_cost_loss(a, r, reg[idx], mask)
        joint = float(loss.detach())
        if aux_weight > 0:
            ce_a, ce_r = auxiliary_loss(a, r, tgt[idx], brung[idx], mask)
            loss = loss + aux_weight * (ce_a + ce_r)
        return loss, joint

    history: List[Dict[str, float]] = []
    for epoch in range(epochs):
        model.train()
        order = tr_idx[torch.randperm(len(tr_idx), generator=gen).numpy()]
        total = 0.0
        for s in range(0, len(order), batch):
            idx = torch.from_numpy(order[s:s + batch])
            opt.zero_grad()
            loss, joint = loss_fn(idx)
            loss.backward()
            opt.step()
            total += joint * len(idx)
        model.eval()
        with torch.no_grad():
            vi = torch.from_numpy(np.flatnonzero(val))
            a, r = model(pose[vi], dep[vi])
            vloss = float(joint_expected_cost_loss(a, r, reg[vi], mask))
        history.append({"epoch": epoch, "train_loss": total / len(tr_idx), "val_loss": vloss})

    model.eval()
    with torch.no_grad():
        vi = np.flatnonzero(val)
        a, r = model(pose[vi], dep[vi])
    totals = data["costs"][tr][..., data["valid"]].sum(axis=(0, 1))
    global_best = int(np.flatnonzero(data["valid"])[int(np.argmin(totals))])
    metrics = realized_metrics(a, r, data, vi, global_best)
    metrics["val_expected_cost"] = history[-1]["val_loss"]
    return {"model": model, "history": history, "metrics": metrics, "val_count": int(val.sum()),
            "train_count": int(tr.sum()), "global_best_slot": global_best, "weights_sha256": state_hash(model)}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="train_algo_depth", description=__doc__.split("\n\n")[0])
    ap.add_argument("--dataset", required=True, help="records.bin (v2) or the directory holding it")
    ap.add_argument("--gate-d-verdict", required=True,
                    help="depth_audit_<workload>.json from `nosp_partitioner_gradient --depth-audit`, or its directory")
    ap.add_argument("--variant", required=True, choices=VARIANTS)
    ap.add_argument("--workload", required=True, choices=WORKLOADS)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", type=int, nargs="+", default=list(DEFAULT_SEEDS))
    ap.add_argument("--splits", nargs="+", default=list(SPLITS), choices=SPLITS)
    ap.add_argument("--epochs", type=int, default=200)
    ap.add_argument("--lr", type=float, default=3e-3)
    ap.add_argument("--batch", type=int, default=256)
    ap.add_argument("--hidden", type=int, default=64)
    ap.add_argument("--aux-weight", type=float, default=DEFAULT_AUX_WEIGHT,
                    help="weight of the algorithm + per-entrant rung cross-entropies (0 = off)")
    ap.add_argument("--no-aux", action="store_true", help="ablation: no cross-entropy auxiliaries")
    ap.add_argument("--no-depth", action="store_true", help="ablation: distance-level input zeroed")
    ap.add_argument("--no-look-offsets", action="store_true", help="ablation: lookOffsetIdx == 0 only")
    ap.add_argument("--weight-scale", action="append", default=[], metavar="KEY=FACTOR")
    ap.add_argument("--force", action="store_true", help="train despite a depth-not-worth-learning verdict")
    ap.add_argument("--force-reason", default="", help="required with --force; recorded")
    args = ap.parse_args(argv)
    tag = "[algo-depth-train]"

    out = Path(args.out)
    decision = check_gate_d(Path(args.gate_d_verdict), args.workload)
    override: Optional[Dict[str, Any]] = None
    if not decision.ok:
        if not args.force:
            print(f"{tag} REFUSED by Gate D: {decision.reason} ({decision.source}); "
                  f"nothing trained. Use --force --force-reason to override.", file=sys.stderr)
            return 3
        if not args.force_reason.strip():
            print(f"{tag} --force requires a non-empty --force-reason", file=sys.stderr)
            return 2
        override = {"forced": True, "reason": args.force_reason.strip(),
                    "gate_d_reason": decision.reason, "gate_d_source": decision.source}
        out.mkdir(parents=True, exist_ok=True)
        (out / OVERRIDE_NAME).write_text(json.dumps(override, indent=2), encoding="utf-8")
        print(f"{tag} WARNING Gate D overridden: {args.force_reason.strip()}", file=sys.stderr)

    try:
        scales = parse_weight_scales(args.weight_scale)
        ds = read_gradient_records(args.dataset)
        if ds.variant_name != args.variant:
            raise ValueError(f"dataset variant {ds.variant_name} != --variant {args.variant}")
        data = prepare(ds, args.workload, scales, args.no_look_offsets)
    except (ValueError, GradientFormatError) as exc:
        print(f"{tag} {exc}", file=sys.stderr)
        return 2

    aux = 0.0 if args.no_aux else float(args.aux_weight)
    layout = data["layout"]
    summary: List[Dict[str, Any]] = []
    for split in args.splits:
        for seed in args.seeds:
            try:
                res = train_one(data, split, seed, cells=ds.cell_count, levels=ds.level_count,
                                epochs=args.epochs, lr=args.lr, batch=args.batch, hidden=args.hidden,
                                use_depth=not args.no_depth, aux_weight=aux)
            except ValueError as exc:
                print(f"{tag} {exc}", file=sys.stderr)
                return 2
            run_dir = out / split / f"seed{seed}"
            run_dir.mkdir(parents=True, exist_ok=True)
            cfg = {"variant": args.variant, "workload": args.workload, "split": split, "seed": seed,
                   "no_depth": args.no_depth, "no_look_offsets": args.no_look_offsets, "aux_weight": aux,
                   "weight_scale": scales, "hidden": args.hidden, "epochs": args.epochs}
            torch.save({
                "state_dict": res["model"].state_dict(),
                "cells": ds.cell_count, "slots": ds.slot_count, "levels": ds.level_count,
                "entrants": layout.entrants, "rungs": layout.rungs,
                "hidden": args.hidden, "depth": 2, "use_depth": not args.no_depth,
                "pos_scale": data["pos_scale"], "slot_mask": [bool(v) for v in data["valid"]],
                "slot_labels": list(ds.slot_labels),
                "slot_of": layout.slot_of.reshape(-1).tolist(),
                "rung_valid": layout.rung_valid.reshape(-1).astype(int).tolist(),
                "entrant_ids": list(ds.entrant_ids), "entrant_knobs": list(ds.entrant_knobs),
                "entrant_default_rung": list(ds.entrant_default_rung),
                "entrant_rung_count": list(ds.entrant_rung_count),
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
            print(f"{tag} {split} seed{seed}: val E[cost]={row['val_expected_cost']:.4f} "
                  f"realized gain vs global best {row['realized_gain_vs_global_best_pct']:.3f} % "
                  f"(oracle {row['oracle_gain_vs_global_best_pct']:.3f} %) "
                  f"algo top-1 {row['algorithm_top1']:.3f} hash {row['weights_sha256'][:12]}")
    out.mkdir(parents=True, exist_ok=True)
    (out / SUMMARY_NAME).write_text(json.dumps({"dataset_sha256": ds.sha256, "gate_override": override,
                                                "runs": summary}, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
