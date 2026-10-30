"""Train Model D (3 seeds) on a training .nospdsb and write decoded predictions for EVERY row.

    python train_dsb.py --train train.nospdsb [--heldout heldout.nospdsb] --out-dir DIR [--seeds 0 1 2]

Split is by scene file: --train holds the variants, --heldout (optional) a separate file that is never
trained on, only predicted. Outputs per seed S in DIR: model_seed{S}.pt, predictions_seed{S}.csv
(one line per row of train then heldout, in file order), plus metrics.json and train.log.
Deterministic: seeded init/shuffle, CPU, deterministic algorithms.
Exit codes: 0 ok, 2 usage / bad dataset.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import List, Optional

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from dsb_dataset import (DsbDataset, DsbFormatError, compose, decompose, drop_eval_rows, read_dsb,  # noqa: E402
                         snap_t_step, t_value)
from dsb_model import (DEPTH, HIDDEN, DsbModel, build_targets, dsb_loss, fit_standardizer,  # noqa: E402
                       weights_sha256)

CKPT_VERSION = 1


def train_one(ds: DsbDataset, seed: int, epochs: int, batch: int, lr: float, hidden: int = HIDDEN,
              log=print) -> DsbModel:
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    mean, std = fit_standardizer(ds.descriptors())
    model = DsbModel(mean, std, hidden=hidden)
    x = torch.as_tensor(ds.descriptors())
    tg = build_targets(ds)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    gen = torch.Generator().manual_seed(seed)
    n = x.shape[0]
    for ep in range(epochs):
        model.train()
        perm = torch.randperm(n, generator=gen)
        tot = 0.0
        for s in range(0, n, batch):
            idx = perm[s:s + batch]
            loss, _ = dsb_loss(model(x[idx]), tg, idx)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            tot += float(loss.detach()) * len(idx)
        if ep == 0 or (ep + 1) % max(1, epochs // 5) == 0 or ep == epochs - 1:
            log(f"seed {seed} epoch {ep + 1}/{epochs} loss {tot / n:.5f}")
    model.eval()
    return model


@torch.no_grad()
def decode(model: DsbModel, ds: DsbDataset):
    """argmax heads, root_t snapped to the 19 steps (same decode as DsbSceneStart). Returns list of dicts."""
    mode, t, alpha, leaf = model(torch.as_tensor(ds.descriptors()))
    out = []
    for i, r in enumerate(ds.rows):
        m, a, l = int(mode[i].argmax()), int(alpha[i].argmax()), int(leaf[i].argmax())
        step = snap_t_step(float(t[i, 0])) if m != 0 else 0
        cid = compose(m, step, a, l)
        out.append(dict(mode=m, root_t=float(t[i, 0]), t_step=step, alpha=a, leaf=l, candidate=cid,
                        in_tie_set=int(cid in set(r.tie_ids) | {r.winner}), is_winner=int(cid == r.winner)))
    return out


def tie_accuracy(preds, ds: DsbDataset) -> float:
    return float(np.mean([p["in_tie_set"] for p in preds])) if preds else float("nan")


def save_checkpoint(path: Path, model: DsbModel, ds: DsbDataset, seed: int, epochs: int, lr: float) -> None:
    torch.save({
        "version": CKPT_VERSION, "state_dict": model.state_dict(), "seed": seed, "epochs": epochs, "lr": lr,
        "hidden": HIDDEN, "depth": DEPTH,
        "mean": model.mean.numpy().reshape(-1).tolist(), "std": model.std.numpy().reshape(-1).tolist(),
        "descriptor_dims": ds.descriptor_dims, "candidate_space": ds.candidate_space,
        "config_hash": ds.config_hash.hex(), "dataset_sha256": ds.file_sha256,
        "weights_sha256": weights_sha256(model),
    }, path)


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="train_dsb", description=__doc__.split("\n\n")[0])
    p.add_argument("--train", required=True)
    p.add_argument("--heldout", default=None)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    p.add_argument("--epochs", type=int, default=200)
    p.add_argument("--batch", type=int, default=64)
    p.add_argument("--lr", type=float, default=2e-3)
    args = p.parse_args(argv)
    try:
        train = drop_eval_rows(read_dsb(args.train))      # "<id>@E" rows are evaluation rows, never labels
        held = drop_eval_rows(read_dsb(args.heldout)) if args.heldout else None
    except (DsbFormatError, OSError) as exc:
        print(f"[train_dsb] {exc}", file=sys.stderr)
        return 2
    if held is not None and held.config_hash != train.config_hash:
        print("[train_dsb] heldout config hash differs from train", file=sys.stderr)
        return 2
    if held is not None:
        tr_scenes = {r.scene_hash for r in train.rows}
        if any(r.scene_hash in tr_scenes for r in held.rows):
            print("[train_dsb] heldout shares a scene hash with train: refusing", file=sys.stderr)
            return 2
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    logf = (out / "train.log").open("w", encoding="utf-8")

    def log(msg: str) -> None:
        print(msg)
        logf.write(msg + "\n")

    metrics = {"train_rows": len(train.rows), "heldout_rows": len(held.rows) if held else 0,
               "train_sha256": train.file_sha256, "seeds": {}}
    for seed in args.seeds:
        model = train_one(train, seed, args.epochs, args.batch, args.lr, log=log)
        save_checkpoint(out / f"model_seed{seed}.pt", model, train, seed, args.epochs, args.lr)
        entry = {"weights_sha256": weights_sha256(model)}
        with (out / f"predictions_seed{seed}.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["split", "scene_id", "face", "winner", "pred_candidate", "pred_mode", "pred_root_t",
                        "pred_t_step", "pred_alpha", "pred_leaf", "in_tie_set", "is_winner"])
            for split, d in (("train", train), ("heldout", held)):
                if d is None:
                    continue
                preds = decode(model, d)
                entry[f"{split}_tie_acc"] = tie_accuracy(preds, d)
                for r, q in zip(d.rows, preds):
                    w.writerow([split, r.scene_id, r.face, r.winner, q["candidate"], q["mode"],
                                f"{q['root_t']:.9g}", q["t_step"], q["alpha"], q["leaf"], q["in_tie_set"],
                                q["is_winner"]])
        metrics["seeds"][str(seed)] = entry
        log(f"seed {seed}: {entry}")
    metrics["predictions_sha256"] = hashlib.sha256(
        b"".join((out / f"predictions_seed{s}.csv").read_bytes() for s in args.seeds)).hexdigest()
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    logf.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
