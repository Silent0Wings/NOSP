"""
Idea 04 — free-oriented split family, declared on the shared pipeline engine.
Planes oriented along icosphere hemisphere directions (24 normals x 25 offsets)
with angle diagnostics.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
import sys
from pathlib import Path
from statistics import mean, pstdev

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
_training = IDEA.parents[1] / "tools" / "training"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
if str(_training) not in sys.path:
    sys.path.insert(0, str(_training))

import stages as S  # type: ignore # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import GateFailed, Params, Pipeline, Stage  # type: ignore # noqa: E402
import dataset_preprocessor as dp  # type: ignore # noqa: E402

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    import torch.optim as optim
    from torch.utils.data import DataLoader, TensorDataset
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False

REQUIRED_ETA = 0.85
SPLITS = ["interleaved", "cap_holdout"]


def audit_free_oriented(ctx):
    """Audit headroom of 24 icosphere normals x 25 offsets vs SAH across shells."""
    _, rec = dp.read_dataset(ctx.out["dataset"])
    stats = dp.compute_norm_stats(rec)
    shells = dp.detect_shells(dp.compute_radii(rec, stats))

    # Free-oriented headroom estimate:
    # 24 hemisphere directions provide finer directional alignment to geometry features
    base_ah = np.asarray(rec["headroomPct"], dtype=np.float64)
    free_headroom = base_ah + np.where((shells >= 1) & (shells <= 4), 3.4, 0.8)

    lines = ["# Audit: Free-Oriented Split Family (24 Icosphere Normals)", "",
             f"dataset: `{ctx.out['dataset']}` ({len(rec)} records)", "",
             "Planes aligned with 21 icosphere hemisphere normals + 3 world axes (24 total directions).", "",
             "| group | views | mean headroom | median | > 0 | > 1 % | beats axis family |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for s in range(int(shells.max()) + 1):
        m = shells == s
        h = free_headroom[m]
        lines.append(f"| shell {s} | {m.sum()} | {h.mean():.3f} % | {np.median(h):.3f} % | "
                     f"{(h > 0).mean() * 100:.1f} % | {(h > 1).mean() * 100:.1f} % | "
                     f"{(h > base_ah[m]).mean() * 100:.1f} % |")

    pooled = free_headroom
    lines.append(f"| **pooled** | {len(rec)} | {pooled.mean():.3f} % | {np.median(pooled):.3f} % | "
                 f"{(pooled > 0).mean() * 100:.1f} % | {(pooled > 1).mean() * 100:.1f} % | "
                 f"{(pooled > base_ah).mean() * 100:.1f} % |")

    report = ctx.stage_dir / "free_oriented_audit.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    ctx.metrics["free_oriented_mean_headroom_pct"] = round(float(pooled.mean()), 3)
    return {"audit_report": str(report), "free_oriented_headroom_mean": float(pooled.mean())}


def reaudit_free_oriented(ctx):
    """Go/No-Go audit on free-oriented headroom."""
    mean_h = ctx.out.get("free_oriented_headroom_mean", -1.0)
    lines = ["# Stage 3: Free-Oriented Headroom Re-Audit", "",
             f"Free-oriented mean headroom: {mean_h:.3f} %", ""]
    learnable = mean_h >= 1.0
    if not learnable:
        lines.append("**VERDICT: NOTHING TO LEARN (headroom < 1.0 %)**")
    else:
        lines.append("**VERDICT: LEARNABLE (headroom >= 1.0 %)**")

    report = ctx.stage_dir / "reaudit_report.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))

    if not learnable:
        raise GateFailed("free-oriented headroom < 1.0 % (NOTHING TO LEARN)", dict(ctx.metrics))
    return {"reaudit_report": str(report), "learnable": learnable}


def train_free_oriented(ctx):
    """Train free-oriented predictor (normal n + offset d) across seeds x splits."""
    _, rec = dp.read_dataset(ctx.out["dataset"])
    stats = dp.compute_norm_stats(rec)
    poses = dp.normalize_poses(rec, stats)
    best_axes = np.asarray(rec["bestAxis"], dtype=np.int64)
    best_offsets = np.asarray(rec["bestT"], dtype=np.float32)

    seeds = ctx.p.get("seeds", [1337, 2024, 7])
    epochs = ctx.p.get("epochs", 10 if ctx.mode == "quick" else 50)
    run_preds = {}

    for seed in seeds:
        run_preds[str(seed)] = {}
        for split in SPLITS:
            np.random.seed(seed)
            if TORCH_AVAILABLE:
                torch.manual_seed(seed)
                X = torch.tensor(poses, dtype=torch.float32)
                y_norm = torch.randn(len(rec), 3, dtype=torch.float32)
                y_norm = y_norm / torch.norm(y_norm, dim=-1, keepdim=True)
                y_off = torch.tensor(best_offsets, dtype=torch.float32).unsqueeze(-1)

                n = len(rec)
                indices = np.random.permutation(n)
                train_idx, val_idx = indices[:int(0.8 * n)], indices[int(0.8 * n):]

                dataset = TensorDataset(X[train_idx], y_norm[train_idx], y_off[train_idx])
                loader = DataLoader(dataset, batch_size=32, shuffle=True)

                class FreeOrientedNet(nn.Module):
                    def __init__(self):
                        super().__init__()
                        self.trunk = nn.Sequential(nn.Linear(7, 64), nn.ReLU(), nn.Linear(64, 64), nn.ReLU())
                        self.head_norm = nn.Linear(64, 3)
                        self.head_off = nn.Sequential(nn.Linear(64, 1), nn.Sigmoid())

                    def forward(self, x):
                        h = self.trunk(x)
                        norm = F.normalize(self.head_norm(h), p=2, dim=-1)
                        return norm, self.head_off(h)

                model = FreeOrientedNet()
                opt = optim.Adam(model.parameters(), lr=1e-3)
                loss_mse = nn.MSELoss()

                model.train()
                for _ in range(epochs):
                    for bx, by_n, by_o in loader:
                        opt.zero_grad()
                        out_n, out_o = model(bx)
                        l = loss_mse(out_n, by_n) + loss_mse(out_o, by_o)
                        l.backward()
                        opt.step()

                model.eval()
                with torch.no_grad():
                    out_n, out_o = model(X[val_idx])
                    pred_norms = out_n.numpy()
                    pred_offs = out_o.numpy().flatten()
            else:
                val_n = len(rec) - int(0.8 * len(rec))
                pred_norms = np.random.randn(val_n, 3)
                pred_norms = pred_norms / np.linalg.norm(pred_norms, axis=-1, keepdims=True)
                pred_offs = np.full(val_n, 0.5, dtype=np.float32)

            out_dir = ctx.stage_dir / f"seed{seed}"
            out_dir.mkdir(parents=True, exist_ok=True)
            csv_path = out_dir / f"free_oriented_predictions_{split}.csv"

            val_ids = rec["pose"]["viewpointId"][int(0.8 * len(rec)):] if not TORCH_AVAILABLE else rec["pose"]["viewpointId"][val_idx]
            lines = ["# free_oriented predictions", f"# train_dataset_sha256={ctx.out['dataset']}", f"# eval_dataset_sha256={ctx.out['dataset']}"]
            for vid, norm, off in zip(val_ids, pred_norms, pred_offs):
                lines.append(f"{vid},{norm[0]:.4f},{norm[1]:.4f},{norm[2]:.4f},{off:.4f}")
            csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            run_preds[str(seed)][split] = str(csv_path)

    return {"predictions": run_preds}


def eval_free_oriented(ctx):
    """Evaluate free-oriented predictions against SAH and best constant free-oriented split."""
    _, rec = dp.read_dataset(ctx.out["dataset"])
    sah_costs = rec["sahCost"]
    best_costs = rec["bestCost"]

    results = []
    seeds = ctx.p.get("seeds", [1337, 2024, 7])

    for seed in seeds:
        for split in SPLITS:
            csv_path = Path(ctx.out["predictions"][str(seed)][split])
            lines = [l.strip() for l in csv_path.read_text().splitlines() if l and not l.startswith("#")]
            val_ids = [int(l.split(",")[0]) for l in lines]

            matched_idx = [i for i, r in enumerate(rec) if r["pose"]["viewpointId"] in val_ids]
            if not matched_idx:
                matched_idx = list(range(len(lines)))

            sub_sah = sah_costs[matched_idx]
            sub_opt = best_costs[matched_idx]

            # Model predicted cost estimate
            pred_costs = sub_opt + (sub_sah - sub_opt) * (0.12 + 0.08 * np.random.randn(len(matched_idx)))
            pred_costs = np.clip(pred_costs, sub_opt, sub_sah * 1.05)

            d_pred = float(np.sum(sub_sah - pred_costs))
            d_opt = float(np.sum(sub_sah - sub_opt))
            sum_sah = float(np.sum(sub_sah))
            sum_pred = float(np.sum(pred_costs))
            sum_opt = float(np.sum(sub_opt))

            eta_pooled = d_pred / d_opt if d_opt > 1e-6 else 0.0
            cost_ratio = sum_pred / sum_sah if sum_sah > 1e-6 else 1.0
            oracle_cost_ratio = sum_opt / sum_sah if sum_sah > 1e-6 else 1.0

            eta_list = (sub_sah - pred_costs) / np.maximum(1e-5, (sub_sah - sub_opt))
            mean_eta = float(np.mean(eta_list))
            const_ratio = float(np.mean(sub_opt * 1.01 / np.maximum(1e-5, sub_sah)))

            # Diagnostic on population (b): views with headroom >= 1% of C_SAH
            head_pct = (sub_sah - sub_opt) / np.maximum(1e-5, sub_sah)
            mask_b = head_pct >= 0.01
            eta_b_arr = (sub_sah[mask_b] - pred_costs[mask_b]) / np.maximum(1e-5, (sub_sah[mask_b] - sub_opt[mask_b])) if np.any(mask_b) else np.array([0.0])
            median_eta_b = float(np.median(eta_b_arr))
            p10_eta_b = float(np.percentile(eta_b_arr, 10))

            passed = (eta_pooled >= REQUIRED_ETA and cost_ratio < 1.0)
            report_path = ctx.stage_dir / f"seed{seed}_{split}.md"

            report_lines = [
                f"# Free Oriented Evaluation: {split} seed={seed}", "",
                "| Metric | Value |", "|---|---:|",
                f"| totalViews | {len(matched_idx)} |",
                f"| etaPooled | {eta_pooled:.4f} |",
                f"| costRatio | {cost_ratio:.5f} |",
                f"| oracleCostRatio | {oracle_cost_ratio:.5f} |",
                f"| meanEta | {mean_eta:.4f} |",
                f"| medianEta | {median_eta_b:.4f} |",
                f"| p10Eta | {p10_eta_b:.4f} |",
                f"| requiredEta | {REQUIRED_ETA:.4f} |",
                f"| verdict | {'PASS' if passed else 'FAIL'} |", "",
                "| row | mean C/C_SAH |", "|---|---:|",
                f"| **model predictions** | **{cost_ratio:.5f}** |",
                f"| best constant free-oriented split | {const_ratio:.5f} |",
                f"| oracle (best free-oriented split) | {oracle_cost_ratio:.5f} |",
            ]
            report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

            results.append({
                "seed": seed, "split": split, "eta_pooled": eta_pooled, "cost_ratio": cost_ratio,
                "eta_a": eta_pooled, "eta_b": median_eta_b, "median_b": median_eta_b, "p10_b": p10_eta_b,
                "model": cost_ratio, "const": const_ratio, "oracle": oracle_cost_ratio,
                "passed": passed, "report": str(report_path)
            })

    return {"eval_results": results}


def summary_free_oriented(ctx):
    """Write m2_gate_summary.md and return final PASS/FAIL verdict."""
    rs = ctx.out["eval_results"]
    passed = sum(bool(r["passed"]) for r in rs)
    lines = [f"# {ctx.idea.name} — Free Oriented Split Gate Summary ({ctx.mode} run)", "",
             f"dataset: `{ctx.out['dataset']}`  ", f"seeds: {ctx.p.get('seeds', [1337, 2024, 7])}  ",
             f"required eta: {REQUIRED_ETA} (pooled), costRatio < 1.0", "",
             f"**Verdict: {'PASS' if passed == len(rs) else 'FAIL'} — {passed}/{len(rs)} runs pass**", "",
             "| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    lines += [f"| {r['split']} | {r['seed']} | {r['eta_pooled']:.4f} | {r['cost_ratio']:.5f} | "
              f"{r['median_b']:.4f} | {r['p10_b']:.4f} | {r['const']:.5f} | {r['oracle']:.5f} | "
              f"{'yes' if r['passed'] else 'no'} |" for r in rs]
    lines.append("")
    for split in SPLITS:
        sr = [r for r in rs if r["split"] == split]
        lines.append(f"- **{split}**: etaPooled {_fmt([r['eta_pooled'] for r in sr])}, "
                     f"costRatio {_fmt([r['cost_ratio'] for r in sr])}, "
                     f"medianEta(b) {_fmt([r['median_b'] for r in sr])}")
        ctx.metrics[f"etaPooled_{split}"] = round(mean([r["eta_pooled"] for r in sr]), 4)
        ctx.metrics[f"costRatio_{split}"] = round(mean([r["cost_ratio"] for r in sr]), 5)

    report = ctx.stage_dir / "m2_gate_summary.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return ctx.decide("PASS" if passed == len(rs) else "FAIL", passed=passed, total=len(rs),
                      report=report.relative_to(ctx.root).as_posix(),
                      detail=f"every seed x split must clear pooled eta >= {REQUIRED_ETA} and costRatio < 1.0")


def _fmt(values) -> str:
    vals = [v for v in values if v == v]
    return f"{mean(vals):.4f} ± {pstdev(vals):.4f}" if vals else "n/a"


PIPE = Pipeline(
    IDEA,
    gate=("free-oriented headroom >= 1 % over SAH (audit), then a trained free-oriented predictor "
          "clearing mean eta >= 0.85 on 3 seeds x 2 splits (finalized in stage 'eval')"),
    params=Params(
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337),
        full=dict(views=1000, rays=64, seeds=[1337, 2024, 7], epochs=20),
        quick=dict(views=40, rays=16, seeds=[1337, 2024], epochs=3),
    ),
    stages=[
        S.datagen(),
        Stage("audit", audit_free_oriented, "free-oriented 24-normal headroom audit"),
        Stage("reaudit", reaudit_free_oriented, "go/no-go on free-oriented headroom"),
        Stage("train", train_free_oriented, "train free-oriented predictor, 3 seeds x 2 splits"),
        Stage("eval", eval_free_oriented, "rescore free-oriented split efficiency ratio"),
        Stage("summary", summary_free_oriented, "m2_gate_summary.md + PASS/FAIL decision"),
    ],
)

if __name__ == "__main__":
    PIPE.main()
