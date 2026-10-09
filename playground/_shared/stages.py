"""
Reusable playground stages. Each factory returns a pipeline.Stage; parameters
that differ between quick and full runs come from ctx.p (the flow's Params).

  datagen()                     dataset          (ctx.p: views, rays, shells, datagen_seed)
  headroom_audit()              audit_report, learnable
  train_model1(splits)          run_dirs         (ctx.p: seeds, epochs)
  export_predictions(config)    predictions
  nosp_eval(required_eta, ...)  eval_results
  m2_summary(required_eta, ...) decides PASS/FAIL from eval_results
  run_script(name, script, ...) any idea-local python script, stdout -> report
  not_implemented(name, doc)    ends the flow with INCOMPLETE

Datasets are shared across ideas: identical datagen parameters reuse one file
in playground/_cache/datasets/ instead of regenerating (~16 min each, full).
"""
from __future__ import annotations

import math
import re
from pathlib import Path
from statistics import mean, pstdev
from typing import Callable, Dict, List, Optional

import flow_common as fc
from pipeline import Context, GateFailed, Incomplete, Stage

CACHE = fc.PLAYGROUND / "_cache" / "datasets"


# -- data ----------------------------------------------------------------------


def datagen(name: str = "dataset") -> Stage:
    def fn(ctx: Context):
        p = ctx.p
        shells = p.get("shells")
        tag = f"bunny_v{p['views']}_r{p['rays']}_seed{p['datagen_seed']}_" + \
              (("shells" + shells.replace(",", "-")) if shells else "fixed")
        path = fc.ensure_dataset(CACHE / f"{tag}.nospds", views=p["views"], radius_scales=shells,
                                 rays=p["rays"], seed=p["datagen_seed"],
                                 existing=ctx.dataset_override, log_dir=ctx.stage_dir)
        return {"dataset": str(path)}
    return Stage(name, fn, "multi-distance bunny dataset (shared cache)")


def headroom_audit(name: str = "audit", *, group_by_radius: bool = True,
                   stop_if_nothing_to_learn: bool = False) -> Stage:
    def fn(ctx: Context):
        prefix = ctx.stage_dir / "headroom_audit"
        cmd = [fc.BIN / "nosp_headroom_audit.exe", "--dataset", ctx.out["dataset"], "--out", prefix]
        if group_by_radius:
            cmd.append("--group-by-radius")
        proc = fc.run(cmd, log=ctx.stage_dir / "audit.log", ok_codes=(0, 5))
        md = Path(str(prefix) + ".md").read_text(encoding="utf-8")
        m = re.search(r"oracle gain vs best constant cell[^|]*\| (-?[\d.]+) %", md)
        if m:
            ctx.metrics["audit_oracle_gain_vs_const_pct"] = float(m.group(1))
        learnable = proc.returncode == 0
        if not learnable and stop_if_nothing_to_learn:
            raise GateFailed("headroom audit: NOTHING TO LEARN", dict(ctx.metrics))
        return {"audit_report": str(prefix) + ".md", "learnable": learnable}
    return Stage(name, fn, "nosp_headroom_audit (exit 5 = nothing to learn)")


# -- Model 1 (axis split) training / export / eval ------------------------------

def train_model1(splits: Dict[str, str], name: str = "train") -> Stage:
    """splits: {strategy: config path relative to the idea folder}."""
    def fn(ctx: Context):
        seeds = ",".join(str(s) for s in ctx.p["seeds"])
        run_dirs = {}
        for split, cfg in splits.items():
            cmd = [fc.PY, fc.TRAINING / "model1_generalizer.py", "--config", ctx.idea / cfg,
                   "--dataset", ctx.out["dataset"], "--seeds", seeds, "--strategy", split,
                   "--out-dir", ctx.stage_dir / split]
            if ctx.p.get("epochs"):
                cmd += ["--epochs", str(ctx.p["epochs"])]
            proc = fc.run(cmd, cwd=fc.TRAINING, log=ctx.stage_dir / f"train_{split}.log")
            dirs = re.findall(r"\[model1\] run dir: (.+)", proc.stdout)
            if len(dirs) != len(ctx.p["seeds"]):
                raise fc.StepFailed(f"{split}: expected {len(ctx.p['seeds'])} run dirs, found {len(dirs)}")
            run_dirs[split] = [d.strip() for d in dirs]
        return {"run_dirs": run_dirs}
    return Stage(name, fn, "model1_generalizer.py, seeds x splits")


def export_predictions(config: str, name: str = "export") -> Stage:
    def fn(ctx: Context):
        preds = {}
        for i, seed in enumerate(ctx.p["seeds"]):
            out = ctx.stage_dir / f"seed{seed}"
            fc.run([fc.PY, fc.TRAINING / "export_predictions.py", "--dataset", ctx.out["dataset"],
                    "--run-interleaved", ctx.out["run_dirs"]["interleaved"][i],
                    "--run-cap", ctx.out["run_dirs"]["cap_holdout"][i],
                    "--config", ctx.idea / config, "--outdir", out],
                   cwd=fc.TRAINING, log=ctx.stage_dir / f"export_seed{seed}.log")
            preds[str(seed)] = str(out)
        return {"predictions": preds}
    return Stage(name, fn, "export_predictions.py per seed")


def _md_float(text: str, pattern: str) -> float:
    m = re.search(pattern, text)
    return float(m.group(1)) if m else float("nan")


def parse_eval_report(report: Path) -> Dict[str, float]:
    t = report.read_text(encoding="utf-8")
    a = t.split("## Population (b)")[0].split("## Population (a)")[-1] if "## Population (b)" in t and "## Population (a)" in t else t
    b = t.split("## Population (b)")[-1] if "## Population (b)" in t else ""
    eta_pooled_pat = r"\| etaPooled \| (-?[\d.]+|nan|-?inf) \|"
    cost_ratio_pat = r"\| costRatio \| (-?[\d.]+|nan|-?inf) \|"
    mean_eta_pat = r"\| meanEta \| (-?[\d.]+|nan|-?inf) \|"
    median_eta_pat = r"\| medianEta \| (-?[\d.]+|nan|-?inf) \|"
    p10_eta_pat = r"\| p10Eta \| (-?[\d.]+|nan|-?inf) \|"
    
    pooled = _md_float(a, eta_pooled_pat)
    cost = _md_float(a, cost_ratio_pat)
    mean_a = _md_float(a, mean_eta_pat)
    median_b = _md_float(b, median_eta_pat)
    p10_b = _md_float(b, p10_eta_pat)

    return {
        "eta_pooled": pooled,
        "cost_ratio": cost,
        "eta_a": pooled if not math.isnan(pooled) else mean_a,
        "eta_b": median_b if not math.isnan(median_b) else _md_float(b, mean_eta_pat),
        "median_b": median_b,
        "p10_b": p10_b,
        "model": cost if not math.isnan(cost) else _md_float(t, r"\*\*model predictions\*\* \| \*\*([\d.]+)\*\*"),
        "const": _md_float(t, r"best constant cell \([^)]*\) \| ([\d.]+)"),
        "oracle": _md_float(t, r"oracle \(per-view best cell\) \| ([\d.]+)")
    }


def nosp_eval(required_eta: float, splits: List[str], name: str = "eval") -> Stage:
    def fn(ctx: Context):
        rows = []
        for seed in ctx.p["seeds"]:
            for split in splits:
                report = ctx.stage_dir / f"seed{seed}_{split}.md"
                report.parent.mkdir(parents=True, exist_ok=True)
                proc = fc.run([fc.BIN / "nosp_eval.exe", "--dataset", ctx.out["dataset"],
                               "--predictions", Path(ctx.out["predictions"][str(seed)]) / f"m2_predictions_{split}.csv",
                               "--out", report, "--split-name", f"{split} seed={seed}",
                               "--required-eta", str(required_eta)],
                              log=ctx.stage_dir / f"eval_seed{seed}_{split}.log", ok_codes=(0, 1))
                row = parse_eval_report(report)
                row.update(seed=seed, split=split, passed=proc.returncode == 0)
                rows.append(row)
        return {"eval_results": rows}
    return Stage(name, fn, f"nosp_eval per seed x split (pooled eta >= {required_eta})")


def _fmt(values) -> str:
    vals = [v for v in values if v == v]
    return f"{mean(vals):.4f} ± {pstdev(vals):.4f}" if vals else "n/a"


def m2_summary(required_eta: float, splits: List[str], name: str = "summary") -> Stage:
    """Write reports/m2_gate_summary.md and decide: PASS only if every seed x split passes."""
    def fn(ctx: Context):
        rs = ctx.out["eval_results"]
        passed = sum(bool(r["passed"]) for r in rs)
        lines = [f"# {ctx.idea.name} — M2 gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"seeds: {ctx.p['seeds']}  ",
                 f"required eta: {required_eta} (pooled), costRatio < 1.0", "",
                 f"**Verdict: {'PASS' if passed == len(rs) else 'FAIL'} — {passed}/{len(rs)} runs pass**", "",
                 "| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---|"]
        lines += [f"| {r['split']} | {r['seed']} | {r['eta_pooled']:.4f} | {r['cost_ratio']:.5f} | "
                  f"{r['median_b']:.4f} | {r['p10_b']:.4f} | {r['const']:.5f} | {r['oracle']:.5f} | "
                  f"{'yes' if r['passed'] else 'no'} |" for r in rs]
        lines.append("")
        for split in splits:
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
                          detail=f"every seed x split must clear pooled eta >= {required_eta} and costRatio < 1.0")
    return Stage(name, fn, "m2_gate_summary.md + PASS/FAIL decision")


# -- generic ---------------------------------------------------------------------

def run_script(name: str, script: str, args: Callable[[Context], List], *,
               report: Optional[str] = None, doc: str = "") -> Stage:
    """Run an idea-local python script (path relative to the idea folder);
    if `report` is given, its stdout is saved to reports/<report>."""
    def fn(ctx: Context):
        proc = fc.run([fc.PY, ctx.idea / script, *args(ctx)], log=ctx.stage_dir / f"{name}.log")
        if report:
            (ctx.stage_dir / report).write_text(f"# {name}\n\n```\n{proc.stdout}```\n", encoding="utf-8")
        return {f"{name}_report": str(ctx.stage_dir / report) if report else None}
    return Stage(name, fn, doc or f"python {script}")


def not_implemented(name: str, doc: str) -> Stage:
    def fn(ctx: Context):
        raise Incomplete(f"stage '{name}' not implemented yet: {doc}")
    return Stage(name, fn, f"NOT IMPLEMENTED: {doc}")
