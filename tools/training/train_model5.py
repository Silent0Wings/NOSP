#!/usr/bin/env python3
"""
Model 5 (swap-event network) training CLI (tools/training/train_model5.py).

Trains the two-head MLP of nosp_train/model5_swap_scheduler.py on a `.nospsws`
dataset (plan_path_segment_swap_scheduler.md Stage 2 Item 6) with the
expected-regret loss plus ce_weight * cross-entropy on the oracle label.

Splits:
  r1  interleaved_mod5: validation = R1NominalTrain rows whose segment index s
      satisfies s % 5 == 4 (every 5th segment); train = the remaining
      R1NominalTrain rows. The whole nominal path is covered by training (4 of
      every 5 segments) and no segment is in both sets. R1HalfFrameTest is never
      read here. Recorded as "r1_split": "interleaved_mod5" in train_log.json and
      the checkpoint.
  r2  train = R2Train rows; validation = R2Val rows (the 8 validation seeds).
      "r1_split" is null in that case.

Early stopping on validation expected regret (patience epochs). Determinism:
torch.manual_seed, numpy seed, torch.use_deterministic_algorithms(True), one
torch thread, a seeded torch.Generator for the shuffles, CPU only.

Outputs in --out DIR:
  model5.pt       checkpoint: state_dict + the shape, regime, seed, ablation,
                  ce_weight, r1_split and dataset / feature-layout fingerprints
  train_log.json  per-epoch losses (train and validation), the best epoch and
                  the CE weight used

Usage:
    python tools/training/train_model5.py --dataset DIR/schedule.nospsws --regime r1 --seed 0 --epochs 50 --out DIR/r1_s0

Exit codes: 0 ok, 2 usage or dataset error (bad file, empty split).
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import torch

REPO_ROOT = Path(__file__).resolve().parents[2]
TRAINING_DIR = REPO_ROOT / "tools" / "training"
for p in (str(TRAINING_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from nosp_train.model5_swap_scheduler import (  # noqa: E402
    ABLATIONS,
    FEATURE_LAYOUT,
    REGIME_R1_NOMINAL_TRAIN,
    REGIME_R2_TRAIN,
    REGIME_R2_VAL,
    Model5,
    RowTable,
    SwapFormatError,
    SwapScheduleDataset,
    expected_regret_loss,
    expected_regret_terms,
    gather_rows,
    read_nospsws,
)

DEFAULT_CE_WEIGHT = 0.1
R1_VAL_MODULUS = 5
R1_VAL_RESIDUE = 4
R1_SPLIT_NAME = "interleaved_mod5"
CHECKPOINT_NAME = "model5.pt"
LOG_NAME = "train_log.json"


def r1_is_validation(segment: np.ndarray) -> np.ndarray:
    """True for the R1 validation rows: segment index s with s % 5 == 4 (interleaved split)."""
    return np.asarray(segment) % R1_VAL_MODULUS == R1_VAL_RESIDUE


def split_rows(dataset: SwapScheduleDataset, regime: str) -> "tuple[RowTable, RowTable]":
    """Returns (train, validation) row tables for 'r1' or 'r2'."""
    if regime == "r1":
        all_rows = gather_rows(dataset, [REGIME_R1_NOMINAL_TRAIN])
        keep_val = r1_is_validation(all_rows.segment)
        return _subset(all_rows, ~keep_val), _subset(all_rows, keep_val)
    if regime == "r2":
        return gather_rows(dataset, [REGIME_R2_TRAIN]), gather_rows(dataset, [REGIME_R2_VAL])
    raise ValueError(f"unknown regime {regime!r}; expected r1 or r2")


def _subset(t: RowTable, keep: np.ndarray) -> RowTable:
    return RowTable(
        features=t.features[keep],
        label_delta=t.label_delta[keep],
        label_to=t.label_to[keep],
        regret=t.regret[keep],
        segment=t.segment[keep],
    )


def _as_tensors(t: RowTable) -> Dict[str, torch.Tensor]:
    return {
        "features": torch.from_numpy(np.ascontiguousarray(t.features, dtype=np.float32)),
        "label_delta": torch.from_numpy(np.ascontiguousarray(t.label_delta, dtype=np.int64)),
        "label_to": torch.from_numpy(np.ascontiguousarray(t.label_to, dtype=np.int64)),
        "regret": torch.from_numpy(np.ascontiguousarray(t.regret, dtype=np.float32)),
    }


def set_determinism(seed: int) -> None:
    """Seeds every RNG the trainer touches and pins torch to one deterministic thread."""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)


def train_model5(
    train: RowTable,
    val: RowTable,
    *,
    k: int,
    horizon: int,
    seed: int,
    epochs: int,
    ablation: str = "none",
    ce_weight: float = DEFAULT_CE_WEIGHT,
    batch_size: int = 256,
    lr: float = 1e-3,
    patience: int = 10,
    hidden: int = 128,
    depth: int = 2,
) -> Dict[str, Any]:
    """Trains one Model 5 and returns the best-validation state and the epoch log.

    Returns a dict with keys: model (the best Model5, eval mode), history (list of
    per-epoch dicts), best_epoch, best_val_expected_regret, epochs_run.
    """
    if len(train) == 0:
        raise ValueError("training split is empty (no valid rows)")
    if len(val) == 0:
        raise ValueError("validation split is empty (no valid rows)")
    if epochs < 1:
        raise ValueError("epochs must be >= 1")
    set_determinism(seed)
    f_in = int(train.features.shape[1])
    model = Model5(f_in, k, horizon, hidden=hidden, depth=depth, ablation=ablation)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)
    gen = torch.Generator().manual_seed(seed)

    tr = _as_tensors(train)
    va = _as_tensors(val)
    n_train = len(train)

    best_state = deepcopy(model.state_dict())
    best_val = float("inf")
    best_epoch = -1
    bad_epochs = 0
    history: List[Dict[str, float]] = []
    epochs_run = 0

    for epoch in range(epochs):
        model.train()
        order = torch.randperm(n_train, generator=gen)
        sums = {"loss": 0.0, "expected_regret": 0.0, "ce_delta": 0.0, "ce_target": 0.0}
        for start in range(0, n_train, batch_size):
            idx = order[start:start + batch_size]
            x = tr["features"][idx]
            ld = tr["label_delta"][idx]
            lt = tr["label_to"][idx]
            reg = tr["regret"][idx]
            delta_logits, target_logits = model(x)
            terms = expected_regret_terms(delta_logits, target_logits, reg, ld, lt)
            loss = expected_regret_loss(delta_logits, target_logits, reg, ld, lt, ce_weight=ce_weight)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            w = float(idx.shape[0]) / float(n_train)
            sums["loss"] += float(loss.detach()) * w
            sums["expected_regret"] += float(terms["expected_regret"].detach()) * w
            sums["ce_delta"] += float(terms["ce_delta"].detach()) * w
            sums["ce_target"] += float(terms["ce_target"].detach()) * w

        model.eval()
        with torch.no_grad():
            d_logits, t_logits = model(va["features"])
            vterms = expected_regret_terms(d_logits, t_logits, va["regret"], va["label_delta"], va["label_to"])
            val_er = float(vterms["expected_regret"])
            val_ce_d = float(vterms["ce_delta"])
            val_ce_t = float(vterms["ce_target"])
        epochs_run = epoch + 1
        history.append({
            "epoch": epoch,
            "train_loss": sums["loss"],
            "train_expected_regret": sums["expected_regret"],
            "train_ce_delta": sums["ce_delta"],
            "train_ce_target": sums["ce_target"],
            "val_expected_regret": val_er,
            "val_ce_delta": val_ce_d,
            "val_ce_target": val_ce_t,
        })
        if val_er < best_val:
            best_val = val_er
            best_epoch = epoch
            best_state = deepcopy(model.state_dict())
            bad_epochs = 0
        else:
            bad_epochs += 1
            if bad_epochs >= patience:
                break

    model.load_state_dict(best_state)
    model.eval()
    return {
        "model": model,
        "history": history,
        "best_epoch": best_epoch,
        "best_val_expected_regret": best_val,
        "epochs_run": epochs_run,
    }


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="train_model5", description=__doc__.split("\n\n")[0])
    p.add_argument("--dataset", required=True, help="a .nospsws file")
    p.add_argument("--regime", required=True, choices=("r1", "r2"))
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--epochs", type=int, default=50)
    p.add_argument("--out", required=True, help="output directory (created)")
    p.add_argument("--ablation", default="none", choices=ABLATIONS)
    p.add_argument("--ce-weight", type=float, default=DEFAULT_CE_WEIGHT)
    p.add_argument("--batch-size", type=int, default=256)
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--patience", type=int, default=10)
    p.add_argument("--hidden", type=int, default=128)
    p.add_argument("--depth", type=int, default=2)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_arg_parser().parse_args(argv)
    try:
        dataset = read_nospsws(args.dataset)
    except (OSError, SwapFormatError) as exc:
        print(f"[model5-train] {exc}", file=sys.stderr)
        return 2
    try:
        train, val = split_rows(dataset, args.regime)
        result = train_model5(
            train, val,
            k=dataset.k,
            horizon=dataset.horizon,
            seed=args.seed,
            epochs=args.epochs,
            ablation=args.ablation,
            ce_weight=args.ce_weight,
            batch_size=args.batch_size,
            lr=args.lr,
            patience=args.patience,
            hidden=args.hidden,
            depth=args.depth,
        )
    except ValueError as exc:
        print(f"[model5-train] {exc}", file=sys.stderr)
        return 2

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    model: Model5 = result["model"]
    prov = dataset.provenance
    checkpoint = {
        "state_dict": model.state_dict(),
        "k": dataset.k,
        "horizon": dataset.horizon,
        "f_in": dataset.feature_count,
        "hidden": args.hidden,
        "depth": args.depth,
        "ablation": args.ablation,
        "regime": args.regime,
        "seed": args.seed,
        "ce_weight": float(args.ce_weight),
        "r1_split": R1_SPLIT_NAME if args.regime == "r1" else None,
        "feature_layout": FEATURE_LAYOUT,
        "dataset_sha256": dataset.sha256,
        "mesh_sha256": prov.mesh_sha256,
        "pose_sha256": prov.pose_sha256,
    }
    torch.save(checkpoint, out / CHECKPOINT_NAME)
    log = {
        "dataset": str(dataset.path),
        "dataset_sha256": dataset.sha256,
        "regime": args.regime,
        "r1_split": R1_SPLIT_NAME if args.regime == "r1" else None,
        "seed": args.seed,
        "ablation": args.ablation,
        "ce_weight": float(args.ce_weight),
        "epochs_requested": args.epochs,
        "epochs_run": result["epochs_run"],
        "best_epoch": result["best_epoch"],
        "best_val_expected_regret": result["best_val_expected_regret"],
        "n_train_rows": len(train),
        "n_val_rows": len(val),
        "k": dataset.k,
        "horizon": dataset.horizon,
        "f_in": dataset.feature_count,
        "hidden": args.hidden,
        "depth": args.depth,
        "batch_size": args.batch_size,
        "lr": args.lr,
        "patience": args.patience,
        "history": result["history"],
    }
    (out / LOG_NAME).write_text(json.dumps(log, indent=2) + "\n", encoding="utf-8")
    print(f"[model5-train] wrote {out / CHECKPOINT_NAME} (best epoch {result['best_epoch']}, "
          f"val expected regret {result['best_val_expected_regret']:.6g}, ce_weight {args.ce_weight})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
