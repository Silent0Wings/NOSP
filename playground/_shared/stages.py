"""
Reusable playground stages. Each factory returns a pipeline.Stage; parameters
that differ between quick and full runs come from ctx.p (the flow's Params).

  datagen()                     dataset          (ctx.p: views, rays, shells, datagen_seed)
  headroom_audit()              audit_report, learnable
  partitioner_gradient(variant, workload)  dataset, <name>_dir
                                nosp_partitioner_gradient collection mode; ctx.p:
                                radius_scales, directions, rays, look_offsets,
                                look_azimuths, seed, smoke
  train_model1(splits)          run_dirs         (ctx.p: seeds, epochs)
  export_predictions(config)    predictions
  nosp_eval(required_eta, ...)  eval_results
  m2_summary(required_eta, ...) decides PASS/FAIL from eval_results
  run_script(name, script, ...) any idea-local python script, stdout -> report
  repo_script(name, script, ...) any `tools/training/` script, stdout -> report
  not_implemented(name, doc)    ends the flow with INCOMPLETE

Datasets are shared across ideas: identical datagen parameters reuse one file
in playground/_cache/datasets/ instead of regenerating (~16 min each, full).
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from statistics import mean, pstdev
from typing import Callable, Dict, List, Optional, Sequence

import flow_common as fc
from pipeline import Context, GateFailed, Incomplete, Stage
from gate_spec import Criterion, GateSpec

CACHE = fc.PLAYGROUND / "_cache" / "datasets"


# -- data ----------------------------------------------------------------------


def datagen(name: str = "dataset", families: Optional[str] = None,
            datagen_args: Sequence[str] = ()) -> Stage:
    """`families`: extra split families for nosp_datagen --families (PATH.nospfam).
    They are part of the cache tag, so a dataset without the sidecar is never reused.
    `datagen_args`: further nosp_datagen flags (e.g. --view-depth-range camera_to_far),
    also part of the tag."""
    def fn(ctx: Context):
        p = ctx.p
        shells = p.get("shells")
        tag = f"bunny_v{p['views']}_r{p['rays']}_seed{p['datagen_seed']}_" + \
              (("shells" + shells.replace(",", "-")) if shells else "fixed") + \
              (("_fam-" + families.replace(",", "-")) if families else "") + \
              "".join("_" + a.lstrip("-").replace("_", "") for a in datagen_args)
        path = fc.ensure_dataset(CACHE / f"{tag}.nospds", views=p["views"], radius_scales=shells,
                                 rays=p["rays"], seed=p["datagen_seed"],
                                 existing=ctx.dataset_override, log_dir=ctx.stage_dir,
                                 families=families, extra_args=list(datagen_args))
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


def _num(text: str) -> float:
    try:
        return float(text)
    except ValueError:
        return float("nan")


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

    # Pooled aggregates only (sum C / sum C_SAH), so the summary never sets a pooled model
    # beside a per-view mean. oracleCostRatio is in population (a) (the gate population).
    oracle_pooled = _md_float(a, r"\| oracleCostRatio \| (-?[\d.]+|nan|-?inf) \|")
    # nosp_eval's eta-conditioning table ("all views" row, whole report): columns are
    # views | mean eta | min eta | pooled eta (model) | pooled eta (best const) |
    # C/C_SAH (model) | C/C_SAH (best const).
    cond = re.search(r"\| all views \| (\d+) \| (\S+) \| (\S+) \| (\S+) \| (\S+) \| (\S+) \| (\S+) \|", t)
    g = cond.groups() if cond else ("nan",) * 7
    # Headroom distribution of the scored population (a): median / P10 in %, and how many
    # views have headroom >= 1 % (the rest are the near-tie views the eta gate is blind to).
    headroom_n = _md_float(t, r"\| views \| (\d+) \|")
    below = re.search(r"\| count with headroom >= 1% \| (\d+) / (\d+) \|", t)
    at_least = _num(below.group(1)) if below else float("nan")
    below_count = (_num(below.group(2)) - at_least) if below else float("nan")

    return {
        "eta_pooled": pooled,
        "cost_ratio": cost,
        "eta_a": pooled if not math.isnan(pooled) else mean_a,
        "eta_b": median_b if not math.isnan(median_b) else _md_float(b, mean_eta_pat),
        "median_b": median_b,
        "p10_b": p10_b,
        "model": cost if not math.isnan(cost) else _md_float(t, r"\*\*model predictions\*\* \| \*\*([\d.]+)\*\*"),
        "const": _md_float(t, r"best constant cell \([^)]*\) \| ([\d.]+)"),
        "oracle": _md_float(t, r"oracle \(per-view best cell\) \| ([\d.]+)"),
        # pooled aggregates (see above); "const"/"oracle" stay as the per-view means of the report
        "oracle_pooled": oracle_pooled,
        "const_pooled": _num(g[6]),
        "eta_pooled_const": _num(g[4]),
        "mean_eta": mean_a,
        "headroom_n": headroom_n,
        "headroom_median": _md_float(t, r"\| median \| (-?[\d.]+|nan|-?inf) \|"),
        "headroom_p10": _md_float(t, r"\| P10 \| (-?[\d.]+|nan|-?inf) \|"),
        "below_1pct_count": below_count,
        "below_1pct_frac": (below_count / headroom_n) if headroom_n and not math.isnan(below_count) else float("nan"),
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
    # Report-only formatter: mean / spread over the FINITE values, with the count of
    # non-finite ones named. A prediction on a rejected (+inf) candidate gives
    # eta = -inf; statistics.pstdev raised on it and turned an honest FAIL into an
    # ERROR (2026-10-17, idea 01 quick). The gate decides on the raw values, not this text.
    vals = [float(v) for v in values if math.isfinite(float(v))]
    dropped = len(values) - len(vals)
    note = f" ({dropped} non-finite)" if dropped else ""
    if not vals:
        return f"n/a{note}"
    return f"{mean(vals):.4f} ± {pstdev(vals):.4f}{note}"


def _count(x: float) -> str:
    return "n/a" if math.isnan(x) else f"{int(x)}"


def _below_text(r: Dict[str, float]) -> str:
    n, k = r["headroom_n"], r["below_1pct_count"]
    if math.isnan(n) or math.isnan(k) or n <= 0:
        return "n/a"
    return f"{int(k)} / {int(n)} ({100.0 * k / n:.1f} %)"


def m2_gate_spec(required_eta: float, splits: List[str], full_seeds: int) -> GateSpec:
    """The M2 gate as a GateSpec: every seed x split must pass nosp_eval's own gate
    (exit 0 = population (a) mean eta >= required_eta, computed in C++)."""
    return GateSpec(
        quantifier="every", unit="seed x split",
        criteria=(Criterion("nosp_eval_pass", ">=", 1),),
        quantifier_phrase="on every seed x split",
        min_units=full_seeds * len(splits), model_scored=True,
        baseline=f"SAH (eta = 0) and the per-view oracle (eta = 1); required mean eta {required_eta}",
        min_seeds_full=full_seeds)


def m2_summary(required_eta: float, splits: List[str], spec: GateSpec,
               name: str = "summary") -> Stage:
    """Write reports/m2_gate_summary.md and decide through `spec` (GateSpec)."""
    def fn(ctx: Context):
        rs = ctx.out["eval_results"]
        result = spec.evaluate(
            [{"unit": f"{r['split']}/{r['seed']}", "nosp_eval_pass": bool(r["passed"])} for r in rs],
            expected=len(ctx.p["seeds"]) * len(splits))
        lines = [f"# {ctx.idea.name} — M2 gate summary ({ctx.mode} run)", "",
                 f"dataset: `{ctx.out['dataset']}`  ", f"seeds: {ctx.p['seeds']}  ",
                 f"gate: {spec.describe()} (nosp_eval exit 0 = population (a) etaPooled "
                 f">= {required_eta} and costRatio < 1.0)", "",
                 f"**Verdict: {result.verdict} — {result.passed}/{result.total} runs pass**", "",
                 "Every cost column is a pooled aggregate (sum C / sum C_SAH) over the same views, "
                 "so the model, the oracle and the best constant are comparable row by row. "
                 "medianEta / p10Eta are per-view statistics of population (b).", "",
                 "| split | seed | etaPooled (GATE) | costRatio (GATE, pooled model) | oracle costRatio (pooled) | "
                 "best const costRatio (pooled) | medianEta (b) | p10Eta (b) | pass |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---|"]
        lines += [f"| {r['split']} | {r['seed']} | {r['eta_pooled']:.4f} | {r['cost_ratio']:.5f} | "
                  f"{r['oracle_pooled']:.5f} | {r['const_pooled']:.5f} | "
                  f"{r['median_b']:.4f} | {r['p10_b']:.4f} | "
                  f"{'yes' if r['passed'] else 'no'} |" for r in rs]
        lines.append("")
        # eta conditioning (backlog eta-gate-conditioning): report-only, decides nothing.
        lines += ["## eta conditioning (report-only, decides nothing)", "",
                  "Mean eta is per view and divides by each view's oracle headroom, so views with "
                  "near-zero headroom dominate it; the gate reads pooled eta. The headroom columns "
                  "describe population (a), the scored views; the cost columns are pooled.", "",
                  "| split | seed | views | headroom median (%) | headroom P10 (%) | "
                  "views with headroom < 1 % | meanEta (per view) | etaPooled (GATE) | "
                  "C/C_SAH model (pooled) | C/C_SAH best const (pooled) |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        lines += [f"| {r['split']} | {r['seed']} | {_count(r['headroom_n'])} | "
                  f"{r['headroom_median']:.4f} | {r['headroom_p10']:.4f} | {_below_text(r)} | "
                  f"{r['mean_eta']:.4f} | {r['eta_pooled']:.4f} | {r['cost_ratio']:.5f} | "
                  f"{r['const_pooled']:.5f} |" for r in rs]
        lines.append("")
        for split in splits:
            sr = [r for r in rs if r["split"] == split]
            lines.append(f"- **{split}** (conditioning): headroom median {_fmt([r['headroom_median'] for r in sr])} %, "
                         f"P10 {_fmt([r['headroom_p10'] for r in sr])} %, "
                         f"views < 1 % {_fmt([100.0 * r['below_1pct_frac'] for r in sr])} %, "
                         f"meanEta {_fmt([r['mean_eta'] for r in sr])}, "
                         f"etaPooled {_fmt([r['eta_pooled'] for r in sr])}, "
                         f"C/C_SAH model {_fmt([r['cost_ratio'] for r in sr])} vs best const "
                         f"{_fmt([r['const_pooled'] for r in sr])}")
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
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix())
    return Stage(name, fn, "m2_gate_summary.md + PASS/FAIL decision (GateSpec)")


# -- generic ---------------------------------------------------------------------

def repo_script(name: str, script: str, args: Callable[[Context], List], *,
                report: Optional[str] = None, doc: str = "",
                ok_codes: Sequence[int] = (0,)) -> Stage:
    """Run a script that lives in the SHARED training pipeline (`tools/training/`),
    not in the idea folder. Same contract as `run_script`, but `script` is
    resolved against `flow_common.TRAINING`, and `ok_codes` can admit a
    non-zero exit that carries a decision (e.g. an eval script exiting 1 for a
    measured gate FAIL) without aborting the flow with ERROR."""
    def fn(ctx: Context):
        proc = fc.run([fc.PY, fc.TRAINING / script, *args(ctx)],
                      log=ctx.stage_dir / f"{name}.log", ok_codes=tuple(ok_codes))
        (ctx.stage_dir / f"{name}_stdout.txt").write_text(proc.stdout or "", encoding="utf-8")
        if report:
            (ctx.stage_dir / report).write_text(f"# {name}\n\n```\n{proc.stdout}```\n",
                                                encoding="utf-8")
        return {f"{name}_report": str(ctx.stage_dir / report) if report else None,
                f"{name}_exit": int(proc.returncode)}
    return Stage(name, fn, doc or f"python tools/training/{script}")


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


# -- measured model evaluation (plan_playground_fake_data_purge.md Stage 1 Item 7) --

def require_binary(name: str, owner: str) -> Path:
    """build/bin/<name>, or INCOMPLETE naming the backlog entry that builds it.
    A tool that does not exist yet is an unfinished step (rule 8), never an ERROR
    and never a reason to compute the number some other way (rule 9)."""
    path = fc.BIN / name
    if not path.is_file():
        raise Incomplete(f"{name} is not built (owner: {owner}); the flow cannot measure "
                         f"this step without it")
    return path


def onnx_predictions(mode: str, splits: List[str],
                     encode: Callable[[Context, str, Dict], tuple],
                     decode: Callable, name: str = "predict") -> Stage:
    """Run every exported ONNX (ctx.out["onnx_exports"][split] = [{"onnx", "seed"}, ...])
    on its split's held-out views and write CSV v1 (predict_onnx.py).

    `encode(ctx, split, export) -> (inputs: {name: array}, view_ids)` builds the
    held-out inputs; `decode(outputs, view_ids) -> rows` maps the graph outputs to
    contract rows. Both are the idea's; the running and fingerprinting are shared."""
    def fn(ctx: Context):
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            raise Incomplete("onnxruntime is not installed in the flow interpreter; the deployed "
                             "model cannot be run (rule 9: no stand-in predictions)")
        import predict_onnx as po
        exports = ctx.out.get("onnx_exports")
        if not exports:
            raise Incomplete("no exported ONNX models (ctx.out['onnx_exports']); nothing to run")
        by_split: Dict[str, Dict[str, str]] = {}
        provenance = []
        for split in splits:
            for export in exports.get(split, []):
                inputs, view_ids = encode(ctx, split, export)
                out = ctx.stage_dir / f"pred_{split}_seed{export['seed']}.csv"
                prov = po.predict(Path(export["onnx"]), inputs, view_ids, decode, mode=mode,
                                  out=out, eval_dataset=Path(ctx.out["dataset"]))
                by_split.setdefault(split, {})[str(export["seed"])] = prov.csv
                provenance.append(prov.__dict__)
        if not provenance:
            raise Incomplete(f"no exported ONNX for splits {splits}")
        return {"predictions": by_split, "prediction_provenance": provenance}
    return Stage(name, fn, f"run the exported ONNX on held-out views -> CSV v1 ({mode})")


def measured_eval(required_eta: float, label_key: str, name: str = "eval") -> Stage:
    """Score every predictions CSV with nosp_pred_eval (rebuild + trace of the model's
    own predictions). Rows carry the tool's JSON plus `nosp_pred_eval_pass`; the
    deciding stage turns them into a verdict through its GateSpec."""
    def fn(ctx: Context):
        exe = require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
        rows = []
        for split, by_seed in ctx.out["predictions"].items():
            for seed, csv in by_seed.items():
                prefix = ctx.stage_dir / f"seed{seed}_{split}"
                cmd = [exe, "--labels", ctx.out[label_key], "--predictions", csv, "--out", prefix,
                       "--required-eta", str(required_eta), "--split-name", f"{split} seed={seed}"]
                if ctx.out.get("mesh"):
                    cmd += ["--mesh", ctx.out["mesh"]]
                if ctx.out.get("hier"):  # tree mode: the label trees of the same views
                    cmd += ["--hier", ctx.out["hier"]]
                proc = fc.run(cmd, log=ctx.stage_dir / f"eval_seed{seed}_{split}.log", ok_codes=(0, 1, 3))
                if proc.returncode == 3:
                    tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
                    raise Incomplete(f"nosp_pred_eval could not score {split} seed {seed}: {tail}")
                report = Path(str(prefix) + ".json")
                if not report.is_file():
                    raise fc.StepFailed(f"nosp_pred_eval wrote no {report.name}; nothing to decide on")
                data = json.loads(report.read_text(encoding="utf-8"))
                rows.append({**data, "unit": f"{split}/{seed}", "split": split, "seed": int(seed),
                             "nosp_pred_eval_pass": proc.returncode == 0,
                             "views_csv": str(prefix) + "_views.csv"})
        return {"eval_results": rows}
    return Stage(name, fn, f"nosp_pred_eval: measured scoring of the model's own predictions "
                           f"(required eta {required_eta})")


# -- partitioner gradient (ideas 10-13) ------------------------------------------

GRADIENT_BIN = "nosp_partitioner_gradient.exe"

# Long options the collection call uses. They are reconciled against the tool's
# --help before the run starts, so interface drift fails with the flag named
# instead of the tool's "unknown argument" message.
GRADIENT_COLLECT_FLAGS = ("--variant", "--workload", "--out", "--radius-scales", "--directions",
                          "--rays", "--look-offsets", "--look-azimuths", "--seed", "--smoke")

# A tool may document a "nothing to learn" exit code (the playground convention,
# e.g. nosp_headroom_audit exits 5). It is admitted as a non-crash exit and the flow
# turns it into a FAIL verdict instead of an ERROR.
_NOTHING_TO_LEARN_PHRASE = r"nothing to learn"
_NOTHING_TO_LEARN_WINDOW = 200


def nothing_to_learn_codes(text: str) -> set:
    """Exit codes `text` documents for a "nothing to learn" result.

    Both orderings are accepted - "Exit codes: 0 ok, 5 nothing to learn" and
    "nothing to learn: exit code 5" - and the number is only read when an "exit"
    mention is nearby, so a success code on the same line is never mistaken for it.
    """
    codes = set()
    for phrase in re.finditer(_NOTHING_TO_LEARN_PHRASE, text, re.IGNORECASE):
        window = text[max(0, phrase.start() - _NOTHING_TO_LEARN_WINDOW):phrase.start()]
        numbers = re.findall(r"\b(\d{1,3})\b", window)
        if numbers and re.search(r"exit", window, re.IGNORECASE):
            codes.add(int(numbers[-1]))
            continue
        tail = text[phrase.end():phrase.end() + 100]
        after = re.search(r"exit\w*\s*(?:code)?\s*[:=]?\s*(\d{1,3})", tail, re.IGNORECASE)
        if after:
            codes.add(int(after.group(1)))
    return codes


def gradient_preflight(ctx: Context, name: str, flags: Sequence[str] = GRADIENT_COLLECT_FLAGS,
                       exe: Optional[Path] = None) -> set:
    """Check the partitioner-gradient tool before it is driven.

    1. A missing binary is a loud `StepFailed` naming the binary and the command.
    2. `--help` is captured into `<stage_dir>/<name>_help.txt` and every long option
       in `flags` must appear there; a flag the tool does not document is a
       `StepFailed` that lists the flags it does document.
    3. Returns the exit codes `--help` documents for a "nothing to learn" result
       (empty set when the tool documents none), so a flow can admit that code in
       `ok_codes` and decide FAIL rather than aborting with ERROR.
    """
    exe = Path(exe) if exe is not None else fc.BIN / GRADIENT_BIN
    if not exe.is_file():
        raise fc.StepFailed(
            f"{name}: the tool binary is missing: {exe} (expected after a Release build of "
            f"nosp_partitioner_gradient). The flow tried to drive: {exe} {' '.join(flags)}")
    help_log = ctx.stage_dir / f"{name}_help.txt"
    try:
        proc = fc.run([exe, "--help"], log=help_log, ok_codes=(0, 1, 2))
    except fc.StepFailed as exc:
        print(f"  [warning] {exe.name} --help failed ({exc}); flag reconciliation skipped",
              flush=True)
        return set()
    text = (proc.stdout or "") + (proc.stderr or "")
    if not text.strip():
        print(f"  [warning] {exe.name} --help printed nothing; flag reconciliation skipped",
              flush=True)
        return set()
    missing = [f for f in flags if f not in text]
    if missing:
        documented = sorted(set(re.findall(r"--[a-z0-9][a-z0-9-]*", text)))
        raise fc.StepFailed(
            f"{name}: {exe.name} --help does not document {missing}; this flow programs against "
            f"the documented interface. Help text: {help_log}. Documented options: {documented}")
    codes = nothing_to_learn_codes(text)
    if codes:
        print(f"  {exe.name} --help documents 'nothing to learn' exit code(s) {sorted(codes)}",
              flush=True)
    return codes


def partitioner_gradient(variant: str, workload: str, name: str = "collect") -> Stage:
    """Run `nosp_partitioner_gradient` in collection mode for one (variant, workload).

    Sibling ideas 11 (mesh-chunks) and 12 (frustum-cells) reuse this unchanged: the
    variant string is the only thing that differs, nothing here is whole-view specific.

    Params (ctx.p): radius_scales ("0.4,0.6,1,2,4,8"), directions, rays, look_offsets
    ("0" or "0,5,10"), look_azimuths, seed, smoke (True adds --smoke).

    Outputs: `dataset` and `<name>_dir` (the collection directory holding
    manifest.json, bucket_table.json, cells.csv, costs.csv and the .nospgrad
    payload), `<name>_nothing_to_learn` (the tool used its documented "nothing to
    learn" exit code) and `<name>_exit`.

    `dataset` is set so verdict.json records the collection directory; a flow that
    collects several variants reads the per-stage `<name>_dir` key instead and can
    override `dataset` in the stage that decides.
    """
    def fn(ctx: Context):
        p = ctx.p
        smoke = bool(p.get("smoke"))
        flags = list(GRADIENT_COLLECT_FLAGS)
        if not smoke:
            flags.remove("--smoke")
        exe = fc.BIN / GRADIENT_BIN
        ok_codes = gradient_preflight(ctx, name, flags, exe)
        slug = re.sub(r"[^A-Za-z0-9._-]+", "-", f"{variant}_{workload}")
        out = ctx.stage_dir / slug
        cmd: List = [exe, "--variant", variant, "--workload", workload, "--out", out]
        for flag, key in (("--radius-scales", "radius_scales"), ("--directions", "directions"),
                          ("--rays", "rays"), ("--look-offsets", "look_offsets"),
                          ("--look-azimuths", "look_azimuths"), ("--seed", "seed")):
            if p.get(key) is not None:
                cmd += [flag, str(p[key])]
        if smoke:
            cmd.append("--smoke")
        proc = fc.run(cmd, log=ctx.stage_dir / f"{name}.log",
                      ok_codes=tuple(sorted({0, *ok_codes})))
        nothing_to_learn = proc.returncode in ok_codes
        expected = ("manifest.json", "bucket_table.json", "cells.csv", "costs.csv")
        missing = [f for f in expected if not (out / f).is_file()]
        if missing:
            raise fc.StepFailed(
                f"{name}: {exe.name} exited {proc.returncode} but {out} is missing {missing}; "
                f"command: {' '.join(str(c) for c in cmd)}")
        return {"dataset": str(out), f"{name}_dir": str(out),
                f"{name}_nothing_to_learn": nothing_to_learn,
                f"{name}_exit": int(proc.returncode)}
    return Stage(name, fn, f"nosp_partitioner_gradient --variant {variant} --workload {workload}")
