"""
Idea 36 -- onion k-medoids prototype solver, a variant of idea 32
(plan_onion_kmedoids_prototype_solver.md). Idea 32 stays intact: its calibrate_hit.py is called
in place and `nosp_knn_prototype` evaluates the models unchanged.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]

Stages (the engine numbers the output folders 01_dataset .. 06_gate):
  dataset      full: 3 multi-shell bunny datasets (shells 0.4,1,4; seeds 1337, 2027, 4242) and
               their split.csv per split. quick: the cached single-radius v1000 (seed 1337).
               Same cache, seeds and split definitions as idea 32.
  cluster      nosp_onion_kmedoids for every K in the sweep, and the reference arm: idea 32's
               lossless condensed set (nosp_knn_prototype condense, k = 5, order seed 0).
  calibrate    nosp_knn_prototype signals --fold calib + idea 32's calibrate_hit.py for every
               K and the reference. The K of each unit is chosen here, calibration fold only.
  heldout_cpp  nosp_knn_prototype heldout: live re-measurement of every test view, chosen K and
               the reference.
  paths        radius map (nosp_validity_heatmap, when it is built) and nosp_knn_prototype
               paths per unit at the chosen K. Without it the baseline is missing.
  gate         the ONE deciding stage: GATE_SPEC over every seed x split. A missing radius_map
               baseline is INCOMPLETE (exit 3), never a PASS or FAIL.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
SHARED = PLAYGROUND / "_shared"
if str(SHARED) not in sys.path:
    sys.path.insert(0, str(SHARED))

import flow_common as fc  # noqa: E402  (also puts tools/training on sys.path)
import nosp_schema  # noqa: E402  (tools/training)
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402

CALIBRATE = PLAYGROUND / "32_onion_knn_prototype_solver" / "scripts" / "calibrate_hit.py"
EXE_FIT = "nosp_onion_kmedoids.exe"
EXE_KNN = "nosp_knn_prototype.exe"
EXE_HEATMAP = "nosp_validity_heatmap.exe"
OWNER_FIT = "onion-kmedoids-prototype-solver (plan_onion_kmedoids_prototype_solver.md: nosp_onion_kmedoids)"
OWNER_KNN = "onion-knn-prototype-solver (nosp_knn_prototype)"
EVIDENCE_DIR = fc.REPO / ".ignore" / "benchmark_results" / "onion_kmedoids_prototype_solver"

SPLITS = ("interleaved", "cap_holdout")
TRAIN_FRAC, CALIB_FRAC, HOLDOUT_FRAC = 0.70, 0.15, 0.15
MULTI_SHELLS = "0.4,1,4"
FIXED_SEED = 1337  # quick dataset seed (cached single-radius v1000)
FIXED_CACHE = S.CACHE / "bunny_v1000_r64_seed1337_fixed.nospds"
PATHS = "slow_orbit,fly_through,subpixel_jitter,fast_flick"
VOTE_K = 5
GRAPH_NEIGHBOURS = 8
REFERENCE = "condensed"  # idea 32's lossless set on the same split (reported, never gated)

GATE = ("for every seed x split of the multi-shell dataset, the k-medoids prototype solver's hits "
        "keep rho >= 0.97 on >= 97 % of non-flat held-out views with a non-flat hit rate >= 35 %, "
        "and on the scripted paths it skips >= 10 pp more inferences than the radius-map gate at "
        "equal or better % frames with rho >= 0.97")

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed x split",
    criteria=(Criterion("precision_nonflat", ">=", 0.97),
              Criterion("hit_rate_nonflat", ">=", 0.35),
              Criterion("path_skip_gain_pp", ">=", 10.0),
              Criterion("path_pct_pass_ok", ">=", 1.0)),
    quantifier_phrase="for every seed x split",
    min_units=6,
    baseline="radius-map gate (path skip rate and % frames) and constant plane bin",
    model_scored=False,
)

PARAMS = Params(
    # The script hash re-runs the flow when idea 32's calibration changes (it is not in scripts/).
    common=dict(views=1000, rays=64, shells=MULTI_SHELLS, vote_k=VOTE_K, graph_neighbours=GRAPH_NEIGHBOURS,
                precision=0.97, confidence=0.95, eps_flat=0.005, retention=0.97, path_hz=60, path_seed=1337,
                paths=PATHS, calibrate_sha256=hashlib.sha256(CALIBRATE.read_bytes()).hexdigest()),
    full=dict(seeds=[1337, 2027, 4242], cluster_values=[8, 16, 32, 64], heatmap_anchors=64, heatmap_rays=32,
              path_rays=32, path_duration=10),
    quick=dict(seeds=[FIXED_SEED], cluster_values=[8, 16], heatmap_anchors=4, heatmap_rays=16, path_rays=16,
               path_duration=1),
)


# -- split helpers (same definitions as ideas 29 and 32; a test pins the parity) -----------

def split_interleaved(n: int, seed: int) -> np.ndarray:
    """Seeded random permutation: 70 % train, 15 % calib, 15 % test."""
    rng = np.random.default_rng(seed)
    perm = rng.permutation(n)
    n_train = int(round(TRAIN_FRAC * n))
    n_calib = int(round(CALIB_FRAC * n))
    fold = np.full(n, "test", dtype="<U5")
    fold[perm[:n_train]] = "train"
    fold[perm[n_train:n_train + n_calib]] = "calib"
    return fold


def split_cap_holdout(positions: np.ndarray, center: np.ndarray, seed: int) -> np.ndarray:
    """Cap holdout along a seeded random axis a.

    u = normalize(position - AABB centre). test = the 15 % with the largest u.a;
    calib = the 15 % (of the rest) with the largest u.(-a); everything else is train."""
    rng = np.random.default_rng(seed)
    axis = rng.normal(size=3)
    axis = axis / np.linalg.norm(axis)
    u = positions - center
    norms = np.linalg.norm(u, axis=1)
    norms[norms == 0.0] = 1.0
    u = u / norms[:, None]
    s = u @ axis
    n = int(s.shape[0])
    m = int(round(HOLDOUT_FRAC * n))
    fold = np.full(n, "train", dtype="<U5")
    test_idx = np.argsort(-s, kind="stable")[:m]
    fold[test_idx] = "test"
    remaining = np.setdiff1d(np.arange(n), test_idx)
    by_neg_axis = remaining[np.argsort(s[remaining], kind="stable")]  # largest u.(-a) first
    fold[by_neg_axis[:m]] = "calib"
    return fold


# -- small helpers -------------------------------------------------------------------------

def _read_rows(path: Any) -> List[Dict[str, Any]]:
    with Path(path).open(newline="", encoding="utf-8") as f:
        rows = []
        for raw in csv.DictReader(f):
            row: Dict[str, Any] = {}
            for key, value in raw.items():
                try:
                    row[key] = float(value)
                except (TypeError, ValueError):
                    row[key] = value
            rows.append(row)
    return rows


def _write_split_csv(path: Path, fold: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "fold"])
        for i, label in enumerate(fold):
            w.writerow([i, str(label)])


def _json_load(path: Any) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _num(value: Any) -> Optional[float]:
    """JSON-safe number: missing, NaN and inf become None (a gate criterion fails on None)."""
    if value is None or value == "":
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _fmt(value: Any, digits: int = 4) -> str:
    v = _num(value)
    return "n/a" if v is None else f"{v:.{digits}f}"


def _md_table(headers: List[str], rows: List[List[Any]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return lines


def _dataset_path(views: int, rays: int, seed: int) -> Path:
    return S.CACHE / f"bunny_v{views}_r{rays}_seed{seed}_shells{MULTI_SHELLS.replace(',', '-')}.nospds"


def _units_for_dataset(path: Path, seed: int, stage_dir: Path) -> List[Dict[str, Any]]:
    """One unit per split of one dataset: split.csv written under the stage folder."""
    header, records = nosp_schema.load_nosp_dataset(path)
    prov = nosp_schema.load_provenance(path, header)
    n = len(records)
    positions = np.stack([np.asarray(records["pose"]["posX"], dtype=np.float64),
                          np.asarray(records["pose"]["posY"], dtype=np.float64),
                          np.asarray(records["pose"]["posZ"], dtype=np.float64)], axis=1)
    center = np.array([(prov["aabb_min_x"] + prov["aabb_max_x"]) / 2.0,
                       (prov["aabb_min_y"] + prov["aabb_max_y"]) / 2.0,
                       (prov["aabb_min_z"] + prov["aabb_max_z"]) / 2.0])
    units = []
    for split in SPLITS:
        fold = split_interleaved(n, seed) if split == "interleaved" else split_cap_holdout(positions, center, seed)
        unit = f"seed{seed}_{split}"
        csv_path = stage_dir / unit / "split.csv"
        _write_split_csv(csv_path, fold)
        units.append({"unit": unit, "seed": seed, "split": split, "dataset": str(path),
                      "split_csv": str(csv_path), "n": n})
    return units


def select_cluster_count(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """The K of one unit, from calibration-fold rows only: the highest feasible hit rate; ties
    fewer prototypes, then smaller K. Nothing feasible: the smallest K, whose hit rule accepts
    nothing, so the unit fails on hit rate as a measured result."""
    if not rows:
        raise fc.StepFailed("no calibration rows to choose a cluster count from")
    feasible = [r for r in rows if r["feasible"]]
    if not feasible:
        return min(rows, key=lambda r: r["clusters"])
    return min(feasible, key=lambda r: (-r["calib_hit_rate"], r["n_prototypes"], r["clusters"]))


def path_gate(path_rows: Sequence[Dict[str, Any]]) -> tuple:
    """(min over paths of knn_proto - radius_map skip rate, in pp; every path keeps % frames
    rho >= 0.97 at least as high as the radius map). (None, False) when no path is measured."""
    by_path: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for r in path_rows:
        by_path.setdefault(str(r["path"]), {})[str(r["arm"])] = r
    gains: List[float] = []
    pct_ok = True
    for path_name, arms in by_path.items():
        if "knn_proto" not in arms or "radius_map" not in arms:
            raise fc.StepFailed(f"path {path_name}: summary lacks the knn_proto or radius_map row")
        knn, rad = arms["knn_proto"], arms["radius_map"]
        gains.append(100.0 * (float(knn["skip_rate"]) - float(rad["skip_rate"])))
        if not float(knn["pct_frames_pass"]) >= float(rad["pct_frames_pass"]):
            pct_ok = False
    if not gains:
        return None, False
    return min(gains), pct_ok


# -- stages --------------------------------------------------------------------------------

def dataset_stage(name: str = "dataset") -> Stage:
    def fn(ctx: Context):
        # Fail early (rule 8) before any generation when a C++ tool is not built.
        S.require_binary(EXE_FIT, OWNER_FIT)
        S.require_binary(EXE_KNN, OWNER_KNN)
        p = ctx.p
        if ctx.dataset_override is not None:
            if ctx.mode == "full":
                raise Incomplete("full mode needs the 3 multi-shell seed datasets; --dataset is a "
                                 "quick/dev override")
            paths = [fc.ensure_dataset(FIXED_CACHE, views=p["views"], radius_scales=None, rays=p["rays"],
                                       seed=FIXED_SEED, existing=ctx.dataset_override, log_dir=ctx.stage_dir)]
        elif ctx.mode == "quick":
            paths = [fc.ensure_dataset(FIXED_CACHE, views=p["views"], radius_scales=None, rays=p["rays"],
                                       seed=FIXED_SEED, log_dir=ctx.stage_dir)]
        else:
            paths = []
            for seed in p["seeds"]:
                log_dir = ctx.stage_dir / f"seed{seed}"
                log_dir.mkdir(parents=True, exist_ok=True)
                paths.append(fc.ensure_dataset(_dataset_path(p["views"], p["rays"], seed), views=p["views"],
                                               radius_scales=MULTI_SHELLS, rays=p["rays"], seed=seed,
                                               log_dir=log_dir))
        units: List[Dict[str, Any]] = []
        for path in paths:
            prov = nosp_schema.load_provenance(path)
            units += _units_for_dataset(path, int(prov["seed"]), ctx.stage_dir)
        return {"dataset": str(paths[0]), "units": units}
    return Stage(name, fn, "3 multi-shell datasets + the idea-32 splits (full) / cached v1000 fixed (quick)")


def cluster_stage(name: str = "cluster") -> Stage:
    def fn(ctx: Context):
        fit = S.require_binary(EXE_FIT, OWNER_FIT)
        knn = S.require_binary(EXE_KNN, OWNER_KNN)
        p = ctx.p
        rows: List[Dict[str, Any]] = []
        models: Dict[str, Dict[str, str]] = {}
        references: List[Dict[str, Any]] = []
        for u in ctx.out["units"]:
            unit = u["unit"]
            models[unit] = {}
            for clusters in p["cluster_values"]:
                cdir = ctx.stage_dir / unit / f"K{clusters}"
                cdir.mkdir(parents=True, exist_ok=True)
                model, report = cdir / "model.nospknn", cdir / "fit.json"
                fc.run([fit, "--dataset", u["dataset"], "--split", u["split_csv"], "--clusters", clusters,
                        "--k", p["vote_k"], "--graph-neighbours", p["graph_neighbours"],
                        "--eps-flat", p["eps_flat"], "--retention", p["retention"], "--out", model,
                        "--report", report, "--prototypes-csv", cdir / "prototypes.csv"],
                       log=cdir / "fit.log")
                rows.append({"unit": unit, **_json_load(report)})
                models[unit][str(clusters)] = str(model)
            rdir = ctx.stage_dir / unit / REFERENCE
            rdir.mkdir(parents=True, exist_ok=True)
            model, report = rdir / "model.nospknn", rdir / "condense.json"
            fc.run([knn, "condense", "--dataset", u["dataset"], "--split", u["split_csv"], "--k", p["vote_k"],
                    "--eps-flat", p["eps_flat"], "--retention", p["retention"], "--order-seed", 0,
                    "--out", model, "--report", report], log=rdir / "condense.log")
            references.append({"unit": unit, **_json_load(report)})
            models[unit][REFERENCE] = str(model)
        return {"fit_rows": rows, "models": models, "reference_rows": references}
    return Stage(name, fn, "nosp_onion_kmedoids per K + idea 32's condensed set as the reference arm")


def calibrate_stage(name: str = "calibrate") -> Stage:
    def fn(ctx: Context):
        knn = S.require_binary(EXE_KNN, OWNER_KNN)
        p = ctx.p
        sizes = {(r["unit"], int(r["clusters"])): int(r["n_prototypes"]) for r in ctx.out["fit_rows"]}
        sweep: List[Dict[str, Any]] = []
        chosen: Dict[str, Dict[str, Any]] = {}
        thresholds: Dict[str, Dict[str, str]] = {}
        for u in ctx.out["units"]:
            unit = u["unit"]
            thresholds[unit] = {}
            unit_rows: List[Dict[str, Any]] = []
            for arm, model in ctx.out["models"][unit].items():
                adir = ctx.stage_dir / unit / arm
                adir.mkdir(parents=True, exist_ok=True)
                sig, thr, stats = adir / "signals_calib.csv", adir / "thresholds.json", adir / "calibrate_stats.json"
                fc.run([knn, "signals", "--model", model, "--dataset", u["dataset"], "--split", u["split_csv"],
                        "--fold", "calib", "--out", sig], log=adir / "signals_calib.log")
                fc.run([fc.PY, CALIBRATE, "--signals", sig, "--k", p["vote_k"], "--out", thr,
                        "--target", p["precision"], "--confidence", p["confidence"], "--eps-flat", p["eps_flat"],
                        "--retention", p["retention"], "--curve-out", adir / "curve.csv", "--stats-out", stats],
                       log=adir / "calibrate.log")
                thresholds[unit][arm] = str(thr)
                if arm == REFERENCE:
                    continue
                fit_doc = _json_load(stats)["fit"]
                clusters = int(arm)
                row = {"unit": unit, "clusters": clusters, "n_prototypes": sizes[(unit, clusters)],
                       "feasible": bool(fit_doc["feasible"]),
                       "calib_hit_rate": _num(fit_doc["hit_rate"]) or 0.0,
                       "calib_precision": _num(fit_doc["precision"])}
                unit_rows.append(row)
            sweep += unit_rows
            chosen[unit] = select_cluster_count(unit_rows)
        return {"thresholds": thresholds, "sweep_rows": sweep, "chosen": chosen}
    return Stage(name, fn, "signals + idea 32's calibrate_hit.py per K; K chosen on the calibration fold")


def heldout_stage(name: str = "heldout_cpp") -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary(EXE_KNN, OWNER_KNN)
        heldout: Dict[str, Dict[str, str]] = {}
        for u in ctx.out["units"]:
            unit = u["unit"]
            heldout[unit] = {}
            for arm in (str(ctx.out["chosen"][unit]["clusters"]), REFERENCE):
                adir = ctx.stage_dir / unit / arm
                adir.mkdir(parents=True, exist_ok=True)
                fc.run([exe, "heldout", "--model", ctx.out["models"][unit][arm], "--dataset", u["dataset"],
                        "--split", u["split_csv"], "--thresholds", ctx.out["thresholds"][unit][arm],
                        "--out", adir], log=adir / "heldout.log")
                heldout[unit][arm] = str(adir / "heldout_summary.csv")
        return {"heldout": heldout}
    return Stage(name, fn, "nosp_knn_prototype heldout (live re-measurement): chosen K and the reference")


def paths_stage(name: str = "paths") -> Stage:
    def fn(ctx: Context):
        knn = S.require_binary(EXE_KNN, OWNER_KNN)
        p = ctx.p
        first = ctx.out["units"][0]
        rmap: Optional[Path] = None
        heat = fc.BIN / EXE_HEATMAP
        if heat.is_file():
            # The radius map is built on the dataset's own mesh (absolute path from provenance).
            mdir = ctx.stage_dir / "radius_map"
            mdir.mkdir(parents=True, exist_ok=True)
            mesh_path = nosp_schema.load_provenance(first["dataset"])["mesh_path"]
            fc.run([heat, "--out", mdir, "--mesh", mesh_path, "--anchors", p["heatmap_anchors"],
                    "--rays", p["heatmap_rays"]], log=ctx.stage_dir / "heatmap.log")
            candidate = mdir / "map.nospvrm"
            if not candidate.is_file():
                raise fc.StepFailed(f"nosp_validity_heatmap wrote no {candidate}")
            rmap = candidate
        summaries: Dict[str, str] = {}
        for u in ctx.out["units"]:
            unit = u["unit"]
            arm = str(ctx.out["chosen"][unit]["clusters"])
            udir = ctx.stage_dir / unit
            pdir = udir / "paths"
            pdir.mkdir(parents=True, exist_ok=True)
            args: List[Any] = [knn, "paths", "--model", ctx.out["models"][unit][arm], "--dataset", u["dataset"],
                               "--split", u["split_csv"], "--thresholds", ctx.out["thresholds"][unit][arm],
                               "--paths", p["paths"], "--hz", p["path_hz"], "--duration", p["path_duration"],
                               "--rays", p["path_rays"], "--seed", p["path_seed"], "--out", pdir]
            if rmap is not None:
                args += ["--radius-map", rmap]
            fc.run(args, log=udir / "paths.log")
            summaries[unit] = str(pdir / "summary.csv")
        return {"paths": summaries, "radius_map": str(rmap) if rmap is not None else None,
                "radius_map_missing": rmap is None}
    return Stage(name, fn, "radius map (when built) + nosp_knn_prototype paths per unit at the chosen K")


def _report(ctx: Context, rows: List[Dict[str, Any]], verdict_line: str, expected: int,
            heldout: Dict[str, Dict[str, Dict[str, Any]]], path_tables: Dict[str, List[Dict[str, Any]]]) -> Path:
    lines: List[str] = [
        f"# {IDEA.name} -- onion k-medoids prototype solver summary ({ctx.mode} run)", "",
        f"**Gate (declared):** {GATE}", "", f"**Verdict: {verdict_line}**", ""]
    if ctx.mode == "quick":
        lines += ["Quick mode: wiring only, never a verdict (PLAYGROUND_RULES rule 5).", ""]

    lines += ["## Gate table (chosen K, per seed x split)", ""]
    lines += _md_table(["unit", "K", "prototypes", "precision_nonflat", "hit_rate_nonflat",
                        "path skip gain pp (min over paths)", "path % frames >= radius map", "passes gate"],
                       [[r["unit"], r["clusters"], r["n_prototypes"], _fmt(r["precision_nonflat"]),
                         _fmt(r["hit_rate_nonflat"]), _fmt(r["path_skip_gain_pp"], 2),
                         "yes" if r["path_pct_pass_ok"] else "no", "yes" if GATE_SPEC.unit_passes(r) else "no"]
                        for r in rows]) + [""]

    sweep = {(r["unit"], int(r["clusters"])): r for r in ctx.out["sweep_rows"]}
    lines += ["## Cluster sweep (train size and coverage, calibration hit rule; reported)", ""]
    lines += _md_table(["unit", "K", "clusters used", "prototypes", "reduction ratio", "train served", "feasible",
                        "calib hit rate"],
                       [[f["unit"], int(f["clusters"]), int(f["clusters_used"]), int(f["n_prototypes"]),
                         _fmt(f["reduction_ratio"]), _fmt(f["train_served_fraction"]),
                         "yes" if sweep[(f["unit"], int(f["clusters"]))]["feasible"] else "no",
                         _fmt(sweep[(f["unit"], int(f["clusters"]))]["calib_hit_rate"])]
                        for f in ctx.out["fit_rows"]]) + [""]

    sizes = {r["unit"]: int(r["n_kept"]) for r in ctx.out["reference_rows"]}
    lines += ["## Held-out live arms against idea 32's condensed set (test fold; reported)", ""]
    table: List[List[Any]] = []
    for unit, arms in heldout.items():
        for arm_name, summary in arms.items():
            for solver_arm, a in summary.items():
                table.append([unit, f"idea 32 condensed ({sizes[unit]})" if arm_name == REFERENCE else f"K={arm_name}",
                              solver_arm, int(a["n_nonflat"]), int(a["hits_nonflat"]), _fmt(a["precision_nonflat"]),
                              _fmt(a["hit_rate_nonflat"]), int(a["parity_mismatches"])])
    lines += _md_table(["unit", "prototype set", "arm", "n_nonflat", "hits (non-flat)", "precision (non-flat)",
                        "hit rate (non-flat)", "parity mismatches"], table) + [""]

    lines += ["## Path replay (chosen K; gated through path skip gain and % frames)", ""]
    path_out = [[unit, r["path"], r["arm"], int(r["frames"]), _fmt(r["skip_rate"]), _fmt(r["mean_rho_nonflat"]),
                 _fmt(r["pct_frames_pass"], 2)] for unit, prow in path_tables.items() for r in prow]
    if path_out:
        lines += _md_table(["unit", "path", "arm", "frames", "skip rate", "mean rho (non-flat)",
                            "% frames rho >= 0.97"], path_out)
    else:
        lines.append("(no path rows)")
    lines += ["", f"Units: {len(rows)} (expected {expected}). Sweep {ctx.p['cluster_values']}, vote k {VOTE_K}, "
                  f"graph neighbours {GRAPH_NEIGHBOURS}.", ""]
    report_path = ctx.stage_dir / "reports" / "kmedoids_prototype_summary.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report_path


def gate_stage(name: str = "gate") -> Stage:
    def fn(ctx: Context):
        expected = len(ctx.p["seeds"]) * len(SPLITS)
        radius_missing = bool(ctx.out["radius_map_missing"])
        rows: List[Dict[str, Any]] = []
        heldout: Dict[str, Dict[str, Dict[str, Any]]] = {}
        path_tables: Dict[str, List[Dict[str, Any]]] = {}
        for u in ctx.out["units"]:
            unit = u["unit"]
            chosen = ctx.out["chosen"][unit]
            heldout[unit] = {arm: {str(r["arm"]): r for r in _read_rows(path)}
                             for arm, path in ctx.out["heldout"][unit].items()}
            knn = heldout[unit][str(chosen["clusters"])].get("knn_proto")
            if knn is None:
                raise fc.StepFailed(f"{unit}: heldout_summary.csv lacks the knn_proto row")
            path_tables[unit] = _read_rows(ctx.out["paths"][unit])
            gain, pct_ok = (None, False) if radius_missing else path_gate(path_tables[unit])
            rows.append({"unit": unit, "clusters": chosen["clusters"], "n_prototypes": chosen["n_prototypes"],
                         "precision_nonflat": _num(knn["precision_nonflat"]),
                         "hit_rate_nonflat": _num(knn["hit_rate_nonflat"]),
                         "path_skip_gain_pp": _num(gain), "path_pct_pass_ok": bool(pct_ok)})

        if radius_missing:
            _report(ctx, rows, "INCOMPLETE -- the radius_map baseline is missing", expected, heldout, path_tables)
            raise Incomplete("the radius-map baseline is missing: nosp_validity_heatmap.exe is not built "
                             "(owner: plane-validity-radius-heatmap); the path criterion needs the radius_map arm")

        result = GATE_SPEC.evaluate(rows, expected=expected)
        verdict_line = f"{result.verdict} -- {result.passed}/{result.total} units pass (expected {expected} units)"
        report_path = _report(ctx, rows, verdict_line, expected, heldout, path_tables)

        if ctx.mode == "full":
            # Evidence copy. Quick runs never publish.
            EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copy2(report_path, EVIDENCE_DIR / report_path.name)
            for r in rows:
                arm = str(r["clusters"])
                shutil.copy2(ctx.out["heldout"][r["unit"]][arm], EVIDENCE_DIR / f"{r['unit']}_heldout_summary.csv")
                shutil.copy2(ctx.out["paths"][r["unit"]], EVIDENCE_DIR / f"{r['unit']}_paths_summary.csv")

        for key, column in (("min_precision_nonflat", "precision_nonflat"), ("min_hit_rate_nonflat", "hit_rate_nonflat"),
                            ("min_path_skip_gain_pp", "path_skip_gain_pp")):
            values = [r[column] for r in rows if r[column] is not None]
            if values:
                ctx.metrics[key] = min(values)
        ctx.metrics["mean_prototypes_chosen"] = sum(r["n_prototypes"] for r in rows) / len(rows)
        ctx.metrics["units_measured"] = float(len(rows))

        decision = ctx.decide_gate(result, report=report_path.relative_to(ctx.root).as_posix(),
                                   note=f"gate rows: {len(rows)}")
        return {"gate_rows": rows, **decision}
    return Stage(name, fn, "PASS/FAIL on the k-medoids gate over every seed x split (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    gate_spec=GATE_SPEC,
    params=PARAMS,
    stages=[dataset_stage(), cluster_stage(), calibrate_stage(), heldout_stage(), paths_stage(), gate_stage()],
)

if __name__ == "__main__":
    PIPE.main()
