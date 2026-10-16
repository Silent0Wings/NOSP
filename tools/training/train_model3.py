"""
Train Model 3 (depth-and-plane predictor) on a `.nospdp` dataset.

    python tools/training/train_model3.py --dataset D.nospdp --strategy interleaved
        --seeds 1337,2024,7 --out-dir RUNS [--config C.yaml] [--epochs E]

One run directory per seed, each printed as `[model3] run dir: <path>` (the
idea-08 flow reads those lines). A run directory holds:
  checkpoint.pt   state_dict + architecture
  manifest.json   {"dataset": {"exists", "path", "sha256"}, "mesh_sha256", "seed",
                   "strategy", "epochs", "config", "split_sizes", ...}
                  -> the dataset binding export_predictions-style tools check
  norm_stats.json the 7-D pose normalization (Model 1's convention)
  metrics.json    per-epoch train / val loss and the final split losses

Config (YAML, all optional): hidden, depth, lr, batch_size, epochs, lambda,
offset_weight, node_cost_weight. Exit codes: 0 ok, 2 usage / input error, 3 missing dependency.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import model3_depth_plane as m3  # noqa: E402
from nosp_depthplane_schema import read_dataset  # noqa: E402

DEFAULTS = {"hidden": 128, "depth": 3, "lr": 1e-3, "batch_size": 256, "epochs": 200, "lambda": 0.0,
            "offset_weight": 10.0, "node_cost_weight": 1.0}


def load_config(path: Optional[str]) -> Dict:
    cfg = dict(DEFAULTS)
    if path:
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(f"--config not found: {p}")
        import yaml
        loaded = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        unknown = set(loaded) - set(DEFAULTS)
        if unknown:
            raise ValueError(f"unknown config keys {sorted(unknown)}; known: {sorted(DEFAULTS)}")
        cfg.update(loaded)
    return cfg


def _tensors(records: np.ndarray, idx: np.ndarray, stats):
    torch = m3._torch()
    sub = records[idx]
    t = m3.label_targets(sub)
    return (torch.from_numpy(m3.pose_features(sub, stats)),
            {"present": torch.from_numpy(t["present"]), "axis": torch.from_numpy(t["axis"]),
             "t": torch.from_numpy(t["t"]), "rel_cost": torch.from_numpy(t["rel_cost"]),
             "node_costs": torch.from_numpy(t["node_costs"]), "sah": torch.from_numpy(t["sah"])})


def train_seed(ds, dataset_path: Path, strategy: str, seed: int, cfg: Dict, out_dir: Path) -> Path:
    torch = m3._torch()
    records = ds.records
    splits = m3.splits_for(records, strategy)
    stats = m3.norm_stats(records[splits.train])
    torch.manual_seed(seed)
    np.random.seed(seed)
    model = m3.build_model(int(cfg["hidden"]), int(cfg["depth"]))
    opt = torch.optim.Adam(model.parameters(), lr=float(cfg["lr"]))
    xtr, ytr = _tensors(records, splits.train, stats)
    xva, yva = _tensors(records, splits.val, stats)
    gen = torch.Generator().manual_seed(seed)
    bs = int(cfg["batch_size"])
    history: List[Dict] = []
    for epoch in range(int(cfg["epochs"])):
        model.train()
        order = torch.randperm(len(xtr), generator=gen)
        total = 0.0
        for start in range(0, len(order), bs):
            b = order[start:start + bs]
            loss, _ = m3.model3_loss(model(xtr[b]), {k: v[b] for k, v in ytr.items()},
                                     lam=float(cfg["lambda"]), offset_weight=float(cfg["offset_weight"]),
                                     node_cost_weight=float(cfg["node_cost_weight"]))
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += float(loss) * len(b)
        model.eval()
        with torch.no_grad():
            vloss, vparts = m3.model3_loss(model(xva), yva, lam=float(cfg["lambda"]),
                                           offset_weight=float(cfg["offset_weight"]),
                                           node_cost_weight=float(cfg["node_cost_weight"])) if len(xva) else (
                torch.tensor(float("nan")), {})
        history.append({"epoch": epoch, "train_loss": total / max(1, len(xtr)), "val_loss": float(vloss),
                        **{f"val_{k}": v for k, v in vparts.items()}})

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    run = out_dir / f"model3_{strategy}_seed{seed}_{stamp}"
    run.mkdir(parents=True, exist_ok=False)
    torch.save({"state_dict": model.state_dict(), "hidden": int(cfg["hidden"]), "depth": int(cfg["depth"])},
               run / "checkpoint.pt")
    m3.save_stats(stats, run / "norm_stats.json")
    prov = ds.provenance or {}
    m3.write_json(run / "manifest.json", {
        "model": "model3_depth_plane",
        "dataset": {"exists": True, "path": str(dataset_path), "sha256": m3.sha256_file(dataset_path)},
        "mesh_sha256": prov.get("mesh_sha256", ""),
        "seed": seed, "strategy": strategy, "epochs": int(cfg["epochs"]), "config": cfg,
        "split_sizes": {"train": int(len(splits.train)), "val": int(len(splits.val)), "test": int(len(splits.test))},
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })
    m3.write_json(run / "metrics.json", {"history": history})
    return run


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="train_model3", description=__doc__.split("\n\n")[0])
    p.add_argument("--dataset", required=True, help=".nospdp labels (nosp_depthplane_datagen)")
    p.add_argument("--strategy", default="interleaved", choices=["interleaved", "cap_holdout", "distance_holdout"])
    p.add_argument("--seeds", default="1337")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--config", default=None)
    p.add_argument("--epochs", type=int, default=None, help="overrides the config's epochs")
    args = p.parse_args(argv)
    try:
        import torch  # noqa: F401
    except ImportError as exc:
        print(f"[model3] torch is required: {exc}", file=sys.stderr)
        return 3
    try:
        cfg = load_config(args.config)
        if args.epochs is not None:
            cfg["epochs"] = args.epochs
        seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
        ds = read_dataset(args.dataset)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"[model3] {exc}", file=sys.stderr)
        return 2
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for seed in seeds:
        try:
            run = train_seed(ds, Path(args.dataset), args.strategy, seed, cfg, out_dir)
        except ValueError as exc:  # e.g. distance_holdout on a single-shell dataset
            print(f"[model3] {args.strategy} seed {seed}: {exc}", file=sys.stderr)
            return 2
        print(f"[model3] run dir: {run}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
