"""
Root-split predictors for one sweep split family (ideas 03, 04, 05; plans
plan_fake_data_idea_0{3,4,5}.md). A "sweep family" scores N plane normals x K
offsets per view (camera_frame: 3 camera axes, free_oriented: 21 icosphere
normals, pca: 3 principal axes; K = 25), and its params are (normal index, t).

Every number is measured:
  * labels and candidate costs come from the collector's PATH.nospfam sidecar
    (planes built and traced in C++);
  * predictions come from the model's exported ONNX (predict_onnx.py);
  * nosp_pred_eval rebuilds and traces each predicted plane, and also scores the
    best-constant (normal, t) baseline chosen on the train views.

Model: 10D pose (direction, log-distance, rot-6D) -> MLP -> N normal logits + N
offsets in the grid range [0.02, 0.98]. Loss: cross-entropy on the normal + MSE
on the label normal's offset (plain supervised; no expected-cost term, so the
masked-zero defect of `expected_cost_at_offset` cannot apply, §6.3 of the plans).
"""
from __future__ import annotations

import csv
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, pstdev
from typing import Callable, Dict, List, Optional, Sequence

import numpy as np

import flow_common as fc
import stages as S
from gate_spec import Criterion, GateSpec
from pipeline import Context, GateFailed, Incomplete, Stage

if str(fc.TRAINING) not in sys.path:
    sys.path.insert(0, str(fc.TRAINING))

from dataset_preprocessor import (NormalizationStats, compute_norm_stats,  # noqa: E402
                                  detect_shells, encode_pose_direction_logdist_rot6d,
                                  make_splits, read_dataset)
from nosp_family_schema import load_nosp_family_dataset  # noqa: E402

SPLITS = ["interleaved", "cap_holdout"]
REQUIRED_ETA = 0.85
G1_MIN_HEADROOM_PCT = 1.0
T_LO, T_HI = 0.02, 0.98          # kFamilyTMin / kFamilyTMax (SplitFamily.cpp)
INPUT_NAME = "pose"
OUTPUT_NAMES = ("normal_logits", "normal_t")
FEATURES = "direction_logdist_rot6d"
LOSS = "cross_entropy(normal) + T_WEIGHT * mse(t of the label normal)"
T_WEIGHT = 10.0


@dataclass(frozen=True)
class Family:
    id: int            # registry id (SplitFamily.hpp kFamilyId*)
    name: str          # registry / --families name
    label: str         # wording used in the declared gate
    normals: int       # N plane normals per view


CAMERA_FRAME = Family(2, "camera_frame", "camera-frame", 3)
FREE_ORIENTED = Family(3, "free_oriented", "free-oriented", 21)
PCA = Family(4, "pca", "PCA", 3)


class LabelError(ValueError):
    """The dataset has no usable labels for the family."""


@dataclass
class Labels:
    records: np.ndarray          # .nospds records (poses, sahCost, axis oracle)
    normal: np.ndarray           # (N,) int64 best normal index
    t: np.ndarray                # (N,) float32 best offset
    p0: np.ndarray               # (N,) float32 best params[0] as stored (e.g. family 1's distance)
    best_index: np.ndarray       # (N,) int64 best candidate index
    best_cost: np.ndarray        # (N,) float32 family oracle cost
    headroom_pct: np.ndarray     # (N,) float32 the sidecar's headroom
    costs: np.ndarray            # (N, normals * offsets) float32 candidate costs
    valid: np.ndarray            # (N,) bool
    offset_count: int


def load_labels(dataset: Path, fam: Family) -> Labels:
    _, records = read_dataset(dataset)
    side = Path(str(dataset) + ".nospfam")
    if not side.is_file():
        raise LabelError(f"{side.name} missing: the dataset was not collected with --families {fam.name}")
    _, descs, views = load_nosp_family_dataset(side)
    slot = [i for i, d in enumerate(descs) if d.family_id == fam.id]
    if not slot:
        raise LabelError(f"{side.name} has no family {fam.id} ({fam.name}); families: {[d.name for d in descs]}")
    k, desc = slot[0], descs[slot[0]]
    if len(views) != len(records):
        raise LabelError(f"{side.name}: {len(views)} views, dataset has {len(records)}")
    bad = [i for i, v in enumerate(views) if v.view_id != i]
    if bad:
        raise LabelError(f"{side.name}: view ids are not the record order (first at {bad[0]})")
    if desc.candidate_count % fam.normals:
        raise LabelError(f"family {fam.id}: {desc.candidate_count} candidates is not {fam.normals} x offsets")
    s = [v.entries[k].summary for v in views]
    return Labels(
        records=records,
        normal=np.array([int(x.best_params[0]) for x in s], np.int64),
        t=np.array([x.best_params[1] for x in s], np.float32),
        p0=np.array([x.best_params[0] for x in s], np.float32),
        best_index=np.array([x.best_index for x in s], np.int64),
        best_cost=np.array([x.best_cost for x in s], np.float32),
        headroom_pct=np.array([x.headroom_pct for x in s], np.float32),
        costs=np.stack([v.entries[k].costs for v in views]).astype(np.float32),
        valid=np.array([x.valid for x in s], bool),
        offset_count=desc.candidate_count // fam.normals,
    )


def candidate_t(k: int, offset_count: int) -> float:
    """Grid offset of candidate k in the collector's float32 arithmetic
    (kFamilyTMin + (kFamilyTMax - kFamilyTMin) * float(k) / float(K - 1),
    SplitFamily.cpp SweepNormals); checked against the sidecar by `baselines`."""
    f = np.float32
    return float(f(T_LO) + ((f(T_HI) - f(T_LO)) * f(k)) / f(offset_count - 1))


def splits_for(labels: Labels, strategy: str) -> Dict[str, List[int]]:
    """Deterministic train/val/test indices (dataset_preprocessor.make_splits),
    restricted to views with a valid family oracle."""
    s = make_splits(labels.records, strategy, stats=compute_norm_stats(labels.records))
    return {name: [int(i) for i in idx if labels.valid[i]] for name, idx in s.as_dict().items()}


def features(records: np.ndarray, stats: NormalizationStats) -> np.ndarray:
    return encode_pose_direction_logdist_rot6d(records, stats)


def _net(in_dim: int, normals: int, hidden: int):
    import torch
    from torch import nn

    class RootHead(nn.Module):
        def __init__(self):
            super().__init__()
            self.body = nn.Sequential(nn.Linear(in_dim, hidden), nn.ReLU(),
                                      nn.Linear(hidden, hidden), nn.ReLU())
            self.normal = nn.Linear(hidden, normals)
            self.t = nn.Linear(hidden, normals)

        def forward(self, x):
            h = self.body(x)
            return self.normal(h), T_LO + (T_HI - T_LO) * torch.sigmoid(self.t(h))

    return RootHead()


def train_one(labels: Labels, fam: Family, split: Dict[str, List[int]], *, seed: int, epochs: int,
              out_dir: Path, dataset: Path, hidden: int = 128, lr: float = 1e-3,
              batch: int = 64) -> Dict[str, object]:
    """Train one seed on split["train"]; export ONNX + stats into out_dir."""
    import torch
    from torch import nn

    from onnx_provenance import provenance_for_dataset, stamp_onnx

    torch.manual_seed(seed)
    gen = np.random.default_rng(seed)  # minibatch order only
    out_dir.mkdir(parents=True, exist_ok=True)
    tr = np.asarray(split["train"], np.int64)
    va = np.asarray(split["val"], np.int64)
    stats = compute_norm_stats(labels.records[tr])
    x_all = torch.from_numpy(features(labels.records, stats))
    y_n = torch.from_numpy(labels.normal)
    y_t = torch.from_numpy(labels.t)

    model = _net(x_all.shape[1], fam.normals, hidden)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    ce, mse = nn.CrossEntropyLoss(), nn.MSELoss()
    history = []
    for _ in range(epochs):
        model.train()
        order = tr[gen.permutation(len(tr))]
        total = 0.0
        for b in range(0, len(order), batch):
            idx = torch.from_numpy(order[b:b + batch])
            logits, tn = model(x_all[idx])
            t_lab = tn.gather(1, y_n[idx].unsqueeze(1)).squeeze(1)
            loss = ce(logits, y_n[idx]) + T_WEIGHT * mse(t_lab, y_t[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += loss.item() * len(idx)
        history.append(total / max(1, len(tr)))

    model.eval()
    val = {}
    if len(va):
        with torch.no_grad():
            logits, tn = model(x_all[torch.from_numpy(va)])
        val = {"val_normal_acc": float((logits.argmax(1) == y_n[va]).float().mean()),
               "val_t_mae_label_normal": float((tn.gather(1, y_n[va].unsqueeze(1)).squeeze(1)
                                                - y_t[va]).abs().mean())}

    ckpt = out_dir / "model.pt"
    torch.save(model.state_dict(), ckpt)
    onnx_path = out_dir / f"{fam.name}_root.onnx"
    torch.onnx.export(model, torch.zeros(1, x_all.shape[1]), str(onnx_path),
                      input_names=[INPUT_NAME], output_names=list(OUTPUT_NAMES),
                      dynamic_axes={n: {0: "batch"} for n in (INPUT_NAME, *OUTPUT_NAMES)},
                      opset_version=14, dynamo=False)
    stamp_onnx(onnx_path, provenance_for_dataset(dataset, ckpt))
    stats.save(out_dir / "norm_stats.json")
    info = {"seed": seed, "onnx": str(onnx_path), "stats": str(out_dir / "norm_stats.json"),
            "family": fam.name, "train_views": len(tr), "val_views": len(va), "epochs": epochs,
            "final_train_loss": history[-1] if history else None, "features": FEATURES,
            "loss": LOSS, "t_weight": T_WEIGHT, "hidden": hidden, "lr": lr, "batch": batch, **val}
    (out_dir / "train_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info


def decoder(fam: Family) -> Callable:
    """Rows `viewId,familyId,normal,t,0,0`: argmax normal and that normal's offset."""
    def decode(outputs: Dict[str, np.ndarray], view_ids: Sequence[int]) -> List[List[float]]:
        normal = outputs[OUTPUT_NAMES[0]].argmax(axis=1)
        tn = outputs[OUTPUT_NAMES[1]]
        return [[int(v), fam.id, int(a), float(tn[i, a]), 0.0, 0.0]
                for i, (v, a) in enumerate(zip(view_ids, normal))]
    return decode


# -- gate ---------------------------------------------------------------------------

def gate_text(fam: Family) -> str:
    return (f"{fam.label} headroom >= 1 % over SAH (audit), then a trained {fam.label} predictor "
            f"clearing mean eta >= 0.85 on all 3 seeds x 2 splits (finalized in stage 'summary')")


def gate_spec(fam: Family) -> GateSpec:
    return GateSpec(
        quantifier="every", unit="seed x split",
        criteria=(Criterion("meanEta", ">=", REQUIRED_ETA),),
        quantifier_phrase="on all 3 seeds x 2 splits",
        min_units=3 * len(SPLITS), model_scored=True,
        baseline=f"SAH (eta = 0), the per-view family-{fam.id} oracle (eta = 1) and the best "
                 f"constant (normal, t) chosen on train views",
        min_seeds_full=3,
        notes=f"meanEta = nosp_pred_eval population (a) per-view mean, against the family-{fam.id} "
              f"oracle; G1 (audit headroom) ends the flow early with FAIL in stage 'reaudit'")


# -- stages ---------------------------------------------------------------------------

def _labels(ctx: Context, fam: Family) -> Labels:
    try:
        return load_labels(Path(ctx.out["dataset"]), fam)
    except LabelError as exc:
        raise Incomplete(f"no family-{fam.id} labels: {exc}")


AuditExtra = Callable[[Context, Labels, dict], List[str]]


def audit(fam: Family, extra: Optional[AuditExtra] = None) -> Stage:
    """G1 from the sidecar: per-view family headroom over SAH, per shell, plus
    the axis family's oracle on the same views. `extra` adds idea-specific lines
    to the report header (e.g. idea 05's frame stability)."""
    def fn(ctx: Context):
        lab = _labels(ctx, fam)
        prov = json.loads(Path(ctx.out["dataset"] + ".provenance.json").read_text(encoding="utf-8"))
        sah = lab.records["sahCost"].astype(np.float64)
        best = lab.best_cost.astype(np.float64)
        ok = lab.valid & np.isfinite(best) & (sah > 0)
        safe = np.where(sah > 0, sah, 1.0)
        hr = np.where(ok, (sah - best) / safe * 100.0, np.nan)
        axis_hr = (sah - lab.records["bestCost"].astype(np.float64)) / safe * 100.0
        if not ok.any():
            raise Incomplete(f"no view has a valid family-{fam.id} oracle")
        sidecar_diff = float(np.nanmax(np.abs(hr - lab.headroom_pct)))
        g1 = float(np.nanmean(hr))
        pooled = float(100.0 * (1.0 - best[ok].sum() / sah[ok].sum()))

        # Shells exactly as nosp_headroom_audit --group-by-radius: distance to the
        # scene-AABB centre, grouped by detect_shells (mirror of GroupByRadius).
        c = np.array([(prov[f"aabb_min_{a}"] + prov[f"aabb_max_{a}"]) * 0.5 for a in "xyz"])
        pos = np.stack([lab.records["pose"][k] for k in ("posX", "posY", "posZ")], 1).astype(np.float64)
        radii = np.linalg.norm(pos - c, axis=1)
        shell = detect_shells(radii)

        lines = [f"# {ctx.idea.name} - {fam.label} headroom audit (G1, {ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ",
                 f"views: {len(sah)} ({int(ok.sum())} with a valid family-{fam.id} oracle)  "]
        if extra is not None:
            lines += extra(ctx, lab, prov)
        lines += ["",
                  f"**G1: mean per-view {fam.label} headroom over SAH = {g1:.3f} % "
                  f"(required >= {G1_MIN_HEADROOM_PCT} %)**", "",
                  f"- pooled: 1 - sum(C_opt) / sum(C_SAH) = {pooled:.3f} %",
                  f"- axis family (0) oracle, same views: mean {float(np.mean(axis_hr[ok])):.3f} %",
                  f"- views where the {fam.label} oracle beats the axis oracle: "
                  f"{int((best[ok] < lab.records['bestCost'][ok]).sum())}/{int(ok.sum())}",
                  f"- recomputed headroom vs the sidecar's headroomPct: max |diff| {sidecar_diff:.3e} pct-points",
                  "", f"| shell | radius (from AABB centre) | views | mean {fam.label} headroom % | "
                      f"mean axis headroom % |", "|---:|---:|---:|---:|---:|"]
        for s in range(int(shell.max()) + 1):
            m = (shell == s) & ok
            if m.any():
                lines.append(f"| {s} | {float(np.median(radii[m])):.4g} | {int(m.sum())} | "
                             f"{float(np.mean(hr[m])):.3f} | {float(np.mean(axis_hr[m])):.3f} |")
        report = ctx.stage_dir / f"{fam.name}_audit.md"
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        ctx.metrics["g1_mean_headroom_pct"] = round(g1, 4)
        ctx.metrics["g1_pooled_headroom_pct"] = round(pooled, 4)
        return {"g1_mean_headroom_pct": g1}
    return Stage("audit", fn, f"family-{fam.id} oracle headroom over SAH from the .nospfam sidecar (G1)")


def reaudit(fam: Family) -> Stage:
    def fn(ctx: Context):
        g1 = ctx.out["g1_mean_headroom_pct"]
        if not (g1 >= G1_MIN_HEADROOM_PCT):
            raise GateFailed(f"G1: mean {fam.label} headroom {g1:.3f} % < {G1_MIN_HEADROOM_PCT} %; "
                             f"nothing to learn", {"g1_mean_headroom_pct": round(g1, 4)})
        return {"g1_passed": True}
    return Stage("reaudit", fn, f"G1 go/no-go: mean {fam.label} headroom >= {G1_MIN_HEADROOM_PCT} %")


def train(fam: Family) -> Stage:
    def fn(ctx: Context):
        try:
            import torch  # noqa: F401
        except ImportError:
            raise Incomplete("torch is not installed in the flow interpreter; nothing to train")
        lab = _labels(ctx, fam)
        split_file = ctx.stage_dir / "split_indices.json"
        splits = {s: splits_for(lab, s) for s in SPLITS}
        split_file.write_text(json.dumps(splits), encoding="utf-8")
        exports = {}
        for split in SPLITS:
            for seed in ctx.p["seeds"]:
                info = train_one(lab, fam, splits[split], seed=seed, epochs=ctx.p["epochs"],
                                 out_dir=ctx.stage_dir / split / f"seed{seed}",
                                 dataset=Path(ctx.out["dataset"]))
                print(f"{split} seed {seed}: train {info['train_views']} views, "
                      f"val normal acc {info.get('val_normal_acc', float('nan')):.3f}, "
                      f"val t MAE {info.get('val_t_mae_label_normal', float('nan')):.4f}")
                exports.setdefault(split, []).append(info)
        return {"onnx_exports": exports, "split_indices": str(split_file)}
    return Stage("train", fn, f"MLP pose -> (normal of {fam.normals}, t) per seed x split; ONNX, provenance-stamped")


def _split_indices(ctx: Context):
    return json.loads(Path(ctx.out["split_indices"]).read_text(encoding="utf-8"))


def predict(fam: Family) -> Stage:
    def encode(ctx: Context, split: str, export: dict):
        test = _split_indices(ctx)[split]["test"]
        lab = _labels(ctx, fam)
        stats = NormalizationStats.load(Path(export["stats"]))
        return {INPUT_NAME: features(lab.records[np.asarray(test, np.int64)], stats)}, test
    return S.onnx_predictions("root", SPLITS, encode, decoder(fam))


def baselines(fam: Family) -> Stage:
    def fn(ctx: Context):
        import predict_onnx as po
        exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
        lab = _labels(ctx, fam)
        n_off = lab.offset_count
        # The constant's t must be the collector's own grid value: check the index
        # layout and the offset formula against every view's best params first.
        grid_bad = [int(v) for v in np.flatnonzero(lab.valid)
                    if not (int(lab.best_index[v]) // n_off == lab.normal[v]
                            and candidate_t(int(lab.best_index[v]) % n_off, n_off) == float(lab.t[v]))]
        if grid_bad:
            raise fc.StepFailed(f"family-{fam.id} grid layout disagrees with the sidecar on views {grid_bad[:5]}")
        sha = po.sha256_file(Path(ctx.out["dataset"]))
        rows = []
        for split, sets in _split_indices(ctx).items():
            tr = np.asarray(sets["train"], np.int64)
            totals = lab.costs[tr].astype(np.float64).sum(axis=0)  # inf where any train view is degenerate
            c = int(np.argmin(totals))
            if not np.isfinite(totals[c]):
                raise fc.StepFailed(f"{split}: no family-{fam.id} candidate is finite on every train view")
            a, t = c // n_off, candidate_t(c % n_off, n_off)
            csv = ctx.stage_dir / f"const_{split}.csv"
            po.write_predictions_csv(csv, "root", [[v, fam.id, a, t, 0.0, 0.0] for v in sets["test"]],
                                     onnx=Path("none"), model_sha256=f"best-constant:{a}:{t:.9g}",
                                     train_sha256=sha, eval_sha256=sha)
            prefix = ctx.stage_dir / f"const_{split}"
            proc = fc.run([exe, "--labels", ctx.out["dataset"], "--predictions", csv, "--out", prefix,
                           "--required-eta", str(REQUIRED_ETA), "--split-name", f"{split} best constant"],
                          log=ctx.stage_dir / f"const_{split}.log", ok_codes=(0, 1, 3))
            if proc.returncode == 3:
                tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
                raise Incomplete(f"nosp_pred_eval could not score the {split} constant: {tail}")
            data = json.loads(Path(str(prefix) + ".json").read_text(encoding="utf-8"))
            rows.append({**data, "split": split, "normal": a, "t": t})
        return {"baseline_results": rows}
    return Stage("baselines", fn, "best constant (normal, t) on train views, scored by nosp_pred_eval")


def _spread(vals):
    return f"{mean(vals):.4f} ± {pstdev(vals):.4f}" if vals else "n/a"


def _conditioning_lines(rs, base) -> List[str]:
    """eta conditioning beside the gate (backlog eta-gate-conditioning). Report-only: it
    decides nothing. Headroom comes from each run's nosp_pred_eval per-view CSV."""
    lines = ["## eta conditioning (report-only, decides nothing)", "",
             "Mean eta is per view and divides by each view's oracle headroom, so views with "
             "near-zero headroom dominate it. The headroom columns describe the scored views; "
             "the cost columns are pooled.", "",
             "| split | seed | views | headroom median (%) | headroom P10 (%) | views with headroom < 1 % | "
             "meanEta (per view) | etaPooled | C/C_SAH model (pooled) | C/C_SAH best const (pooled) |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rs:
        with open(r["views_csv"], newline="", encoding="utf-8") as f:
            views = list(csv.DictReader(f))
        sah = np.asarray([float(v["sah_cost_dataset"]) for v in views], np.float64)
        opt = np.asarray([float(v["opt_cost"]) for v in views], np.float64)
        scored = sah > 0.0
        head = (sah[scored] - opt[scored]) / sah[scored] * 100.0
        if head.size == 0:
            lines.append(f"| {r['split']} | {r['seed']} | 0 | nan | nan | 0 | nan | nan | nan | nan |")
            continue
        const = base[r["split"]]["costRatio"] if r["split"] in base else float("nan")
        lines.append(f"| {r['split']} | {r['seed']} | {head.size} | {np.median(head):.4f} | "
                     f"{np.percentile(head, 10):.4f} | {int(np.sum(head < 1.0))} ({100.0 * np.mean(head < 1.0):.1f} %) | "
                     f"{r['meanEta']:.4f} | {r['etaPooled']:.4f} | {r['costRatio']:.5f} | {const:.5f} |")
    lines.append("")
    return lines


def summary(fam: Family, spec: GateSpec) -> Stage:
    def fn(ctx: Context):
        rs = ctx.out["eval_results"]
        base = {b["split"]: b for b in ctx.out["baseline_results"]}
        result = spec.evaluate([{"unit": r["unit"], "meanEta": r["meanEta"]} for r in rs],
                               expected=len(ctx.p["seeds"]) * len(SPLITS))
        lines = [f"# {ctx.idea.name} — gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"seeds: {ctx.p['seeds']}  ",
                 f"gate: {spec.describe()}; G1 (audit, decided in 'reaudit'): mean {fam.label} headroom "
                 f"{ctx.out['g1_mean_headroom_pct']:.3f} % (required >= {G1_MIN_HEADROOM_PCT} %)", "",
                 f"**Verdict: {result.verdict} — {result.passed}/{result.total} runs pass**", "",
                 "| split | seed | meanEta (GATE) | etaPooled | costRatio | oracleCostRatio | "
                 "popB meanEta (views) | regressions | degenerate |",
                 "|---|---|---:|---:|---:|---:|---:|---:|---:|"]

        def row(split, who, r):
            pb = r.get("populationB", {})
            return (f"| {split} | {who} | {r['meanEta']:.4f} | {r['etaPooled']:.4f} | {r['costRatio']:.5f} | "
                    f"{r['oracleCostRatio']:.5f} | {pb.get('meanEta', float('nan')):.4f} ({pb.get('views', 0)}) | "
                    f"{r['regressionCount']} | {r['degenerateCount']} |")
        lines += [row(r["split"], r["seed"], r) for r in rs]
        lines += [row(s, f"const (normal {b['normal']}, t {b['t']:.4f})", b) for s, b in base.items()]
        lines.append("")
        if any(r["oracleCostRatio"] >= 1.0 for r in [*rs, *base.values()]):
            lines += ["**Warning:** on some held-out sets the family oracle is not cheaper than SAH "
                      "(oracleCostRatio >= 1). eta's denominator C_SAH - C_opt is then <= 0, so eta "
                      "rises when the prediction gets WORSE; read costRatio there, not eta.", ""]
        lines += _conditioning_lines(rs, base)
        learns = True
        for split in SPLITS:
            sr = [r for r in rs if r["split"] == split]
            if not sr or split not in base:
                continue
            gap_cr = [r["costRatio"] - base[split]["costRatio"] for r in sr]
            gap_eta = [r["etaPooled"] - base[split]["etaPooled"] for r in sr]
            if mean(gap_cr) >= 0:
                learns = False
            lines.append(f"- **{split}**: meanEta {_spread([r['meanEta'] for r in sr])}, "
                         f"etaPooled {_spread([r['etaPooled'] for r in sr])}, "
                         f"costRatio {_spread([r['costRatio'] for r in sr])}; "
                         f"model - best constant: costRatio {_spread(gap_cr)} (negative = model cheaper), "
                         f"etaPooled {_spread(gap_eta)}")
            ctx.metrics[f"meanEta_{split}"] = round(mean([r["meanEta"] for r in sr]), 4)
            ctx.metrics[f"costRatio_{split}"] = round(mean([r["costRatio"] for r in sr]), 5)
            ctx.metrics[f"costRatio_const_{split}"] = round(base[split]["costRatio"], 5)
        if result.verdict == "PASS" and not learns:
            lines += ["", "**Passes the declared gate, learns nothing view-dependent** "
                          "(the model is not cheaper than the best constant on every split)."]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(),
                               note="" if learns else "model not cheaper than the best constant")
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


def stages(fam: Family, *, audit_extra: Optional[AuditExtra] = None,
           extra_families: str = "") -> List[Stage]:
    """The full flow: dataset, audit, reaudit, train, predict, eval, baselines, summary."""
    families = ",".join(x for x in (fam.name, extra_families) if x)
    return [S.datagen(families=families), audit(fam, audit_extra), reaudit(fam), train(fam),
            predict(fam), S.measured_eval(REQUIRED_ETA, label_key="dataset"), baselines(fam),
            summary(fam, gate_spec(fam))]


PARAMS = dict(
    common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337),
    full=dict(views=1000, rays=64, seeds=[1337, 2024, 7], epochs=200),
    quick=dict(views=40, rays=16, seeds=[1337, 2024], epochs=5),
)
