"""
Idea 28 -- kNN warm-start split search, declared on the shared pipeline engine
(plan_knn_warm_start_split_search.md, Stage 2 Item 2; PLAYGROUND_RULES.md rules 8-10).

Idea: the k nearest labelled poses' winners +- W offsets form a candidate window; the exact masked
evaluator (nosp_knn_warm_start, C++) scores only that window. Measured on real rays, never copied.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]

Stages (the engine numbers the output folders 01_dataset .. 06_gate):

  dataset        full: 3 multi-shell datasets (shells 0.4,1,4; seeds 1337, 7331, 9101), the same
                 cache tags as idea 29. quick: the cached single-radius v1000 (seed 1337).
  offline_window scripts/offline_window.py: the W x k sweep from the measured cost vectors
                 (test = id % 10 == 0), the global-top-m and stride baselines at the same budget,
                 the 5-NN direct and constant-majority references, and the training-fold
                 leave-one-out at k = 3 (freeze input).
  freeze_w       the smallest W whose training-fold leave-one-out non-flat rho>=0.97 share is
                 >= 95 % on EVERY seed, at k = 3; written to freeze_w.json.
  masked_cpp     nosp_knn_warm_start per unit with the frozen W, --full-reference, --reps 3.
                 Units: interleaved (pool minus id % 10 == 0, queries = those records) per seed,
                 and cap (poses within cap_deg of cap_axis are the queries, the rest the index;
                 --holdout-cap) per seed (full only). The cap split replaces the planned
                 held_out_seed split, which was void because the datagen seed does not change
                 the poses (owner decision 2026-10-16).
  baselines      nosp_knn_warm_start --global-top M and --stride M per unit, M = round(mean
                 evaluated of masked_cpp for that unit).
  gate           the ONE deciding stage: GATE_SPEC over every seed x split (full only). Quick
                 writes the summary and ends INCOMPLETE (rule 5: never a verdict).

Pose feature, ties and verdict rules: see scripts/offline_window.py (mirrors MakePoseKey and
ComputeRetentionVerdict). Binary: build/bin/nosp_knn_warm_start.exe.
"""
from __future__ import annotations

import csv
import json
import math
import shutil
import sys
from pathlib import Path
from statistics import mean
from typing import Any, Dict, List, Optional, Sequence, Tuple

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
_shared = PLAYGROUND / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))

import flow_common as fc  # noqa: E402  (also puts tools/training on sys.path)
import nosp_schema  # noqa: E402  (tools/training)
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402

EXE = "nosp_knn_warm_start.exe"
OWNER = "knn-warm-start-split-search (plan_knn_warm_start_split_search.md, Stage 2 Item 1: nosp_knn_warm_start)"
OFFLINE = IDEA / "scripts" / "offline_window.py"
N_CAND = 153
MULTI_SHELLS = "0.4,1,4"
FIXED_SEED = 1337
FIXED_CACHE = S.CACHE / "bunny_v1000_r64_seed1337_fixed.nospds"
SPLIT_INTERLEAVED = "interleaved"
SPLIT_CAP = "cap"
RESULT_DEST = fc.REPO / ".ignore" / "benchmark_results" / "knn_warm_start_split_search"

GATE = ("for every seed x split, the 3-NN window at the frozen W evaluates <= 15 % of candidates on "
        "average, keeps rho >= 0.97 on >= 95 % of non-flat held-out poses, beats global-top-m at the "
        "same budget by >= 10 pp, and the masked C++ labeller is >= 4x faster (p50 wall time per pose) "
        "than the full sweep")

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed x split",
    criteria=(Criterion("mean_evaluated_frac", "<=", 0.15),
              Criterion("pass_nonflat_frac", ">=", 0.95),
              Criterion("beats_global_pp", ">=", 10.0),
              Criterion("speedup_p50", ">=", 4.0)),
    quantifier_phrase="for every seed x split",
    min_units=6,
    baseline="global-top-m at equal budget",
    baseline_nested=False,
    model_scored=False,
    notes=("mean_evaluated_frac = mean evaluated / 153 (masked_cpp); pass_nonflat_frac = share of "
           "non-flat held-out poses with rho >= 0.97 (masked_cpp pass column, flat rule for flat poses "
           "is not counted: D4); beats_global_pp = 100 * (pass_nonflat_frac[window] - "
           "pass_nonflat_frac[global-top-m at M]) (baselines); speedup_p50 = p50(t_full_us) / "
           "p50(t_masked_us) (masked_cpp). W frozen on the training fold (freeze_w.json). Stage 0 freeze "
           "PROPOSED, owner confirmation pending (configs/gate.yaml)."))

PARAMS = Params(
    common=dict(views=1000, rays=64, windows=[1, 2, 3, 5, 8, 10], k_values=[1, 3, 5], k_gate=3,
                holdout_every=10, eps_flat=0.005, retention=0.97, freeze_k=3, freeze_target=0.95,
                reps=3, cap_deg=30.0, cap_axis="0,0,1"),
    full=dict(seeds=[1337, 7331, 9101], shells=MULTI_SHELLS),
    quick=dict(seeds=[FIXED_SEED], shells=None),
)


# -- helpers -----------------------------------------------------------------------------------

def _dataset_path(views: int, rays: int, seed: int) -> Path:
    return S.CACHE / f"bunny_v{views}_r{rays}_seed{seed}_shells{MULTI_SHELLS.replace(',', '-')}.nospds"


def _f(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float("nan")


def _bool(value: Any) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes")


def _read_csv(path: Path) -> List[Dict[str, str]]:
    if not path.is_file():
        raise fc.StepFailed(f"missing {path}")
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _pct(values: Sequence[float], fraction: float) -> float:
    """Nearest-rank percentile (the rule of PlaneRetentionProbe's SortedPercentile)."""
    finite = sorted(v for v in values if math.isfinite(v))
    if not finite:
        return float("nan")
    return finite[int(math.floor(fraction * (len(finite) - 1)))]


def _mean_or_nan(values: Sequence[float]) -> float:
    finite = [v for v in values if math.isfinite(v)]
    return mean(finite) if finite else float("nan")


def _units(ctx: Context) -> List[Dict[str, Any]]:
    """Gate units. quick: the one cached dataset, interleaved split only (no gate claim).
    full: per seed the interleaved split, and the spatial cap split (--holdout-cap)."""
    datasets = {int(d["seed"]): d["path"] for d in ctx.out["datasets"]}
    seeds = [int(s) for s in ctx.p["seeds"]]
    units = []
    for seed in seeds:
        units.append({"seed": seed, "split": SPLIT_INTERLEAVED, "pool": datasets[seed], "query": None,
                      "tag": f"{seed}_{SPLIT_INTERLEAVED}"})
        if ctx.mode == "full":
            units.append({"seed": seed, "split": SPLIT_CAP, "pool": datasets[seed], "query": None,
                          "tag": f"{seed}_{SPLIT_CAP}"})
    return units


def _name(unit: Dict[str, Any]) -> str:
    return f"{unit['seed']}/{unit['split']}"


def _holdout_args(unit: Dict[str, Any], p: Dict[str, Any]) -> List[Any]:
    if unit["query"] is not None:
        return ["--query", unit["query"]]
    if unit["split"] == SPLIT_CAP:
        # Queries inside the cap are excluded from the index by the tool: no leakage by construction.
        return ["--holdout-cap", float(p["cap_deg"]), "--cap-axis", str(p["cap_axis"])]
    return ["--holdout-every", int(p["holdout_every"])]


def _cpp_metrics(path: Path) -> Dict[str, Any]:
    rows = _read_csv(path)
    if not rows:
        raise fc.StepFailed(f"{path} has no rows")
    n = len(rows)
    evaluated = [_f(r["evaluated"]) for r in rows]
    flat = [_bool(r["flat"]) for r in rows]
    passed = [_bool(r["pass"]) for r in rows]
    nonflat_pass = [p for p, f in zip(passed, flat) if not f]
    t_masked = [_f(r.get("t_masked_us")) for r in rows]
    t_full = [_f(r.get("t_full_us")) for r in rows]
    p50_masked, p50_full = _pct(t_masked, 0.5), _pct(t_full, 0.5)
    speedup = p50_full / p50_masked if math.isfinite(p50_full) and p50_masked > 0 else float("nan")
    return {
        "rows": n,
        "arms": sorted({r.get("arm", "") for r in rows}),
        "mean_evaluated": _mean_or_nan(evaluated),
        "mean_evaluated_frac": _mean_or_nan(evaluated) / N_CAND,
        "n_nonflat": len(nonflat_pass),
        "pass_nonflat_frac": (sum(nonflat_pass) / len(nonflat_pass)) if nonflat_pass else float("nan"),
        "pass_all_frac": sum(passed) / n,
        "p50_masked_us": p50_masked, "p95_masked_us": _pct(t_masked, 0.95),
        "p50_full_us": p50_full, "p95_full_us": _pct(t_full, 0.95),
        "speedup_p50": speedup,
        "csv": str(path),
    }


def _mesh(dataset: str) -> str:
    return str(nosp_schema.load_provenance(dataset)["mesh_path"])


# -- 01 dataset --------------------------------------------------------------------------------

def dataset_stage(name: str = "dataset") -> Stage:
    def fn(ctx: Context):
        S.require_binary(EXE, OWNER)  # fail before any generation when the tool is not built
        p = ctx.p
        if ctx.dataset_override is not None:
            if ctx.mode == "full":
                raise Incomplete("full mode needs the 3 multi-shell seed datasets; --dataset is a "
                                 "quick/dev override")
            paths = {FIXED_SEED: fc.ensure_dataset(FIXED_CACHE, views=p["views"], radius_scales=None,
                                                   rays=p["rays"], seed=FIXED_SEED,
                                                   existing=ctx.dataset_override, log_dir=ctx.stage_dir)}
        elif ctx.mode == "quick":
            paths = {FIXED_SEED: fc.ensure_dataset(FIXED_CACHE, views=p["views"], radius_scales=None,
                                                   rays=p["rays"], seed=FIXED_SEED, log_dir=ctx.stage_dir)}
        else:
            paths = {}
            for seed in p["seeds"]:
                log_dir = ctx.stage_dir / f"seed{seed}"
                log_dir.mkdir(parents=True, exist_ok=True)
                paths[int(seed)] = fc.ensure_dataset(_dataset_path(p["views"], p["rays"], seed),
                                                     views=p["views"], radius_scales=MULTI_SHELLS,
                                                     rays=p["rays"], seed=seed, log_dir=log_dir)
        datasets = []
        for seed, path in paths.items():
            prov = nosp_schema.load_provenance(path)
            datasets.append({"seed": int(prov["seed"]), "path": str(path)})
        return {"dataset": datasets[0]["path"], "datasets": datasets}
    return Stage(name, fn, "3 multi-shell datasets (full) / cached v1000 fixed (quick)")


# -- 02 offline window sweep (run_script) ----------------------------------------------------------

def _offline_args(ctx: Context) -> List[Any]:
    p = ctx.p
    args: List[Any] = []
    for d in ctx.out["datasets"]:
        args += ["--dataset", f"{d['seed']}={d['path']}"]
    args += ["--holdout-every", p["holdout_every"],
             "--k-values", ",".join(str(k) for k in p["k_values"]),
             "--windows", ",".join(str(w) for w in p["windows"]),
             "--freeze-k", p["freeze_k"], "--eps-flat", p["eps_flat"], "--retention", p["retention"],
             "--out-sweep", ctx.stage_dir / "window_sweep.csv",
             "--out-loo", ctx.stage_dir / "freeze_loo.csv"]
    return args


def offline_stage() -> Stage:
    return S.run_script("offline_window", "scripts/offline_window.py", _offline_args,
                        report="offline_window.md",
                        doc="W x k sweep, baselines and training-fold LOO from the measured cost vectors")


# -- 03 freeze W ----------------------------------------------------------------------------------

def freeze_stage(name: str = "freeze_w") -> Stage:
    def fn(ctx: Context):
        p = ctx.p
        loo_path = ctx.root / "02_offline_window" / "freeze_loo.csv"
        rows = [r for r in _read_csv(loo_path)
                if r["arm"] == "window_loo" and int(float(r["k"])) == int(p["freeze_k"])]
        seeds = sorted({int(float(r["seed"])) for r in rows})
        per_w: Dict[str, Dict[str, Any]] = {}
        frozen: Optional[int] = None
        for w in sorted(int(x) for x in p["windows"]):
            by_seed = {str(int(float(r["seed"]))): _f(r["pass_nonflat_frac"])
                       for r in rows if int(float(r["half_width"])) == w}
            worst = min(by_seed.values()) if by_seed else float("nan")
            reached = math.isfinite(worst) and worst >= float(p["freeze_target"])
            per_w[str(w)] = {"per_seed_nonflat_pass_frac": by_seed, "worst_seed": worst, "reached": reached}
            if reached and frozen is None:
                frozen = w
        reached_any = frozen is not None
        if frozen is None:
            frozen = max(int(x) for x in p["windows"])
        doc = {
            "frozen_w": frozen, "reached_target": reached_any, "k": int(p["freeze_k"]),
            "target_nonflat_frac": float(p["freeze_target"]), "rho_threshold": 0.97,
            "rule": ("smallest W in the grid whose training-fold leave-one-out non-flat rho>=0.97 share "
                     "is >= target on every seed (worst seed); if none reaches it, the largest W and "
                     "the gate decides"),
            "seeds": seeds, "per_w": per_w, "source": str(loo_path),
        }
        out = ctx.stage_dir / "freeze_w.json"
        out.write_text(json.dumps(doc, indent=2), encoding="utf-8")
        ctx.metrics["frozen_w"] = float(frozen)
        return {"frozen_w": frozen, "frozen_reached": reached_any, "freeze_json": str(out)}
    return Stage(name, fn, "smallest W with >= 95 % training-fold LOO non-flat rho>=0.97 (k = 3)")


# -- 04 masked C++ (window arm) ---------------------------------------------------------------------

def masked_stage(name: str = "masked_cpp") -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary(EXE, OWNER)
        p = ctx.p
        w = int(ctx.out["frozen_w"])
        metrics: Dict[str, Dict[str, Any]] = {}
        for unit in _units(ctx):
            out_csv = ctx.stage_dir / f"{unit['tag']}_window.csv"
            cmd = [exe, "--pool", unit["pool"], "--out", out_csv, "--k", int(p["k_gate"]),
                   "--half-width", w, "--full-reference", "--reps", int(p["reps"]),
                   "--mesh", _mesh(unit["pool"]), *_holdout_args(unit, p)]
            proc = fc.run(cmd, log=ctx.stage_dir / f"{unit['tag']}_window.log", ok_codes=(0, 1, 2, 3))
            if proc.returncode == 1:
                raise fc.StepFailed(f"{_name(unit)}: parity mismatch (masked vs full), see the log")
            if proc.returncode == 2:
                raise Incomplete(f"{_name(unit)}: nosp_knn_warm_start usage/mesh error (exit 2)")
            if proc.returncode == 3:
                raise fc.StepFailed(f"{_name(unit)}: nosp_knn_warm_start dataset error (exit 3)")
            metrics[_name(unit)] = _cpp_metrics(out_csv)
        return {"window_metrics": metrics, "window_units": [_name(u) for u in _units(ctx)]}
    return Stage(name, fn, "nosp_knn_warm_start, window arm at the frozen W, --full-reference, --reps 3")


# -- 05 baselines (C++, same budget) ----------------------------------------------------------------

def baselines_stage(name: str = "baselines") -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary(EXE, OWNER)
        p = ctx.p
        out: Dict[str, Dict[str, Any]] = {}
        for unit in _units(ctx):
            key = _name(unit)
            win = ctx.out["window_metrics"][key]
            m = max(1, int(math.floor(win["mean_evaluated"] + 0.5)))
            out[key] = {"budget_m": m}
            for arm, flag in (("global_top", "--global-top"), ("stride", "--stride")):
                csv_path = ctx.stage_dir / f"{unit['tag']}_{arm}.csv"
                cmd = [exe, "--pool", unit["pool"], "--out", csv_path, flag, m, "--reps", 1,
                       "--mesh", _mesh(unit["pool"]), *_holdout_args(unit, p)]
                proc = fc.run(cmd, log=ctx.stage_dir / f"{unit['tag']}_{arm}.log", ok_codes=(0, 1, 2, 3))
                if proc.returncode != 0:
                    raise fc.StepFailed(f"{key}: baseline {arm} exited {proc.returncode}")
                out[key][arm] = _cpp_metrics(csv_path)
        return {"baseline_metrics": out}
    return Stage(name, fn, "nosp_knn_warm_start --global-top M and --stride M, M per unit from masked_cpp")


# -- 06 gate (the only deciding stage) ------------------------------------------------------------

def _md_table(header, rows) -> List[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return lines


def _fmt(value: Any, digits: int = 4) -> str:
    v = _f(value)
    return f"{v:.{digits}f}" if math.isfinite(v) else "nan"


def _pareto(ctx: Context) -> List[List[Any]]:
    rows = _read_csv(ctx.root / "02_offline_window" / "window_sweep.csv")

    def sel(arm, k, w):
        return [r for r in rows if r["arm"] == arm and int(float(r["k"])) == k
                and int(float(r["half_width"])) == w]

    table = []
    for k in sorted({int(float(r["k"])) for r in rows if r["arm"] == "window"}):
        for w in sorted({int(float(r["half_width"])) for r in rows if r["arm"] == "window"}):
            win = sel("window", k, w)
            if not win:
                continue
            glob = sel("global_top_m", k, w)
            strd = sel("stride", k, w)
            table.append([
                k, w,
                _fmt(mean(_f(r["mean_evaluated_frac"]) for r in win) * 100, 1),
                _fmt(mean(_f(r["pass_nonflat_frac"]) for r in win) * 100, 1),
                _fmt(min(_f(r["pass_nonflat_frac"]) for r in win) * 100, 1),
                _fmt(mean(_f(r["pass_all_frac"]) for r in win) * 100, 1),
                _fmt(mean(_f(r["pass_nonflat_frac"]) for r in glob) * 100, 1) if glob else "n/a",
                _fmt(mean(_f(r["pass_nonflat_frac"]) for r in strd) * 100, 1) if strd else "n/a"])
    return table


def _summary(ctx: Context, rows, result, units, win, base, n_expected) -> str:
    frozen = ctx.out["frozen_w"]
    lines = [
        "# Idea 28 - kNN warm-start split search: gate summary", "",
        f"mode: `{ctx.mode}`  ", f"gate: {GATE}", "",
        f"**Verdict: {result.verdict}** ({result.passed}/{result.total} units pass; expected {n_expected}). "
        f"{result.detail}", "",
        f"Frozen W = {frozen} (k = 3, smallest W with the training-fold leave-one-out non-flat share "
        f">= 95 % on every seed; `03_freeze_w/freeze_w.json`; reached: {ctx.out['frozen_reached']}).", "",
        f"Units: interleaved = pool minus id % 10 == 0, queries = those records; cap = poses within "
        f"{ctx.p['cap_deg']} deg of axis ({ctx.p['cap_axis']}) are the queries, excluded from the index "
        "(full only). The Pareto table covers all-view and non-flat shares; the gate "
        "uses non-flat (D4).", "",
        "## Pareto: evaluated fraction vs rho >= 0.97 fraction (offline sweep, mean over seeds)", "",
    ]
    lines += _md_table(["k", "W", "evaluated %", "rho>=0.97 non-flat % (mean)", "non-flat % (worst seed)",
                        "rho>=0.97 all-view %", "global-top-m non-flat %", "stride non-flat %"], _pareto(ctx))
    lines += ["", "## Per unit (masked C++, frozen W; baselines at M = round(mean evaluated))", ""]
    lines += _md_table(["unit", "evaluated / 153", "non-flat rho>=0.97 (window)", "global-top-m (M)",
                        "stride (M)", "beats global (pp, >= 10)", "speed-up p50 (>= 4)", "n non-flat"],
                       [[u, _fmt(win[u]["mean_evaluated_frac"]), _fmt(win[u]["pass_nonflat_frac"]),
                         _fmt(base[u]["global_top"]["pass_nonflat_frac"]), _fmt(base[u]["stride"]["pass_nonflat_frac"]),
                         _fmt(r["beats_global_pp"], 2), _fmt(win[u]["speedup_p50"], 2), win[u]["n_nonflat"]]
                        for u, r in zip(units, rows)])
    lines += ["", "## Timing (masked_cpp, per pose, microseconds; p50 / p95 nearest rank)", ""]
    lines += _md_table(["unit", "masked p50", "masked p95", "full p50", "full p95", "speed-up p50"],
                       [[u, _fmt(win[u]["p50_masked_us"], 1), _fmt(win[u]["p95_masked_us"], 1),
                         _fmt(win[u]["p50_full_us"], 1), _fmt(win[u]["p95_full_us"], 1),
                         _fmt(win[u]["speedup_p50"], 2)] for u in units])
    lines.append("")
    return "\n".join(lines)


def gate_stage(name: str = "gate") -> Stage:
    def fn(ctx: Context):
        units = _units(ctx)
        win = ctx.out["window_metrics"]
        base = ctx.out["baseline_metrics"]
        rows = []
        for u in units:
            key = _name(u)
            w, g = win[key], base[key]["global_top"]
            rows.append({
                "unit": key,
                "mean_evaluated_frac": w["mean_evaluated_frac"],
                "pass_nonflat_frac": w["pass_nonflat_frac"],
                "global_top_pass_nonflat_frac": g["pass_nonflat_frac"],
                "beats_global_pp": 100.0 * (w["pass_nonflat_frac"] - g["pass_nonflat_frac"]),
                "speedup_p50": w["speedup_p50"],
            })
        result = GATE_SPEC.evaluate(rows, expected=len(units))
        md = _summary(ctx, rows, result, [_name(u) for u in units], win, base, len(units))
        report = ctx.stage_dir / "reports" / "warm_start_summary.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(md, encoding="utf-8")
        ctx.metrics["units_measured"] = float(len(rows))

        if ctx.mode != "full":
            raise Incomplete(f"quick run: wiring only, no gate decision (rule 5); summary at {report}. "
                             f"Quick verdict would have been {result.verdict} ({result.detail})")
        RESULT_DEST.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(report, RESULT_DEST / report.name)
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix())
    return Stage(name, fn, "GateSpec over every seed x split -> PASS/FAIL (the only decision; full only)")


# -- pipeline ----------------------------------------------------------------------------------

PIPE = Pipeline(
    IDEA, gate=GATE, gate_spec=GATE_SPEC, params=PARAMS,
    stages=[dataset_stage(), offline_stage(), freeze_stage(), masked_stage(), baselines_stage(),
            gate_stage()],
)

if __name__ == "__main__":
    PIPE.main()
