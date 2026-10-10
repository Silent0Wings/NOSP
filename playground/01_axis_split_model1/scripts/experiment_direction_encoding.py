"""
Diagnostic experiment (plan `model1-multidistance-accuracy-collapse`, stage
`direction-log-distance-encoding`): train Model1ResMLP with the alternative
10D `[dir, log_dist, rot6d]` input (dataset_preprocessor.
encode_pose_direction_logdist_rot6d) instead of the 7D `[p_hat, quat]` input,
on the SAME dataset/seeds/architecture/loss as the `hard_ce` baseline already
measured (0.8173 +- 0.0052 axis accuracy on bunny_dataset_5000.nospds), to
isolate the effect of the input encoding alone.

Not wired into model1_generalizer.py / the YAML config system: this is a
standalone diagnostic script, not a frozen CLI surface. If this encoding
wins, wiring it into the real training stack is separate follow-up work.

Usage:
    python experiment_direction_encoding.py --dataset <path> --seeds 1337,2024,7
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

TRAINING = Path(__file__).resolve().parents[3] / "tools" / "training"
if str(TRAINING) not in sys.path:
    sys.path.insert(0, str(TRAINING))

import dataset_preprocessor as dp
from nosp_train.model1_architecture import Model1ResMLP

HIDDEN_WIDTH = 128
DEPTH = 4
FOURIER_BANDS = 6  # unchanged from model1_generalizer.yaml, to isolate the encoding variable alone
LR = 1e-3
WEIGHT_DECAY = 1e-4
EPOCHS = 100
PATIENCE = 20
BATCH_SIZE = 64


def train_batches(n: int, batch_size: int, generator: torch.Generator):
    """Training minibatch shuffle (rule 9 exempts train*/split* functions)."""
    order = torch.randperm(n, generator=generator).numpy()
    for start in range(0, n, batch_size):
        yield order[start:start + batch_size]


def train_one(records, stats, splits, seed: int) -> dict:
    torch.manual_seed(seed)
    np.random.seed(seed)

    feats = dp.encode_pose_direction_logdist_rot6d(records, stats)  # (N, 10)
    axis = np.asarray(records["bestAxis"], dtype=np.int64)
    offset = np.asarray(records["bestT"], dtype=np.float32)

    train_idx, val_idx, test_idx = splits.train, splits.val, splits.test
    X_train = torch.from_numpy(feats[train_idx])
    y_axis_train = torch.from_numpy(axis[train_idx])
    y_off_train = torch.from_numpy(offset[train_idx])
    X_val = torch.from_numpy(feats[val_idx])
    y_axis_val = torch.from_numpy(axis[val_idx])
    y_off_val = torch.from_numpy(offset[val_idx])
    X_test = torch.from_numpy(feats[test_idx])
    y_axis_test = torch.from_numpy(axis[test_idx])
    y_off_test = torch.from_numpy(offset[test_idx])

    model = Model1ResMLP(input_dim=dp.DIRECTION_ROT6D_DIM, hidden_width=HIDDEN_WIDTH,
                         depth=DEPTH, fourier_bands=FOURIER_BANDS)
    opt = torch.optim.Adam(model.parameters(), lr=LR, weight_decay=WEIGHT_DECAY)
    gen = torch.Generator().manual_seed(seed)

    best_val_loss = float("inf")
    best_state = None
    best_epoch = -1
    epochs_without_improvement = 0
    n_train = len(train_idx)
    oracle_best_test_acc = -1.0
    oracle_best_epoch = -1
    train_acc_trace = []

    for epoch in range(1, EPOCHS + 1):
        model.train()
        for batch_idx in train_batches(n_train, BATCH_SIZE, gen):
            xb = X_train[batch_idx]
            axis_logits, pred_offset, _depth, _mode = model(xb)
            loss = (F.cross_entropy(axis_logits, y_axis_train[batch_idx]) +
                   F.smooth_l1_loss(pred_offset.reshape(-1), y_off_train[batch_idx]))
            opt.zero_grad()
            loss.backward()
            opt.step()

        model.eval()
        with torch.no_grad():
            axis_logits, pred_offset, _depth, _mode = model(X_val)
            val_loss = float(F.cross_entropy(axis_logits, y_axis_val) +
                             F.smooth_l1_loss(pred_offset.reshape(-1), y_off_val))
            tr_logits, _tr_off, _d, _m = model(X_train)
            train_acc = float((tr_logits.argmax(dim=1) == y_axis_train).float().mean())
            train_acc_trace.append(train_acc)
            # Oracle trace: the best TEST accuracy any epoch reached, regardless
            # of what any early-stopping policy could have known to pick.
            test_logits, _test_off, _d2, _m2 = model(X_test)
            epoch_test_acc = float((test_logits.argmax(dim=1) == y_axis_test).float().mean())
            if epoch_test_acc > oracle_best_test_acc:
                oracle_best_test_acc = epoch_test_acc
                oracle_best_epoch = epoch

        if val_loss < best_val_loss - 1e-6:
            best_val_loss = val_loss
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
            best_epoch = epoch
            epochs_without_improvement = 0
        else:
            epochs_without_improvement += 1
            if epochs_without_improvement >= PATIENCE:
                break

    model.load_state_dict(best_state)
    model.eval()
    with torch.no_grad():
        axis_logits, pred_offset, _depth, _mode = model(X_test)
        test_acc = float((axis_logits.argmax(dim=1) == y_axis_test).float().mean())
        test_mae = float(F.l1_loss(pred_offset.reshape(-1), y_off_test))

    return {"seed": seed, "epochs_run": epoch, "best_epoch": best_epoch,
           "best_val_loss": best_val_loss, "axis_accuracy": test_acc, "offset_mae": test_mae,
           "final_train_acc": train_acc_trace[-1] if train_acc_trace else float("nan"),
           "oracle_best_test_acc": oracle_best_test_acc, "oracle_best_epoch": oracle_best_epoch}


def main() -> int:
    global PATIENCE, EPOCHS
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", required=True)
    p.add_argument("--seeds", default="1337,2024,7")
    p.add_argument("--strategy", default="interleaved", choices=("interleaved", "cap_holdout"))
    p.add_argument("--patience", type=int, default=PATIENCE)
    p.add_argument("--epochs", type=int, default=EPOCHS)
    args = p.parse_args()
    PATIENCE = args.patience
    EPOCHS = args.epochs

    header, records = dp.read_dataset(args.dataset)
    stats = dp.compute_norm_stats(records)
    splits = dp.make_splits(records, strategy=args.strategy, stats=stats)
    print(f"dataset={args.dataset} records={len(records)} strategy={args.strategy} "
         f"train/val/test={len(splits.train)}/{len(splits.val)}/{len(splits.test)}")
    print(f"encoding=direction+log_dist+rot6d (dim={dp.DIRECTION_ROT6D_DIM}) "
         f"fourier_bands={FOURIER_BANDS} hidden_width={HIDDEN_WIDTH} depth={DEPTH}")

    seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
    rows = []
    for seed in seeds:
        row = train_one(records, stats, splits, seed)
        print(f"seed={seed} epochs={row['epochs_run']} best_epoch={row['best_epoch']} "
             f"best_val_loss={row['best_val_loss']:.4f} "
             f"axis_accuracy={row['axis_accuracy']:.4f} offset_mae={row['offset_mae']:.4f} "
             f"final_train_acc={row['final_train_acc']:.4f} "
             f"oracle_best_test_acc={row['oracle_best_test_acc']:.4f}@epoch{row['oracle_best_epoch']}")
        rows.append(row)

    accs = np.array([r["axis_accuracy"] for r in rows])
    maes = np.array([r["offset_mae"] for r in rows])
    print(f"\nSUMMARY (direction+log_dist+rot6d encoding, {args.strategy}, hard CE + SmoothL1):")
    print(f"  axis accuracy  {accs.mean():.4f} +- {accs.std():.4f} "
         f"(min {accs.min():.4f}, max {accs.max():.4f})")
    print(f"  offset MAE     {maes.mean():.4f} +- {maes.std():.4f} "
         f"(min {maes.min():.4f}, max {maes.max():.4f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
