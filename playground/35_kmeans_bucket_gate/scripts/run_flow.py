"""
Idea 35 -- k-means bucket gate (decide per bucket, at scene start, whether Model D runs at all).
Plan: .ignore/implementation/plan_kmeans_bucket_gate.md (Stage 3 Items 2-3, section 7).
BUILT, NOT RUN: implementation only. Nothing here has been compiled or executed.

  run_all.bat             full run: reads idea 34's full outputs (read-only), fit, bench S01-S10, summary. LONG.
  run_all.bat --quick     smoke run: reads idea 34's quick outputs, S01 S03 S08 (held S08). Wiring only, never a verdict.
  run_all.bat --list      list the stages

Stages (the engine numbers the output folders 01_build_check ... 05_summary):

  build_check   kbg_fit.exe and kbg_bench.exe exist, configs present
  inputs_check  idea 34's <mode> outputs exist (read-only). Gate 0 ended idea 34 -> Incomplete "no model to gate"
  fit           kbg_fit: fits the gate on train.nospdsb only (never heldout.nospdsb)
  bench         kbg_bench: E0, E2_s<i>, G_s<i>, C1_s<i>, C2_s<i> on the P_E workloads, with the deployed ONNX files
  summary       parity, ONNX-after-start, cross-check against idea 34's bench.csv, the declared gate
                (the one deciding stage) + reports/summary.md

Every number that reaches the gate is read from a binary's output (kbg_fit, kbg_bench running the deployed ONNX).
Python only pools those numbers (PLAYGROUND_RULES.md rule 9). No random numbers, no stand-in models.
"""
from __future__ import annotations

import csv
import json
import math
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402

FIT_EXE = "kbg_fit.exe"
BENCH_EXE = "kbg_bench.exe"
IDEA34 = IDEA.parent / "34_directional_scene_buckets"        # read only: never edited
IDEA34_OUT = fc.OUTPUT / "34_directional_scene_buckets"        # read only: idea 34's outputs
SCENES = IDEA34 / "configs" / "scenes.json"                    # idea 34's scene file, read only
GATE_CFG = IDEA / "configs" / "gate.json"
EVIDENCE_DIR = fc.REPO / ".ignore" / "benchmark_results" / "kmeans_bucket_gate"
SEED_SETS = {"full": [0, 1, 2], "quick": [0]}
HELD_FULL = "S08,S09,S10"
TRAIN_FULL = "S01,S02,S03,S04,S05,S06,S07"
TIER_NAME = {0: "T0", 1: "T1", 2: "T2"}
BUCKETS_PER_SCENE = 6
TRIVIAL_NOTE = ("PASS is trivial: Model D has almost no gain to lose, so skipping it costs nothing.")
ONE_GLOBAL_NOTE = "a single global decision does as well; clustering adds nothing."
SHUFFLED_NOTE = "shuffled tiers do as well."
DECIDE_REFERENCE_MS = 0.1

# ---- the gate, declared in code before any result exists (PLAYGROUND_RULES.md rule 4) ------------------
GATE_MIN_SKIP_RATE = 0.30
GATE_POOLED_RAY_WORSE = 0.01       # G pooled over the held-out scenes vs E2 (ratio of sums)
GATE_UNIT_WORSE = 0.01             # per held-out scene, G vs E0: ray and cull each
REVIEW_C1_NEAR_G = 0.0025          # C1 pooled ray within 0.25 % of G -> REVIEW note

GATE = (
    "PASS when, on the held-out scenes S08, S09 and S10, the k-means gate (G, the mean over the three Model D "
    "seeds) avoids running Model D on at least 30 % of the 18 held-out buckets, its mean composite ray cost "
    "pooled over the three scenes is no more than 1 % worse than always running Model D (E2, same seeds), and "
    "on every held-out scene G's mean composite ray cost and mean culling cost are each no more than 1 % worse "
    "than static SAH (E0)."
)

GATE_SPEC = GateSpec(
    quantifier="every", unit="held-out scene",
    criteria=(Criterion("pooled_skip_rate", ">=", GATE_MIN_SKIP_RATE),
              Criterion("pooled_ray_worse_vs_e2", "<=", GATE_POOLED_RAY_WORSE),
              Criterion("ray_worse_vs_e0", "<=", GATE_UNIT_WORSE),
              Criterion("cull_worse_vs_e0", "<=", GATE_UNIT_WORSE)),
    quantifier_phrase="on every held-out scene", min_units=3,
    baseline="E2 (always run Model D, same seeds) and E0 (static SAH, BuildDefaultSAH for every face)",
    # Honest declaration: an all-T2 gate is exactly E2, so the baseline is nested in the gate's choices.
    baseline_nested=True, model_scored=True,
    notes="pooled_skip_rate = sum(T0 + T1 buckets, seed mean, over the held-out scenes) / (6 * scenes); "
          "pooled_ray_worse_vs_e2 = ratio of sums of G over E2 minus 1; ray_worse_vs_e0 / cull_worse_vs_e0 = "
          "G / E0 - 1 per scene. G and E2 per scene = mean over seeds. Repeated on every row.")


# ---- helpers ------------------------------------------------------------------------------------------------

def _ids(text: str) -> List[str]:
    return [i for i in str(text).split(",") if i]


def _read_csv(path: Path) -> List[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _load_json(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise fc.StepFailed(f"missing {path.name}: the binary wrote no such file")
    return json.loads(path.read_text(encoding="utf-8"))


def _fit_exe() -> Path:
    return fc.BIN / FIT_EXE


def _bench_exe() -> Path:
    return fc.BIN / BENCH_EXE


def _pose_args(p: Dict[str, Any]) -> List[Any]:
    return ["--directions", p["directions"], "--gridM", p["grid_m"],
            "--eval-directions", p["eval_directions"], "--eval-gridM", p["eval_grid_m"]]


def _mean_all(values: Sequence[float]) -> float:
    """Mean of values, NaN when any value is not finite (a missing cost is never averaged away)."""
    vals = [float(v) for v in values]
    if not vals or not all(math.isfinite(v) for v in vals):
        return float("nan")
    return sum(vals) / len(vals)


def _mean(values: Sequence[float]) -> float:
    """Mean over the finite values (used only for optional timing keys, which may be absent)."""
    vals = [float(v) for v in values if math.isfinite(float(v))]
    return sum(vals) / len(vals) if vals else float("nan")


def _ratio(num: float, den: float) -> float:
    return num / den - 1.0 if den > 0 and math.isfinite(num) else float("nan")


def _pct(v: float) -> str:
    return "n/a" if not math.isfinite(v) else f"{100.0 * v:+.2f} %"


def _f(v: float, nd: int = 2) -> str:
    return "n/a" if not math.isfinite(v) else f"{v:.{nd}f}"


# ---- stale-input guard: digests of idea 34's inputs, per mode, recorded in Params --------------------------

def _input_files(mode: str) -> Dict[str, Path]:
    root = IDEA34_OUT / mode
    files = {"train_dsb": root / "02_collect_train_variants" / "train.nospdsb",
             "benchmark_dsb": root / "03_collect_benchmark" / "benchmark.nospdsb",
             "heldout_dsb": root / "03_collect_benchmark" / "heldout.nospdsb",
             "bench_csv34": root / "07_bench" / "bench" / "bench.csv"}
    for s in SEED_SETS[mode]:
        files[f"onnx_seed{s}"] = root / "06_export" / f"model_d_seed{s}.onnx"
    return files


def _input_digests(mode: str) -> Dict[str, str]:
    """sha256 per input at import (missing file = empty string). A re-run of idea 34 changes these,
    which changes the Params fingerprint and so invalidates this flow's resume state."""
    return {k: (fc.sha256_file(p) if p.is_file() else "") for k, p in sorted(_input_files(mode).items())}


INPUT_SHA = {m: _input_digests(m) for m in SEED_SETS}


# ---- 01 build_check -------------------------------------------------------------------------------------------

def build_check_stage(name: str = "build_check") -> Stage:
    def fn(ctx: Context):
        S.require_binary(FIT_EXE, "playground idea 35 (kbg_fit)")
        S.require_binary(BENCH_EXE, "playground idea 35 (kbg_bench)")
        for f in (SCENES, GATE_CFG):
            if not f.is_file():
                raise Incomplete(f"missing {f}")
        return {"fit_exe": str(_fit_exe()), "bench_exe": str(_bench_exe())}
    return Stage(name, fn, "kbg_fit / kbg_bench present, scenes.json and configs/gate.json present")


# ---- 02 inputs_check ------------------------------------------------------------------------------------------

def inputs_check_stage(name: str = "inputs_check") -> Stage:
    def fn(ctx: Context):
        v34 = IDEA34_OUT / ctx.mode / "verdict.json"
        if v34.is_file():
            v = _load_json(v34)
            if v.get("verdict") == "FAIL" and "NOTHING TO LEARN" in str(v.get("detail", "")):
                raise Incomplete("no model to gate: idea 34 ended at Gate 0 (NOTHING TO LEARN), so no ONNX "
                                 f"model exists in {IDEA34_OUT / ctx.mode}. This is not a FAIL of idea 35.")
        files = _input_files(ctx.mode)
        missing = [str(p) for p in files.values() if not p.is_file()]
        if missing:
            raise Incomplete("directional-scene-buckets-run: idea 34's " + ctx.mode + " outputs are missing "
                             f"({len(missing)} file(s), first: {missing[0]}). Run idea 34 in this mode first "
                             "(playground\\34_directional_scene_buckets\\run_all.bat"
                             + (" --quick" if ctx.mode == "quick" else "") + ").")
        return {"train_dsb": str(files["train_dsb"]), "heldout_dsb": str(files["heldout_dsb"]),
                "benchmark_dsb": str(files["benchmark_dsb"]), "bench_csv34": str(files["bench_csv34"]),
                "onnx_models": [str(files[f"onnx_seed{s}"]) for s in SEED_SETS[ctx.mode]]}
    return Stage(name, fn, "idea 34 outputs for this mode present (read only); Gate 0 end -> Incomplete")


# ---- 03 fit ---------------------------------------------------------------------------------------------------

def fit_stage(name: str = "fit") -> Stage:
    def fn(ctx: Context):
        out = ctx.stage_dir
        # Only the training dataset is passed: kbg_fit never receives heldout.nospdsb.
        fc.run([_fit_exe(), "--train", ctx.out["train_dsb"], "--config", GATE_CFG, "--grid", ctx.p["grid"],
                "--out-dir", out], cwd=fc.REPO, log=out / "fit.log")
        needed = ("gate.nospkbg", "gate_k1.nospkbg", "calibration.csv", "calibration_k1.csv",
                  "clusters.csv", "calibration.json")
        for f in needed:
            if not (out / f).is_file():
                raise fc.StepFailed(f"{FIT_EXE} exited 0 but wrote no {f}")
        cal = _load_json(out / "calibration.json")
        for key in ("any_feasible", "control_any_feasible", "train_rows"):
            if key not in cal:
                raise fc.StepFailed(f"calibration.json has no '{key}'")
        ctx.metrics["any_feasible"] = 1.0 if cal["any_feasible"] else 0.0
        ctx.metrics["control_any_feasible"] = 1.0 if cal["control_any_feasible"] else 0.0
        return {"fit_dir": str(out), "gate": str(out / "gate.nospkbg"), "gate_k1": str(out / "gate_k1.nospkbg"),
                "calibration_json": str(out / "calibration.json"), "calibration_csv": str(out / "calibration.csv"),
                "clusters_csv": str(out / "clusters.csv"), "any_feasible": bool(cal["any_feasible"]),
                "control_any_feasible": bool(cal["control_any_feasible"]), "train_rows": int(cal["train_rows"])}
    return Stage(name, fn, "kbg_fit: calibrated gate G (k-means, leave-one-base-out) and control C1 (k = 1)")


# ---- 04 bench -------------------------------------------------------------------------------------------------

def bench_stage(name: str = "bench") -> Stage:
    def fn(ctx: Context):
        import predict_onnx as po  # _shared: the ONNX's bound training dataset (as idea 34)

        p = ctx.p
        out = ctx.stage_dir / "bench"
        ids = f"{p['bench_train_ids']},{p['bench_held_out_ids']}"
        models = ctx.out["onnx_models"]
        cmd: List[Any] = [_bench_exe(), "--scenes", SCENES, "--ids", ids,
                          "--gate", ctx.out["gate"], "--control", ctx.out["gate_k1"],
                          "--model", ",".join(models), "--out", out, "--repo-root", fc.REPO,
                          *_pose_args(p), "--parity-rays", p["parity_rays"], "--parity-frusta", p["parity_frusta"]]
        proc = fc.run(cmd, cwd=fc.REPO, log=ctx.stage_dir / "bench.log", ok_codes=(0, 2, 5))
        if proc.returncode == 2:
            raise fc.StepFailed("kbg_bench exit 2: an exported ONNX model or the gate file is missing or "
                                "unloadable (see bench.log)")
        if proc.returncode == 5:
            raise fc.StepFailed("kbg_bench exit 5: oracle parity below 100 % (closest hit or culled set differs "
                                "from brute force); the numbers are not trustworthy (see bench.md)")
        for f in ("bench.csv", "bench.json", "bench.md", "bench_timing.json"):
            if not (out / f).is_file():
                raise fc.StepFailed(f"kbg_bench wrote no {f}")
        eval_sha = fc.sha256_file(Path(ctx.out["heldout_dsb"]))
        n_rows = len(_read_csv(out / "bench.csv"))
        prov = []
        for m in models:
            mp = Path(m)
            prov.append({"csv": str(out / "bench.csv"), "onnx": str(mp), "mode": "kbg_scene_start_v1",
                         "rows": n_rows, "model_sha256": fc.sha256_file(mp),
                         "train_dataset_sha256": po.train_dataset_sha(mp), "eval_dataset_sha256": eval_sha})
        return {"bench_dir": str(out), "bench_csv": str(out / "bench.csv"), "bench_json": str(out / "bench.json"),
                "prediction_provenance": prov}
    return Stage(name, fn, "kbg_bench with the deployed ONNX files: E0, E2, G, C1, C2 on P_E, oracle parity")


# ---- 05 summary (the deciding stage) --------------------------------------------------------------------------

class Bench:
    """Index over bench.csv: 'all' rows per (scene, entrant), and per-face rows."""

    def __init__(self, rows: List[Dict[str, str]]):
        self.all: Dict[Tuple[str, str], Dict[str, str]] = {}
        self.faces: Dict[Tuple[str, str], Dict[str, Dict[str, str]]] = {}
        for r in rows:
            key = (r["scene"], r["entrant"])
            if r["face"] == "all":
                self.all[key] = r
            else:
                self.faces.setdefault(key, {})[r["face"]] = r

    def row(self, scene: str, entrant: str) -> Dict[str, str]:
        r = self.all.get((scene, entrant))
        if r is None:
            raise fc.StepFailed(f"bench.csv has no 'all' row for {entrant} on {scene}")
        return r

    def val(self, scene: str, entrant: str, col: str) -> float:
        return float(self.row(scene, entrant)[col])

    def face_val(self, scene: str, entrant: str, face: int, col: str) -> float:
        r = self.faces.get((scene, entrant), {}).get(str(face))
        if r is None:
            raise fc.StepFailed(f"bench.csv has no face {face} row for {entrant} on {scene}")
        return float(r[col])

    def tiers(self, scene: str, entrant: str) -> List[int]:
        """Tier per face (0 T0, 1 T1, 2 T2) from the tier column of the face rows; the face rows must sum
        to the per-scene t0 / t1 / t2 counts."""
        faces = self.faces.get((scene, entrant), {})
        if sorted(faces) != [str(f) for f in range(BUCKETS_PER_SCENE)]:
            raise fc.StepFailed(f"bench.csv: {entrant} on {scene} has face rows {sorted(faces)}, expected 0..5")
        tiers = []
        for f in range(BUCKETS_PER_SCENE):
            t = faces[str(f)]["tier"]
            if t not in ("0", "1", "2"):
                raise fc.StepFailed(f"bench.csv: {entrant} face {f} on {scene} has tier {t!r}, expected 0, 1 or 2")
            tiers.append(int(t))
        totals = [int(float(self.row(scene, entrant)[c])) for c in ("t0", "t1", "t2")]
        sums = [sum(1 for t in tiers if t == k) for k in range(3)]
        if sums != totals:
            raise fc.StepFailed(f"bench.csv: {entrant} on {scene}: face tiers {sums} do not sum to the "
                                f"'all' row {totals}")
        return tiers

    def outside_radius(self, scene: str, entrant: str) -> int:
        """Buckets of the scene that fell outside every cluster radius (outside_radius column of the face rows)."""
        faces = self.faces.get((scene, entrant), {})
        return sum(1 for r in faces.values() if r["outside_radius"] == "1")

    def skip_count(self, scene: str, entrant: str) -> int:
        return sum(1 for t in self.tiers(scene, entrant) if t < 2)


def _family(B: Bench, scene: str, prefix: str, seeds: Sequence[int], tiered: bool) -> Dict[str, float]:
    ents = [f"{prefix}_s{k}" for k in seeds]
    out = {"ray": _mean_all([B.val(scene, e, "c_ray") for e in ents]),
           "cull": _mean_all([B.val(scene, e, "c_cull") for e in ents])}
    if tiered:
        out["skip"] = _mean_all([B.skip_count(scene, e) for e in ents])
    return out


def _gate_rows(B: Bench, held: Sequence[str], seeds: Sequence[int], prefix: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    per = {s: _family(B, s, prefix, seeds, True) for s in held}
    e2 = {s: _family(B, s, "E2", seeds, False) for s in held}
    e0 = {s: {"ray": B.val(s, "E0", "c_ray"), "cull": B.val(s, "E0", "c_cull")} for s in held}
    skip_sum = sum(per[s]["skip"] for s in held)
    info: Dict[str, Any] = {
        "per": per, "e2": e2, "e0": e0, "skip_sum": skip_sum,
        "pooled_skip": skip_sum / (BUCKETS_PER_SCENE * len(held)),
        "ray_sum": sum(per[s]["ray"] for s in held),
        "e2_sum": sum(e2[s]["ray"] for s in held),
        "e0_sum": sum(e0[s]["ray"] for s in held)}
    info["pooled_ray_e2"] = _ratio(info["ray_sum"], info["e2_sum"])
    rows = [{"unit": s, "pooled_skip_rate": info["pooled_skip"],
             "pooled_ray_worse_vs_e2": info["pooled_ray_e2"],
             "ray_worse_vs_e0": _ratio(per[s]["ray"], e0[s]["ray"]),
             "cull_worse_vs_e0": _ratio(per[s]["cull"], e0[s]["cull"])} for s in held]
    return rows, info


def _check_onnx_after_start(bj: Dict[str, Any]) -> None:
    bad = []
    for sc in bj.get("scenes", []):
        for e in sc.get("entrants", []):
            v = e.get("onnx_calls_after_start")
            if v is None:
                if not str(e.get("id", "")).startswith("E0"):
                    raise fc.StepFailed(f"bench.json: {e.get('id')} on {sc.get('id')} has no onnx_calls_after_start")
                continue
            if int(v) != 0:
                bad.append(f"{e.get('id')} on {sc.get('id')}: {v}")
    if bad:
        raise fc.StepFailed("ONNX call(s) after scene start (acceptance 7): " + "; ".join(bad[:5]))


def _check_against_idea34(rows: List[Dict[str, str]], path34: Path, seeds: Sequence[int]) -> Dict[str, Any]:
    """E0 and E2_s<i> rows must equal idea 34's bench.csv on c_ray and c_cull within 1e-9 relative."""
    ref: Dict[Tuple[str, str, str], Tuple[float, float]] = {}
    for r in _read_csv(path34):
        ref[(r["scene"], r["entrant"], r["face"])] = (float(r["c_ray"]), float(r["c_cull"]))
    worst, n = 0.0, 0
    for r in rows:
        e = r["entrant"]
        if e != "E0" and not e.startswith("E2_s"):
            continue
        key = (r["scene"], e, r["face"])
        if key not in ref:
            raise fc.StepFailed("the comparison is no longer against the real idea 34: "
                                f"{key} has no row in {path34}")
        for col, want in zip(("c_ray", "c_cull"), ref[key]):
            got = float(r[col])
            scale = max(abs(got), abs(want))
            diff = abs(got - want) / scale if scale > 0 else 0.0
            if not diff <= 1e-9:
                raise fc.StepFailed("the comparison is no longer against the real idea 34: "
                                    f"{key} {col} = {got} here, {want} in {path34}")
            worst = max(worst, diff)
        n += 1
    if n == 0:
        raise fc.StepFailed("no E0 / E2 rows to compare with idea 34")
    have = {f"E2_s{k}" for k in seeds}
    if not have <= {r["entrant"] for r in rows}:
        raise fc.StepFailed(f"bench.csv lacks E2 rows for seeds {sorted(have)}")
    return {"rows": n, "max_rel_diff": worst}


def _timing(timing: Dict[str, Any], scene: str, entrant: str, key: str) -> float:
    for sc in timing.get("scenes", []):
        if sc.get("id") != scene:
            continue
        for e in sc.get("entrants", []):
            if e.get("id") == entrant and key in e:
                return float(e[key])
    return float("nan")


def summary_stage(name: str = "summary") -> Stage:
    def fn(ctx: Context):
        p = ctx.p
        seeds = [int(s) for s in p["seeds"]]
        held = _ids(p["bench_held_out_ids"])
        train = _ids(p["bench_train_ids"])
        bench_dir = Path(ctx.out["bench_dir"])
        rows = _read_csv(bench_dir / "bench.csv")
        bj = _load_json(bench_dir / "bench.json")
        timing = _load_json(bench_dir / "bench_timing.json")
        par = bj.get("parity_total") or {}
        if not par.get("full"):
            raise fc.StepFailed(f"oracle parity {par}: not 100 %")
        _check_onnx_after_start(bj)
        ref = _check_against_idea34(rows, Path(ctx.out["bench_csv34"]), seeds)
        decide_p99 = max((float(sc["decide_p99_ms"]) for sc in timing.get("scenes", []) if "decide_p99_ms" in sc),
                         default=float("nan"))
        if not math.isfinite(decide_p99):
            raise fc.StepFailed("bench_timing.json has no decide_p99_ms")

        B = Bench(rows)
        g_rows, g = _gate_rows(B, held, seeds, "G")
        result = GATE_SPEC.evaluate(g_rows, expected=len(held))
        c1_rows, c1 = _gate_rows(B, held, seeds, "C1")
        c1_result = GATE_SPEC.evaluate(c1_rows, expected=len(held))
        c2_rows, c2 = _gate_rows(B, held, seeds, "C2")
        c2_result = GATE_SPEC.evaluate(c2_rows, expected=len(held))

        e2_reduction = -_ratio(g["e2_sum"], g["e0_sum"])     # 1 - E2 / E0, pooled over held-out
        n_buckets = BUCKETS_PER_SCENE * len(held)

        # ---- mandatory REVIEW notes (declared before results) ----
        review: List[str] = []
        if ctx.mode == "full":
            if math.isfinite(e2_reduction) and e2_reduction < 0.01:
                review.append(f"REVIEW: {TRIVIAL_NOTE}")
            if c1_result.verdict == "PASS" and abs(_ratio(c1["ray_sum"], g["ray_sum"])) <= REVIEW_C1_NEAR_G:
                review.append(f"REVIEW: {ONE_GLOBAL_NOTE}")
            if c2_result.verdict == "PASS":
                review.append(f"REVIEW: {SHUFFLED_NOTE}")
        review.append(f"REVIEW: {n_buckets} buckets from {len(held)} scenes; one bucket moves the skip rate by "
                      f"{100.0 / n_buckets:.1f} percentage points.")

        def put(key: str, value: float) -> None:
            if math.isfinite(value):
                ctx.metrics[key] = float(value)

        put("pooled_skip_rate_G", g["pooled_skip"])
        put("pooled_ray_worse_vs_e2_G", g["pooled_ray_e2"])
        put("e2_reduction_vs_e0_heldout", e2_reduction)
        put("decide_p99_ms_max", decide_p99)

        # ---- report ----
        report = ctx.root / "reports" / "summary.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        fit_info = ctx.out
        cal = _load_json(Path(ctx.out["calibration_json"]))
        lines: List[str] = [f"# Idea 35 summary ({ctx.mode} run): k-means bucket gate", ""]
        if ctx.mode == "full":
            lines += [f"**Verdict (declared gate): {result.verdict}.** {result.detail}", ""]
        else:
            lines += ["**Verdict:** not stated. A quick run is a smoke test of the wiring (rule 5), never a result.", ""]
        lines += [f"Gate: {GATE}", "",
                  f"Fit: any_feasible = {fit_info['any_feasible']}, control C1 (k = 1) any_feasible = "
                  f"{fit_info['control_any_feasible']}, train rows = {fit_info['train_rows']}.", "",
                  "## Held-out scenes (gated; G, E2 and E0 per scene; G and E2 = seed mean)", "",
                  "| scene | G C_ray | E2 C_ray | E0 C_ray | G vs E0 ray | G vs E0 cull | G skipped (of 6) | row meets every criterion |",
                  "|---|---:|---:|---:|---:|---:|---:|---|"]
        for r in g_rows:
            s = r["unit"]
            lines.append(f"| {s} | {g['per'][s]['ray']:.6f} | {g['e2'][s]['ray']:.6f} | {g['e0'][s]['ray']:.6f} | "
                         f"{_pct(r['ray_worse_vs_e0'])} | {_pct(r['cull_worse_vs_e0'])} | "
                         f"{g['per'][s]['skip']:.2f} | {'yes' if GATE_SPEC.unit_passes(r) else 'no'} |")
        lines += ["", f"Pooled over the held-out scenes (ratio of sums): skip rate {g['pooled_skip']:.4f} "
                      f"({g['skip_sum']:.2f} of {n_buckets} buckets, seed mean; gate needs >= {GATE_MIN_SKIP_RATE:.2f}); "
                      f"G vs E2 ray {_pct(g['pooled_ray_e2'])} (gate needs <= {100 * GATE_POOLED_RAY_WORSE:.0f} %); "
                      f"E2 vs E0 ray {_pct(-e2_reduction)}, i.e. a pooled reduction of {100.0 * e2_reduction:.2f} %.", ""]

        lines += ["## Controls and the other arms (held-out, pooled)", "",
                  "| arm | skip rate | ray vs E2 (pooled) | ray vs E0 (pooled) | meets the declared gate |",
                  "|---|---:|---:|---:|---|"]
        for arm, info, res in (("G (k-means)", g, result), ("C1 (single global decision, k = 1)", c1, c1_result),
                               ("C2 (shuffled tiers)", c2, c2_result)):
            verdict_txt = res.verdict if ctx.mode == "full" else "not stated (quick)"
            lines.append(f"| {arm} | {info['pooled_skip']:.4f} | {_pct(info['pooled_ray_e2'])} | "
                         f"{_pct(_ratio(info['ray_sum'], info['e0_sum']))} | {verdict_txt} |")
        lines += ["", "Chosen calibration row (kbg_fit calibration.json, chosen):", "", "```json",
                  json.dumps(cal.get("chosen"), indent=2), "```", ""]
        lines += ["## Tier counts per scene and face (G, per seed; T0 static, T1 centroid params, T2 Model D)", ""]
        for s in held + train:
            role = "held-out" if s in held else "train"
            tiers = {k: B.tiers(s, f"G_s{k}") for k in seeds}
            lines += [f"### {s} ({role})", "",
                      "| face | " + " | ".join(f"G seed {k}" for k in seeds) + " |",
                      "|---|" + "---|" * len(seeds)]
            for f in range(BUCKETS_PER_SCENE):
                lines.append(f"| {f} | " + " | ".join(TIER_NAME[tiers[k][f]] for k in seeds) + " |")
            for k in seeds:
                counts = [sum(1 for t in tiers[k] if t == x) for x in range(3)]
                lines.append(f"- G seed {k}: T0 {counts[0]}, T1 {counts[1]}, T2 {counts[2]}; "
                             f"outside_radius: {B.outside_radius(s, f'G_s{k}')}")
            lines.append("")

        lines += ["## What E2 achieved on the T0 and T1 buckets (per face, ray cost of the face's served tree)", "",
                  "| scene | G seed | face | G tier | E2 face C_ray | E0 face C_ray | E2 vs E0 |",
                  "|---|---:|---:|---|---:|---:|---:|"]
        for s in held + train:
            for k in seeds:
                tiers = B.tiers(s, f"G_s{k}")
                for f in range(BUCKETS_PER_SCENE):
                    if tiers[f] >= 2:
                        continue
                    e2f = B.face_val(s, f"E2_s{k}", f, "c_ray")
                    e0f = B.face_val(s, "E0", f, "c_ray")
                    lines.append(f"| {s} | {k} | {f} | {TIER_NAME[tiers[f]]} | {e2f:.6f} | {e0f:.6f} | "
                                 f"{_pct(_ratio(e2f, e0f))} |")
        lines.append("")

        lines += ["## ONNX calls, trees built and memory (seed mean; reference: E2 = 1 batched call and 6 trees)", "",
                  "| scene | entrant | ONNX calls | trees built | memory (bytes) |", "|---|---|---:|---:|---:|"]
        for s in held + train:
            for prefix in ("E0", "E2", "G", "C1", "C2"):
                ents = ["E0"] if prefix == "E0" else [f"{prefix}_s{k}" for k in seeds]
                calls = _mean_all([B.val(s, e, "onnx_calls") for e in ents])
                trees = _mean_all([B.val(s, e, "trees_built") for e in ents])
                mem = _mean_all([B.val(s, e, "memory_bytes") for e in ents])
                lines.append(f"| {s} | {prefix} | {_f(calls, 0)} | {_f(trees, 0)} | {_f(mem, 0)} |")
        lines.append("")

        lines += ["## Scene start breakdown vs E2 (ms, seed mean; wall clock, not deterministic)", "",
                  "| scene | entrant | static build | descriptor | gate | inference | workload | build |",
                  "|---|---|---:|---:|---:|---:|---:|---:|"]
        keys = ("static_build_ms", "descriptor_ms", "gate_ms", "inference_ms", "workload_ms", "build_ms")
        for s in held + train:
            for prefix in ("E2", "G"):
                cells = [_f(_mean([_timing(timing, s, f"{prefix}_s{k}", key) for k in seeds]), 3) for key in keys]
                lines.append(f"| {s} | {prefix} | " + " | ".join(cells) + " |")
        lines.append("")

        lines += ["## Train scenes: G vs E2 and G vs E0", "",
                  "| scene | skipped (of 6, seed mean) | G vs E2 ray | G vs E0 ray | G vs E0 cull |",
                  "|---|---:|---:|---:|---:|"]
        for s in train:
            gs = _family(B, s, "G", seeds, True)
            e2s = _family(B, s, "E2", seeds, False)
            e0r, e0c = B.val(s, "E0", "c_ray"), B.val(s, "E0", "c_cull")
            lines.append(f"| {s} | {gs['skip']:.2f} | {_pct(_ratio(gs['ray'], e2s['ray']))} | "
                         f"{_pct(_ratio(gs['ray'], e0r))} | {_pct(_ratio(gs['cull'], e0c))} |")
        lines.append("")

        lines += ["## Parity, decision latency and cross-check", "",
                  f"- oracle parity: ray {par.get('ray_ok')}/{par.get('ray_n')}, cull {par.get('cull_ok')}/{par.get('cull_n')}",
                  f"- ONNX calls after scene start: 0 for every entrant (checked)",
                  f"- BucketGate::Decide p99 (max over scenes): {decide_p99:.4f} ms, reference {DECIDE_REFERENCE_MS} ms "
                  f"({'within' if decide_p99 <= DECIDE_REFERENCE_MS else 'above'} the reference; reported, not gated)",
                  f"- E0 and E2 rows vs idea 34's bench.csv: {ref['rows']} rows compared, max relative difference "
                  f"{ref['max_rel_diff']:.3e} (limit 1e-9)", ""]

        lines += ["## Review notes", ""] if ctx.mode == "full" else \
                 ["## Review notes", "", "The conditional notes are evaluated only for a full run (rule 5). The "
                  "small-sample note always applies.", ""]
        lines += [f"- {n}" for n in review]
        lines += ["", "## Reported, not gated", "",
                  "- tier counts per scene and face, outside_radius count (above)",
                  "- ONNX calls and trees built vs 1 and 6; memory vs 7 trees (above)",
                  "- scene-start breakdown vs E2 (above)",
                  "- G vs E2 and G vs E0 on train scenes S01-S07 (above)",
                  "- per-tier cost: what E2 achieved on T0 and T1 buckets (above)",
                  "- the k sweep from calibration: see calibration.csv in the stage folder",
                  "- C1 and C2 controls (above)", ""]
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")

        if ctx.mode == "full":
            EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
            for src in (report, bench_dir / "bench.csv", bench_dir / "bench.md",
                        Path(ctx.out["calibration_csv"]), Path(ctx.out["clusters_csv"])):
                shutil.copyfile(src, EVIDENCE_DIR / src.name)
        note = "; ".join(review)
        return {**ctx.decide_gate(result, report="reports/summary.md", note=note),
                "summary_report": str(report), "gate_rows": g_rows}
    return Stage(name, fn, "declared gate over the held-out scenes (GateSpec) + reports/summary.md")


# ---- pipeline declaration -------------------------------------------------------------------------------------

PIPE = Pipeline(
    IDEA,
    gate=GATE,
    gate_spec=GATE_SPEC,
    params=Params(
        common=dict(parity_rays=64, parity_frusta=16),
        full=dict(grid="full", seeds=SEED_SETS["full"], directions=256, grid_m=32, eval_directions=1024,
                  eval_grid_m=64, bench_train_ids=TRAIN_FULL, bench_held_out_ids=HELD_FULL,
                  input_sha256=INPUT_SHA["full"]),
        quick=dict(grid="quick", seeds=SEED_SETS["quick"], directions=64, grid_m=16, eval_directions=64,
                   eval_grid_m=16, parity_rays=32, parity_frusta=8, bench_train_ids="S01,S03",
                   bench_held_out_ids="S08", input_sha256=INPUT_SHA["quick"]),
    ),
    stages=[build_check_stage(), inputs_check_stage(), fit_stage(), bench_stage(), summary_stage()],
)


def _main(argv: List[str]) -> int:
    introspect = "--list" in argv or "--describe-gate" in argv
    if not introspect and not (_fit_exe().is_file() and _bench_exe().is_file()):
        print(f"[playground] build not found: {_fit_exe()} / {_bench_exe()}", flush=True)
        print("[playground] build first:  cmake --build build --config Release --target kbg_fit kbg_bench",
              flush=True)
        return 2
    PIPE.main(argv)  # raises SystemExit with the verdict's exit code
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
