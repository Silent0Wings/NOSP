#!/usr/bin/env python3
"""
Hyperparameter tuning for the recursive node-wise predictor (backlog `hparam-tuning`,
idea 09 row of playground-hparam-tuning).

    tools\\training\\.venv\\Scripts\\python.exe tools/training/tune_recursive_predictor.py ^
        --hier playground/_output/09_recursive_node_wise_predictor/full/02_hier-datagen/trees.hier ^
        --out-dir .ignore/benchmark_results/recursive_hparam_tuning

A separate tool: it reads idea 09's .hier file and imports its trainer's helpers, and it
changes nothing of idea 09's flow, its gate or its verdict.

Selection rule, fixed here before any result:
  * The gate's held-out views are train_recursive_predictor.split_views' holdout. They are
    excluded from trial training and from selection.
  * --select-views views are carved from the remaining training views with their own seed.
    Each trial trains on the rest, with --trial-seed.
  * Each trial is scored by pooled model / heuristic depth-2 cost on the carved views,
    measured by nosp_recursive_eval, the same form as idea 09's gate metric. Lower wins. A
    candidate replaces the default only if it is at least --min-gain better, so noise
    between equal trials keeps the default. Rows of other views are dropped before scoring,
    and a selection row on a gate view raises an error.
  * After the winner is locked, the winner and the default are retrained on all training
    views over --report-seeds, and measured on the carved and the gate views. The gate-view
    numbers are REPORTED ONLY: they choose nothing, and this tool emits no idea verdict.

--quick is a 2-point space at 2 epochs: wiring only, never a result. --budget-s stops the
run once the estimate for the whole plan exceeds it (exit 5), so a long run is not started
unannounced. Finished trials are kept in trials.json and reused when the inputs match.

Exit 0 on success, 2 on bad usage, 3 on a missing input, 5 over budget.
"""
from __future__ import annotations

import argparse
import itertools
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

TRAINING_DIR = Path(__file__).resolve().parent
REPO_ROOT = TRAINING_DIR.parents[1]
if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(TRAINING_DIR))

from eval_recursive_predictor import (DEFAULT_MESH, EVAL_BINARY, MissingInputError,  # noqa: E402
                                      row_from_record, run_evaluator)
from nosp_hier_features import build_dataset_samples  # noqa: E402
from nosp_hier_schema import HierDatasetError, load_hier_dataset  # noqa: E402
from nosp_train.models_recursive import (DEFAULT_LEVELS, DEFAULT_MAX_NODES,  # noqa: E402
                                        RecursiveNodeModel, export_onnx)
from train_recursive_predictor import (_to_tensors, compute_loss, sha256_of,  # noqa: E402
                                       split_views)

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_MISSING_INPUT = 3
EXIT_OVER_BUDGET = 5

#: Seed of the carve. Not idea 09's SPLIT_SEED, and not a CLI flag: one carve per run.
CARVE_SEED = 20261104
#: Idea 09's full-run values (playground/09_*/scripts/run_flow.py and the trainer default).
DEFAULT_TRIAL = {"lr": 1e-3, "epochs": 60}
#: The full space, declared before results: learning rate x epochs.
FULL_SPACE = {"lr": (3e-4, 1e-3, 3e-3), "epochs": (60, 120)}
QUICK_SPACE = {"lr": (1e-3, 3e-3), "epochs": (2,)}
BASELINE_LEVELS = 1
#: Idea 09 trains and exports the trainer's default depth, and measures its gate at depth 2.
EVAL_LEVELS = 2


class SelectionLeak(RuntimeError):
    """A gate view reached the selection step."""


def carve_selection_views(train_views: Sequence[int], count: int) -> Tuple[List[int], List[int]]:
    """Splits training views into (fit views, selection views), both sorted."""
    if not 1 <= count < len(train_views):
        raise ValueError(f"--select-views {count} must leave training views (have {len(train_views)})")
    order = np.random.default_rng(CARVE_SEED).permutation(len(train_views))
    pick = {int(i) for i in order[:count]}
    fit = sorted(int(v) for i, v in enumerate(train_views) if i not in pick)
    select = sorted(int(v) for i, v in enumerate(train_views) if i in pick)
    return fit, select


def enumerate_space(space: Mapping[str, Sequence]) -> List[Dict]:
    keys = sorted(space)
    return [dict(zip(keys, values)) for values in itertools.product(*(space[k] for k in keys))]


def pooled_ratio(rows: Sequence[Mapping], allowed: Sequence[int], gate_views: Sequence[int]) -> float:
    """Pooled model / heuristic cost over the `allowed` views. Other rows are dropped."""
    allowed_set = set(allowed)
    gate_set = set(gate_views)
    if allowed_set & gate_set:
        raise SelectionLeak(f"selection views overlap the gate views: {sorted(allowed_set & gate_set)[:5]}")
    kept = [r for r in rows if int(r["view"]) in allowed_set]
    if {int(r["view"]) for r in kept} != allowed_set:
        raise MissingInputError("the evaluator did not report every selection view")
    return sum(float(r["cost_levels"]) for r in kept) / sum(float(r["cost_heuristic"]) for r in kept)


def report_ratio(rows: Sequence[Mapping], views: Sequence[int]) -> float:
    """Pooled model / heuristic cost for reporting; no selection reads this."""
    wanted = set(views)
    kept = [r for r in rows if int(r["view"]) in wanted]
    if {int(r["view"]) for r in kept} != wanted:
        raise MissingInputError("the evaluator did not report every requested view")
    return sum(float(r["cost_levels"]) for r in kept) / sum(float(r["cost_heuristic"]) for r in kept)


def select_winner(trials: Sequence[Mapping], default: Mapping, min_gain: float) -> Dict:
    """Lowest selection ratio; the default stays unless beaten by at least min_gain."""
    base = next(t for t in trials if all(t["params"][k] == default[k] for k in default))
    best = min(trials, key=lambda t: (t["select_ratio"], t["params"]["epochs"], t["params"]["lr"]))
    if base["select_ratio"] - best["select_ratio"] >= min_gain:
        return dict(best["params"])
    return dict(base["params"])


def train_model(batches: Sequence[Dict], params: Mapping, seed: int, levels: int) -> "RecursiveNodeModel":
    """The same loop as train_recursive_predictor.run_seed, with the trial's lr and epochs."""
    import torch

    torch.manual_seed(int(seed))
    np.random.seed(int(seed) % (1 << 32))
    model = RecursiveNodeModel()
    optimizer = torch.optim.Adam(model.parameters(), lr=float(params["lr"]))
    model.train()
    for _ in range(int(params["epochs"])):
        optimizer.zero_grad(set_to_none=True)
        total, parts = compute_loss(model, batches, levels)
        if parts["nodes"]:
            total.backward()
            optimizer.step()
    model.eval()
    return model


def measure(run_dir: Path, model, args, hier: Path) -> List[Dict]:
    export_onnx(model, run_dir / "model.onnx", levels=int(args.levels), max_nodes=int(DEFAULT_MAX_NODES))
    records, _latency, _stderr = run_evaluator(
        run_dir, hier, args.mesh, int(args.eval_levels), BASELINE_LEVELS, latency_repeats=1,
        rays=int(args.rays), eval_binary=args.eval_binary)
    return [row_from_record(r, int(args.eval_levels), BASELINE_LEVELS) for r in records]


def render_report(summary: Mapping) -> str:
    lines = [
        "# Recursive predictor hyperparameter tuning",
        "",
        f"Tool: `tools/training/tune_recursive_predictor.py`. Input `{summary['hier']}`, sha256 `{summary['hier_sha256']}`.",
        "Status: " + ("QUICK, wiring only, not a result." if summary["quick"] else
                      "measured; not an idea verdict. Idea 09's own flow, gate and verdict are unchanged."),
        "",
        f"Views: {summary['views']['fit']} fit, {summary['views']['select']} selection (carved from training, seed "
        f"{CARVE_SEED}), {summary['views']['gate']} gate views, excluded from trial training and from selection. "
        f"Trees measured at depth {summary['eval_levels']}. "
        f"Selection metric: pooled model / heuristic depth-2 cost on the selection views, trial seed "
        f"{summary['trial_seed']}. A trial replaces the default only with a gain of at least {summary['min_gain']}.",
        "",
        "## Trials",
        "",
        "| lr | epochs | selection ratio | |",
        "|---|---|---|---|",
    ]
    for t in summary["trials"]:
        p = t["params"]
        tags = []
        if p == summary["default"]:
            tags.append("default")
        if p == summary["winner"]:
            tags.append("winner")
        lines.append(f"| {p['lr']} | {p['epochs']} | {t['select_ratio']:.5f} | {', '.join(tags)} |")
    lines += [
        "",
        "## Default vs winner over the report seeds",
        "",
        "Trained on all training views, then measured. Gate-view numbers are reported only and chose nothing. "
        "The carved views are part of training here, so that column is a training-set figure, not held out.",
        "",
        "| arm | lr | epochs | carved views (in training), mean (std) | gate views, mean (std) | gate views per seed |",
        "|---|---|---|---|---|---|",
    ]
    for arm in summary["report"]:
        p = arm["params"]
        sel = [s["select_ratio"] for s in arm["seeds"]]
        gate = [s["gate_ratio"] for s in arm["seeds"]]
        spread = lambda v: f"{statistics.fmean(v):.5f} ({statistics.stdev(v) if len(v) > 1 else 0.0:.5f})"
        per = ", ".join(f"{s['seed']}: {s['gate_ratio']:.5f}" for s in arm["seeds"])
        lines.append(f"| {arm['name']} | {p['lr']} | {p['epochs']} | {spread(sel)} | {spread(gate)} | {per} |")
    if summary["reference_runs"]:
        checks = [s for arm in summary["report"] for s in arm["seeds"] if "reproduces_reference" in s]
        same = sum(1 for s in checks if s["reproduces_reference"])
        lines += ["", f"Reproduction check: {same} of {len(checks)} default-arm models are byte-identical to "
                      f"`{summary['reference_runs']}`."]
    lines += ["", f"Wall time {summary['wall_s']:.0f} s.", ""]
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Tune the recursive node-wise predictor on carved views")
    p.add_argument("--hier", type=Path, required=True)
    p.add_argument("--mesh", type=Path, default=DEFAULT_MESH)
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--views-holdout", type=int, default=60, help="the gate's held-out view count (idea 09: 60)")
    p.add_argument("--select-views", type=int, default=36)
    p.add_argument("--trial-seed", type=int, default=1337)
    p.add_argument("--report-seeds", default="1337,7,42")
    p.add_argument("--min-gain", type=float, default=0.002)
    p.add_argument("--rays", type=int, default=64)
    p.add_argument("--levels", type=int, default=DEFAULT_LEVELS, help="training and export depth")
    p.add_argument("--eval-levels", type=int, default=EVAL_LEVELS, help="measured tree depth (idea 09: 2)")
    p.add_argument("--reference-runs", type=Path, default=None,
                   help="a folder with seed<N>/model.onnx: report whether the default arm reproduces those models")
    p.add_argument("--budget-s", type=float, default=900.0)
    p.add_argument("--eval-binary", type=Path, default=EVAL_BINARY)
    p.add_argument("--quick", action="store_true")
    args = p.parse_args(argv)

    started = time.perf_counter()
    space = QUICK_SPACE if args.quick else FULL_SPACE
    default = {"lr": 1e-3, "epochs": 2} if args.quick else dict(DEFAULT_TRIAL)
    try:
        report_seeds = [int(s) for s in args.report_seeds.split(",")]
    except ValueError:
        print("--report-seeds must be comma-separated integers", file=sys.stderr)
        return EXIT_USAGE
    if not args.hier.is_file() or not args.mesh.is_file() or not args.eval_binary.is_file():
        print(f"missing input: {args.hier}, {args.mesh} or {args.eval_binary}", file=sys.stderr)
        return EXIT_MISSING_INPUT
    try:
        header, _views, _nodes = load_hier_dataset(args.hier)
        train_views, gate_views = split_views(header.view_count, args.views_holdout)
        fit_views, select_views = carve_selection_views(train_views, args.select_views)
        fit_batches = _to_tensors(build_dataset_samples(args.hier, args.mesh, fit_views), "cpu")
        train_batches = _to_tensors(build_dataset_samples(args.hier, args.mesh, train_views), "cpu")
    except (HierDatasetError, ValueError, OSError) as exc:
        print(f"bad input: {exc}", file=sys.stderr)
        return EXIT_MISSING_INPUT

    args.out_dir.mkdir(parents=True, exist_ok=True)
    trials_path = args.out_dir / "trials.json"
    key = {"hier_sha256": sha256_of(args.hier), "fit": fit_views, "select": select_views, "gate": gate_views,
           "trial_seed": args.trial_seed, "rays": args.rays, "levels": args.levels,
           "eval_levels": args.eval_levels, "quick": args.quick}
    done: Dict[str, Dict] = {}
    if trials_path.is_file():
        saved = json.loads(trials_path.read_text(encoding="utf-8"))
        if saved.get("key") == key:
            done = {json.dumps(t["params"], sort_keys=True): t for t in saved["trials"]}

    plan = enumerate_space(space)
    print(f"[tune] views: fit={len(fit_views)} select={len(select_views)} gate={len(gate_views)} "
          f"trials={len(plan)} report seeds={report_seeds}", flush=True)
    trials: List[Dict] = []
    try:
        for i, params in enumerate(plan):
            tag = json.dumps(params, sort_keys=True)
            if tag in done:
                trials.append(done[tag])
                print(f"[tune] trial {i + 1}/{len(plan)} {params}: reused", flush=True)
                continue
            t0 = time.perf_counter()
            model = train_model(fit_batches, params, args.trial_seed, int(args.levels))
            run_dir = args.out_dir / "trials" / f"lr{params['lr']}_e{params['epochs']}"
            run_dir.mkdir(parents=True, exist_ok=True)
            rows = measure(run_dir, model, args, args.hier)
            ratio = pooled_ratio(rows, select_views, gate_views)
            trials.append({"params": params, "select_ratio": ratio, "seconds": time.perf_counter() - t0})
            trials_path.write_text(json.dumps({"key": key, "trials": trials}, indent=1), encoding="utf-8")
            elapsed = time.perf_counter() - started
            per_epoch = trials[-1]["seconds"] / float(params["epochs"])
            remaining = sum(q["epochs"] for q in plan[i + 1:]) * per_epoch
            final = 2 * len(report_seeds) * 1.3 * per_epoch * max(q["epochs"] for q in plan)
            estimate = elapsed + remaining + final
            print(f"[tune] trial {i + 1}/{len(plan)} {params}: selection ratio {ratio:.5f}, "
                  f"{trials[-1]['seconds']:.0f} s, elapsed {elapsed:.0f} s, estimate {estimate:.0f} s", flush=True)
            if estimate > args.budget_s:
                print(f"[tune] OVER BUDGET: estimate {estimate:.0f} s > --budget-s {args.budget_s:.0f}; "
                      f"finished trials are kept in {trials_path}", flush=True)
                return EXIT_OVER_BUDGET

        winner = select_winner(trials, default, args.min_gain)
        print(f"[tune] winner locked before any gate view is read: {winner}", flush=True)

        arms = [("default", default)]
        if winner != default:
            arms.append(("winner", winner))
        report = []
        for name, params in arms:
            seeds = []
            for seed in report_seeds:
                t0 = time.perf_counter()
                model = train_model(train_batches, params, seed, int(args.levels))
                run_dir = args.out_dir / "report" / f"{name}_seed{seed}"
                run_dir.mkdir(parents=True, exist_ok=True)
                rows = measure(run_dir, model, args, args.hier)
                seeds.append({"seed": seed, "select_ratio": report_ratio(rows, select_views),
                              "gate_ratio": report_ratio(rows, gate_views)})
                if name == "default" and args.reference_runs is not None:
                    reference = args.reference_runs / f"seed{seed}" / "model.onnx"
                    seeds[-1]["reproduces_reference"] = (
                        reference.is_file() and sha256_of(reference) == sha256_of(run_dir / "model.onnx"))
                print(f"[tune] {name} seed {seed}: {seeds[-1]}, {time.perf_counter() - t0:.0f} s, "
                      f"elapsed {time.perf_counter() - started:.0f} s", flush=True)
            report.append({"name": name, "params": params, "seeds": seeds})
    except MissingInputError as exc:
        print(f"[tune] measurement failed: {exc}", file=sys.stderr)
        return EXIT_MISSING_INPUT

    summary = {
        "quick": bool(args.quick),
        "hier": args.hier.as_posix(),
        "hier_sha256": key["hier_sha256"],
        "views": {"fit": len(fit_views), "select": len(select_views), "gate": len(gate_views)},
        "gate_views": gate_views,
        "select_views": select_views,
        "trial_seed": args.trial_seed,
        "min_gain": args.min_gain,
        "eval_levels": args.eval_levels,
        "reference_runs": args.reference_runs.as_posix() if args.reference_runs else None,
        "default": default,
        "winner": winner,
        "trials": trials,
        "report": report,
        "wall_s": time.perf_counter() - started,
    }
    (args.out_dir / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    (args.out_dir / "report.md").write_text(render_report(summary), encoding="utf-8")
    print(f"[tune] wrote {args.out_dir / 'report.md'} in {summary['wall_s']:.0f} s", flush=True)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
