"""
Idea 01 — axis-split Model 1, full flow A to Z.

  1. dataset    multi-distance bunny dataset (nosp_datagen, 6 shells)
  2. audit      nosp_headroom_audit --group-by-radius
  3. train      Model 1, N seeds x {interleaved, cap_holdout}
  4. export     held-out predictions per seed (export_predictions.py)
  5. eval       nosp_eval per seed x split (the M2 gate, required eta >= 0.85)
  6. summary    reports/m2_gate_summary.md (mean +- std, baselines, verdict)
  7. diagnostics (optional) kNN baseline + direction/log-distance encoding run

Everything this flow writes lands inside this idea folder:
data/ (dataset), runs/ (checkpoints, predictions, logs), reports/ (results).

Usage (via run_all.bat, which forwards its arguments):
  run_all.bat                     full run (~1 h: dataset ~16 min, 6 trainings)
  run_all.bat --quick             smoke run on a tiny dataset (~2-3 min)
  run_all.bat --dataset PATH      reuse an existing .nospds instead of generating
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from statistics import mean, pstdev

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import flow_common as fc  # noqa: E402

SPLITS = (("interleaved", "model1_generalizer.yaml"),
          ("cap_holdout", "model1_cost_aware.yaml"))
REQUIRED_ETA = 0.85


def parse_args():
    p = argparse.ArgumentParser(description="Idea 01: axis-split Model 1, full flow")
    p.add_argument("--quick", action="store_true", help="tiny dataset, 2 seeds, 3 epochs")
    p.add_argument("--dataset", type=Path, default=None, help="use this .nospds instead of generating one")
    p.add_argument("--seeds", default=None, help="comma-separated seeds (default 1337,2024,7)")
    p.add_argument("--epochs", type=int, default=None, help="override the configs' max epochs")
    p.add_argument("--skip-diagnostics", action="store_true", help="skip step 7")
    return p.parse_args()


def train(split: str, config: str, dataset: Path, seeds: str, epochs, runs: Path) -> list:
    cmd = [fc.PY, fc.TRAINING / "model1_generalizer.py", "--config", IDEA / "configs" / config,
           "--dataset", dataset, "--seeds", seeds, "--strategy", split, "--out-dir", runs / split]
    if epochs:
        cmd += ["--epochs", str(epochs)]
    proc = fc.run(cmd, cwd=fc.TRAINING, log=runs / "logs" / f"train_{split}.log")
    run_dirs = re.findall(r"\[model1\] run dir: (.+)", proc.stdout)
    if len(run_dirs) != len(seeds.split(",")):
        raise fc.StepFailed(f"expected {len(seeds.split(','))} run dirs for {split}, found {len(run_dirs)}")
    return [Path(d.strip()) for d in run_dirs]


def md_value(text: str, pattern: str):
    m = re.search(pattern, text)
    return float(m.group(1)) if m else float("nan")


def parse_eval(report: Path) -> dict:
    t = report.read_text(encoding="utf-8")
    a, b = t.split("## Population (b)")[0], t.split("## Population (b)")[-1]
    return {
        "eta_a": md_value(a.split("## Population (a)")[-1], r"\| meanEta \| (-?[\d.]+|nan|-?inf) \|"),
        "eta_b": md_value(b, r"\| meanEta \| (-?[\d.]+|nan|-?inf) \|"),
        "model": md_value(t, r"\*\*model predictions\*\* \| \*\*([\d.]+)\*\*"),
        "const": md_value(t, r"best constant cell \([^)]*\) \| ([\d.]+)"),
        "oracle": md_value(t, r"oracle \(per-view best cell\) \| ([\d.]+)"),
    }


def fmt(values):
    vals = [v for v in values if v == v]
    return f"{mean(vals):.4f} ± {pstdev(vals):.4f}" if vals else "n/a"


def main() -> int:
    a = parse_args()
    data, runs, reports = IDEA / "data", IDEA / "runs", IDEA / "reports"
    for d in (data, runs, reports):
        d.mkdir(parents=True, exist_ok=True)
    seeds = a.seeds or ("1337,2024" if a.quick else "1337,2024,7")
    epochs = a.epochs or (3 if a.quick else None)
    seed_list = [int(s) for s in seeds.split(",")]

    fc.banner("1/7 dataset")
    dataset = fc.ensure_dataset(
        data / ("bunny_multidist_quick.nospds" if a.quick else "bunny_multidist.nospds"),
        views=40 if a.quick else 1000, radius_scales="0.4,0.6,1,2,4,8",
        rays=16 if a.quick else 64, seed=1337, existing=a.dataset, log_dir=runs / "logs")

    fc.banner("2/7 headroom audit")
    fc.run([fc.BIN / "nosp_headroom_audit.exe", "--dataset", dataset,
            "--out", reports / "headroom_audit", "--group-by-radius"],
           log=runs / "logs" / "audit.log", ok_codes=(0, 5))  # 5 = NOTHING TO LEARN, still a result

    fc.banner("3/7 train")
    run_dirs = {split: train(split, cfg, dataset, seeds, epochs, runs) for split, cfg in SPLITS}

    fc.banner("4/7 export predictions")
    preds = {}
    for i, seed in enumerate(seed_list):
        out = runs / "predictions" / f"seed{seed}"
        fc.run([fc.PY, fc.TRAINING / "export_predictions.py", "--dataset", dataset,
                "--run-interleaved", run_dirs["interleaved"][i], "--run-cap", run_dirs["cap_holdout"][i],
                "--config", IDEA / "configs" / "model1_generalizer.yaml", "--outdir", out],
               cwd=fc.TRAINING, log=runs / "logs" / f"export_seed{seed}.log")
        preds[seed] = out

    fc.banner("5/7 nosp_eval (M2 gate)")
    results = []
    for seed in seed_list:
        for split, _ in SPLITS:
            report = reports / "eval" / f"seed{seed}_{split}.md"
            report.parent.mkdir(parents=True, exist_ok=True)
            proc = fc.run([fc.BIN / "nosp_eval.exe", "--dataset", dataset,
                           "--predictions", preds[seed] / f"m2_predictions_{split}.csv",
                           "--out", report, "--split-name", f"{split} seed={seed}",
                           "--required-eta", str(REQUIRED_ETA)],
                          log=runs / "logs" / f"eval_seed{seed}_{split}.log", ok_codes=(0, 1))
            row = parse_eval(report)
            row.update(seed=seed, split=split, passed=proc.returncode == 0)
            results.append(row)

    fc.banner("6/7 summary")
    passed = sum(r["passed"] for r in results)
    lines = [f"# Idea 01 — M2 gate summary ({'QUICK smoke run' if a.quick else 'full run'})", "",
             f"dataset: `{dataset}`  ", f"seeds: {seeds}  ", f"required eta: {REQUIRED_ETA}", "",
             f"**Verdict: {'PASS' if passed == len(results) else 'FAIL'} — {passed}/{len(results)} runs pass**", "",
             "| split | seed | meanEta (a) | meanEta (b, headroom>=1%) | model C/C_SAH | best const | oracle | pass |",
             "|---|---:|---:|---:|---:|---:|---:|---|"]
    for r in results:
        lines.append(f"| {r['split']} | {r['seed']} | {r['eta_a']:.4f} | {r['eta_b']:.4f} | "
                     f"{r['model']:.5f} | {r['const']:.5f} | {r['oracle']:.5f} | {'yes' if r['passed'] else 'no'} |")
    lines.append("")
    for split, _ in SPLITS:
        rs = [r for r in results if r["split"] == split]
        lines.append(f"- **{split}**: meanEta(a) {fmt([r['eta_a'] for r in rs])}, "
                     f"meanEta(b) {fmt([r['eta_b'] for r in rs])}, "
                     f"model C/C_SAH {fmt([r['model'] for r in rs])}")
    lines += ["", "Per-run reports: `reports/eval/`. Headroom audit: `reports/headroom_audit.md`.", ""]
    (reports / "m2_gate_summary.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))

    if not a.skip_diagnostics:
        fc.banner("7/7 diagnostics")
        fc.run([fc.PY, IDEA / "scripts" / "knn_baseline.py", "--dataset", dataset,
                "--out", reports / "knn_baseline.md"], log=runs / "logs" / "knn.log")
        cmd = [fc.PY, IDEA / "scripts" / "experiment_direction_encoding.py", "--dataset", dataset,
               "--seeds", seeds, "--strategy", "interleaved"]
        if epochs:
            cmd += ["--epochs", str(epochs)]
        proc = fc.run(cmd, log=runs / "logs" / "direction_encoding.log")
        (reports / "direction_encoding.md").write_text(
            "# Direction + log-distance + rot6d encoding (hard CE)\n\n```\n" + proc.stdout + "```\n",
            encoding="utf-8")

    print(f"\nFLOW COMPLETE. Results: {reports}")
    metrics = {}
    for split, _ in SPLITS:
        rs = [r for r in results if r["split"] == split]
        metrics[f"meanEta_{split}"] = round(mean([r["eta_a"] for r in rs]), 4)
        metrics[f"modelC_over_CSAH_{split}"] = round(mean([r["model"] for r in rs]), 5)
    return fc.write_verdict(
        IDEA, "PASS" if passed == len(results) else "FAIL", gate=GATE,
        passed=passed, total=len(results), key_metrics=metrics,
        mode="quick" if a.quick else "full", dataset=dataset,
        report="reports/m2_gate_summary.md",
        detail=f"seeds {seeds}; every seed x split must clear eta >= {REQUIRED_ETA}")


GATE = f"M2: mean eta >= {REQUIRED_ETA} (nosp_eval) on every seed x split"

if __name__ == "__main__":
    fc.run_main(IDEA, GATE, main)
