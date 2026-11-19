"""
Idea 80 - time idea 75's per-view root split over bvh-index again, with a clean A/A control, on the shared pipeline.
Plan: .ignore/implementation/plan_root_bvh_retime.md (sections 2 to 5).

Idea 77 passed 4/4 in time, but its A/A control read 0.989-0.994, because the control arm usually followed the same tree.
This flow repeats idea 77's recipe with every arm on its own copy of its tree, and an arm order in which two arms of one
tree are never timed back to back. The A/A control must now also have a ratio within 0.25 % of 1.

    build    cpp/build_tool.bat -> build-variants/x80/bin/nosp_x80_timer.exe, then its --self-check
    picks    per mesh, recomputed from idea 75's joined.npz; must equal idea 75's scores.json (else StepFailed)
    time     per mesh, cheapest first: disk check, the tool on the cap views, the counted parity check
    score    the A/A check first (Incomplete when noisy or biased), then the ratios and the reported columns
    summary  the gate (GateSpec) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
# Appended, not inserted: those folders hold a run_flow.py too, and this idea's own must win.
BAR_CORE_PATH = _playground / "73_direction_distance_table" / "scripts" / "bar_core.py"
KNN_CORE_PATH = _playground / "76_fair_knn_lookup" / "scripts" / "knn_core.py"
CLASSIFIER_CORE_PATH = _playground / "56_classifier_vs_sah" / "scripts" / "classifier_core.py"
TIMING_CORE_PATH = _playground / "77_root_bvh_timing" / "scripts" / "timing_core.py"
for _p in (BAR_CORE_PATH.parent, KNN_CORE_PATH.parent, CLASSIFIER_CORE_PATH.parent, TIMING_CORE_PATH.parent):
    if str(_p) not in sys.path:
        sys.path.append(str(_p))

import retime_core as R  # noqa: E402
import timing_core as T  # noqa: E402  (idea 77, pinned)
import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
import bar_core as BAR  # type: ignore # noqa: E402  (idea 73, frozen interface)
import knn_core as KNN  # type: ignore # noqa: E402  (idea 76, frozen interface)
import classifier_core as K  # type: ignore # noqa: E402  (idea 56: split_bootstrap_draws, ratio_ci)

CONFIG = IDEA / "configs" / "timing.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
MESHES: Tuple[str, ...] = tuple(CFG["meshes"])
TOOL = fc.REPO / "build-variants" / "x80" / "bin" / "nosp_x80_timer.exe"
UPSTREAM_72 = fc.OUTPUT / CFG["upstream_72"]["idea"] / CFG["upstream_72"]["run"] / CFG["upstream_72"]["stage_dir"]
UPSTREAM_75 = fc.OUTPUT / CFG["upstream_75"]["idea"] / CFG["upstream_75"]["run"]
MIN_FREE_GB = float(CFG["min_free_gb"])
RAYS_PER_VIEW = int(CFG["rays"]) ** 2

# Plan section 2, copied verbatim.
GATE = ("for every mesh (bunny, dragon_res4, dragon_res3, crytek_sponza), on the held-out unseen directions "
        "(cap_holdout): pooled median traversal time of idea 75's per-view pick / pooled median traversal time of "
        "the default SAH tree < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, and the same "
        "two conditions against plain bvh-index, with every arm traced from its own copy of its tree and two arms "
        "of one tree never timed back to back. An A/A control of two separate copies of the default SAH tree must "
        "have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, the verdict is "
        "INCOMPLETE, recorded BLOCKED.")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("ratio_vs_sah", "<", 1.0),
              Criterion("ci_upper_vs_sah", "<", 1.0),
              Criterion("ratio_vs_plain", "<", 1.0),
              Criterion("ci_upper_vs_plain", "<", 1.0)),
    quantifier_phrase="for every mesh (bunny, dragon_res4, dragon_res3, crytek_sponza)",
    min_units=4,
    model_scored=False,
    baseline="default SAH tree and plain bvh-index, timed on the same cap views and rays in the same rounds",
    notes="pooled median traversal time (ns, one thread, uncounted kernel) of idea 75's per-view pick over that of each "
          "baseline; the A/A control (two copies of one tree) is checked before the gate and ends the flow INCOMPLETE when "
          "its CI half-width exceeds 0.5 % or its ratio is more than 0.25 % from 1; counted-vs-time correlation, build "
          "time, break-even rays and bytes are "
          "reported beside the gate, never gated")
DECLARED = "Gate declared before any code or run (plan_root_bvh_retime.md section 2)"


# -- pure rules (tested without binaries) -----------------------------------------------------

def mesh_args(mesh: str) -> List[Any]:
    """The bunny is the tool's own SHA-checked default. Any other mesh is checked here, and passed by path."""
    entry = CFG["meshes"][mesh]
    if entry is None:
        return []
    path = fc.REPO / entry["path"]
    if not path.is_file():
        raise fc.StepFailed(f"{entry['path']} is missing")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != entry["sha256"]:
        raise fc.StepFailed(f"{entry['path']}: sha256 {digest}, expected {entry['sha256']}")
    return ["--mesh", path]


def mesh_missing_path(mesh: str) -> Optional[str]:
    entry = CFG["meshes"][mesh]
    if entry is None or (fc.REPO / entry["path"]).is_file():
        return None
    return str(entry["path"])


def ordered_meshes(names) -> List[str]:
    """Cheapest first, by the config's triangle counts (stable for ties)."""
    return sorted(names, key=lambda m: CFG["triangles"][m])


def check_free_space(free_bytes: float, min_free_gb: float, mesh: str) -> None:
    free_gb = free_bytes / float(1024 ** 3)
    if free_gb < min_free_gb:
        raise Incomplete(f"disk: {free_gb:.2f} GB free before {mesh}, below min_free_gb {min_free_gb:g}; stopped")


def check_pins(pins: Dict[str, Optional[str]], digests: Dict[str, str]) -> None:
    """A non-empty pin must equal the file's sha256 (else StepFailed). An empty pin is unfixed: INCOMPLETE, naming the
    digest to pin, so an unpinned import never reaches a verdict."""
    for path, want in pins.items():
        if want and digests.get(path) != want:
            raise fc.StepFailed(f"{path}: sha256 {digests.get(path)}, pinned {want}")
    unpinned = [f"{p} (sha256 {digests.get(p)})" for p, w in pins.items() if not w]
    if unpinned:
        raise Incomplete("imported files are not pinned in configs/timing.json: " + "; ".join(unpinned))


def verify_pinned_files() -> Dict[str, str]:
    """The sha256 of every imported file of another idea, checked against its pin. Run in `build` and again in `score`,
    because a resumed run skips `build`."""
    digests = {rel: fc.sha256_file(fc.REPO / rel) for rel in CFG["pins"] if (fc.REPO / rel).is_file()}
    missing = [rel for rel in CFG["pins"] if rel not in digests]
    if missing:
        raise Incomplete("imported files not present: " + ", ".join(missing))
    check_pins(CFG["pins"], digests)
    return digests


def check_aa(scores: Dict[str, Dict[str, Any]], half_width_max: float, ratio_max: float) -> None:
    """The A/A control before the gate: Incomplete (recorded BLOCKED), naming every mesh whose CI is too wide or whose
    ratio is too far from 1."""
    problems = [T.aa_problem(mesh, s["aa_ci_lower"], s["aa_ci_upper"], half_width_max)
                or R.aa_ratio_problem(mesh, s["aa_ratio"], ratio_max) for mesh, s in scores.items()]
    found = [p for p in problems if p is not None]
    if found:
        raise Incomplete("; ".join(found))


def check_picks_against_scores(mesh: str, recomputed: Dict[str, float], stored: Dict[str, float], tolerance: float) -> None:
    for name, value in recomputed.items():
        if not T.picks_match(value, stored[name], tolerance):
            raise fc.StepFailed(f"{mesh}: recomputed {name} {value!r} differs from idea 75's scores.json "
                                f"{stored[name]!r} by more than {tolerance:g}; the picks are not idea 75's")


def check_parity(mesh: str, arm: str, counted: np.ndarray, recorded: np.ndarray, tolerance: float) -> float:
    err = T.parity_error(counted, recorded)
    if not T.parity_ok(err, tolerance):
        raise fc.StepFailed(f"{mesh}: counted pass of arm {arm} differs from the recorded cost by {err!r} "
                            f"(worst view), above {tolerance:g}; the tool and the record do not count the same tree")
    return err


def priced_matrix(joined: np.ndarray, plain: np.ndarray) -> np.ndarray:
    """What idea 75's tuning and prediction see: a rejected plane costs plain bvh-index."""
    return np.where(np.isfinite(joined), joined, np.asarray(plain, np.float64)[:, None])


def pick_costs(joined: np.ndarray, plain: np.ndarray, rows: np.ndarray, picks: np.ndarray) -> np.ndarray:
    chosen = joined[rows, picks]
    return np.where(np.isfinite(chosen), chosen, np.asarray(plain, np.float64)[rows])


def _fmt(v: Any, digits: int = 6) -> str:
    if isinstance(v, float) and math.isinf(v):
        return "never"
    return f"{v:.{digits}f}" if isinstance(v, (int, float)) and math.isfinite(v) else "n/a"


def _num(v: Any) -> float:
    return float(v) if v is not None and math.isfinite(float(v)) else float("nan")


# -- stages -----------------------------------------------------------------------------------

def build_stage() -> Stage:
    def fn(ctx: Context):
        digests = verify_pinned_files()
        proc = fc.run([IDEA / "cpp" / "build_tool.bat"], log=ctx.stage_dir / "build_tool.log", ok_codes=(0, 2))
        if proc.returncode == 2:  # the bat's own code for a missing toolchain piece (vcvars64, cmake or ninja)
            tail = ((proc.stdout or "") + (proc.stderr or "")).strip().splitlines()
            raise Incomplete(f"cpp/build_tool.bat: toolchain missing: {tail[-1] if tail else 'no message'}")
        if not TOOL.is_file():
            raise Incomplete(f"{TOOL.name} was not produced by cpp/build_tool.bat; nothing can be timed without it")
        # A real check of the join and of the arm order rule before anything is measured (built-in mesh, no data).
        fc.run([TOOL, "--self-check", "--bucket", CFG["bucket"], "--bins", CFG["bins"]],
               log=ctx.stage_dir / "self_check.log")
        return {"tool": TOOL.relative_to(fc.REPO).as_posix(), "pin_digests": digests}
    return Stage("build", fn, "cpp/build_tool.bat -> build-variants/x80/bin/nosp_x80_timer.exe, then --self-check")


def picks_stage() -> Stage:
    def fn(ctx: Context):
        picked: Dict[str, Any] = {}
        for mesh in ordered_meshes(ctx.p["mesh_names"]):
            joined_path = (UPSTREAM_75 / CFG["upstream_75"]["measure_dir"] / mesh / CFG["upstream_75"]["joined"])
            scores_path = UPSTREAM_75 / CFG["upstream_75"]["score_dir"] / CFG["upstream_75"]["scores"]
            panel_path = UPSTREAM_72 / mesh / CFG["upstream_72"]["costs"]
            for needed in (joined_path, scores_path, panel_path):
                if not needed.is_file():
                    raise Incomplete(f"{mesh}: {needed} is missing; run idea 72 and idea 75 first")
            data = BAR.load_mesh(mesh)
            cap = np.asarray(data.cap_rows, np.int64)
            train = np.asarray(data.train_rows, np.int64)
            if len(cap) != int(CFG["cap_views"]):
                raise fc.StepFailed(f"{mesh}: {len(cap)} cap views, the plan says {CFG['cap_views']}")
            with np.load(joined_path) as z:
                joined, plain75 = np.asarray(z["joined"], np.float64), np.asarray(z["plain"], np.float64)
            priced = priced_matrix(joined, plain75)
            params = KNN.tune(data, priced, CFG["knn_grid"])
            picks = np.asarray(KNN.fit_predict(data, train, cap, priced, params["k"], params["beta"], params["lam"]),
                               np.int64)
            repeats = []
            for _ in range(int(CFG["fit_predict_repeats"])):
                t0 = time.perf_counter()
                KNN.fit_predict(data, train, cap, priced, params["k"], params["beta"], params["lam"])
                repeats.append(time.perf_counter() - t0)
            fit_ms_per_view = 1000.0 * float(np.median(repeats)) / len(cap)

            cost = pick_costs(joined, plain75, cap, picks)
            sah = np.asarray(data.sah, np.float64)
            recomputed = {"bar.ratio_vs_sah": K.pooled_ratio(cost, sah[cap]),
                          "arms.ratio_vs_plain.gated-knn": K.pooled_ratio(cost, plain75[cap])}
            stored_all = json.loads(scores_path.read_text(encoding="utf-8"))
            if mesh not in stored_all:
                raise Incomplete(f"{mesh}: not in idea 75's scores.json")
            stored = {"bar.ratio_vs_sah": float(stored_all[mesh]["bar"]["ratio_vs_sah"]),
                      "arms.ratio_vs_plain.gated-knn": float(stored_all[mesh]["arms"]["ratio_vs_plain"]["gated-knn"])}
            check_picks_against_scores(mesh, recomputed, stored, float(CFG["picks_match_tolerance"]))

            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            rejected = ~np.isfinite(joined[cap, picks])
            np.savez(folder / "picks.npz", cap=cap, picks=picks, rejected=rejected, sah_cap=sah[cap],
                     plain75_cap=plain75[cap], pick_cost=cost, direction_id=np.asarray(data.direction_id)[cap])
            picked[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "cap_views": int(len(cap)),
                            "knn": {k: params[k] for k in ("k", "beta", "lam")},
                            "fit_predict_ms_per_view": fit_ms_per_view,
                            "distinct_planes": int(len(np.unique(picks))),
                            "rejected_picks": int(rejected.sum()), "recomputed": recomputed, "stored": stored}
            print(f"  {mesh}: {len(cap)} cap views, {picked[mesh]['distinct_planes']} distinct planes, "
                  f"{int(rejected.sum())} rejected, fit_predict {fit_ms_per_view:.3f} ms/view")
        return {"picked": picked}
    return Stage("picks", fn, "per mesh: idea 75's picks recomputed and checked against its scores.json")


def time_stage() -> Stage:
    def fn(ctx: Context):
        measured: Dict[str, Any] = {}
        repeats = int(ctx.p["repeats"])
        for mesh in ordered_meshes(ctx.p["mesh_names"]):
            check_free_space(shutil.disk_usage(ctx.stage_dir).free, MIN_FREE_GB, mesh)
            absent = mesh_missing_path(mesh)
            if absent is not None:
                raise Incomplete(f"{mesh}: mesh file not present: {absent}")
            poses = UPSTREAM_72 / mesh / CFG["upstream_72"]["poses"]
            if not poses.is_file():
                raise Incomplete(f"{mesh}: idea 72's {poses} is missing; run idea 72 first")
            info = ctx.out["picked"][mesh]
            z = np.load(ctx.root / info["dir"] / "picks.npz")
            cap, picks = np.asarray(z["cap"], np.int64), np.asarray(z["picks"], np.int64)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            arms = folder / "arms.csv"
            T.write_arms(arms, T.arm_rows(cap.tolist(), picks.tolist()))
            out = folder / "timing.csv"
            t0 = time.time()
            proc = fc.run([TOOL, "--poses", poses, "--arms", arms, "--out", out, *mesh_args(mesh),
                           "--rays", CFG["rays"], "--bucket", CFG["bucket"], "--bins", CFG["bins"], "--ct", CFG["ct"],
                           "--ci", CFG["ci"], "--warmup", CFG["warmup"], "--repeats", repeats,
                           "--order-seed", CFG["order_seed"]],
                          log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: nosp_x80_timer exit 3: the machine is not on AC power; plug in and re-run")
            seconds = time.time() - t0
            problems = R.header_problems(T.read_header(out), int(CFG["order_seed"]))
            if problems:
                raise fc.StepFailed(f"{mesh}: timing.csv header: " + "; ".join(problems))
            rows = T.read_timing(out)
            trees_path = out.with_name("timing_trees.csv")
            if not trees_path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {trees_path.name}")

            # Parity: the counted pass of each arm against the recorded cost, then the rejected flags.
            composite = T.by_arm(rows, cap.tolist(), "composite")
            tool_rejected = T.by_arm(rows, cap.tolist(), "rejected")["pick"] > 0.5
            if not np.array_equal(tool_rejected, np.asarray(z["rejected"], bool)):
                raise fc.StepFailed(f"{mesh}: the tool rejected {int(tool_rejected.sum())} picked planes, idea 75's "
                                    f"matrix {int(np.asarray(z['rejected']).sum())}, or on different views")
            panel = np.load(UPSTREAM_72 / mesh / CFG["upstream_72"]["costs"])[CFG["upstream_72"]["member"]]
            f32, same = float(CFG["parity_float32_tolerance"]), float(CFG["parity_same_code_tolerance"])
            parity = {"sah": check_parity(mesh, "sah", composite["sah"], np.asarray(z["sah_cap"]), f32),
                      "sah_b": check_parity(mesh, "sah_b", composite["sah_b"], np.asarray(z["sah_cap"]), f32),
                      "plain": check_parity(mesh, "plain", composite["plain"], np.asarray(panel, np.float64)[cap], f32),
                      "pick": check_parity(mesh, "pick", composite["pick"], np.asarray(z["pick_cost"]), same)}
            measured[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "seconds": round(seconds, 1),
                              "repeats": repeats, "parity": parity, "views": int(len(cap))}
            ctx.metrics[f"seconds_{mesh}"] = round(seconds, 1)
            print(f"  {mesh}: {seconds:.1f} s, parity " + ", ".join(f"{a} {e:.1e}" for a, e in parity.items()))
        return {"measured": measured}
    return Stage("time", fn, "per mesh, cheapest first: disk check, the tool on the cap views, counted parity")


def score_mesh(mesh: str, picks_info: Dict[str, Any], timing_info: Dict[str, Any], root: Path) -> Dict[str, Any]:
    z = np.load(root / picks_info["dir"] / "picks.npz")
    cap, picks = np.asarray(z["cap"], np.int64), np.asarray(z["picks"], np.int64)
    directions = np.asarray(z["direction_id"], np.int64)
    folder = root / timing_info["dir"]
    rows = T.read_timing(folder / "timing.csv")
    trees = T.read_trees(folder / "timing_trees.csv")
    ns = T.by_arm(rows, cap.tolist(), "median_ns")
    counted = T.by_arm(rows, cap.tolist(), "composite")
    draws = K.split_bootstrap_draws(len(np.unique(directions)), BAR.CI_RESAMPLES, BAR.CI_SEED)

    def ci(num: np.ndarray, den: np.ndarray) -> Tuple[float, float, float]:
        point, lower, upper = K.ratio_ci(num, den, directions, draws, BAR.CI_LEVEL)
        return float(point), float(lower), float(upper)

    vs_sah, vs_plain, aa = ci(ns["pick"], ns["sah"]), ci(ns["pick"], ns["plain"]), ci(ns["sah_b"], ns["sah"])
    counted_vs_sah = K.pooled_ratio(counted["pick"], counted["sah"])
    counted_vs_plain = K.pooled_ratio(counted["pick"], counted["plain"])
    r, slope = T.pearson_and_slope(counted["pick"] - counted["sah"], ns["pick"] - ns["sah"])
    n_views = len(cap)
    sah_npr = float(ns["sah"].sum()) / n_views / RAYS_PER_VIEW
    pick_npr = float(ns["pick"].sum()) / n_views / RAYS_PER_VIEW
    plain_npr = float(ns["plain"].sum()) / n_views / RAYS_PER_VIEW
    build_ns = T.median_build_ns(trees)
    distinct, distinct_bytes = T.picked_bytes(trees, picks[~np.asarray(z["rejected"], bool)])
    sah_tree, plain_tree = T.tree_by_id(trees, T.SAH_TREE), T.tree_by_id(trees, T.PLAIN_TREE)
    return {
        "ratio_vs_sah": vs_sah[0], "ci_lower_vs_sah": vs_sah[1], "ci_upper_vs_sah": vs_sah[2],
        "ratio_vs_plain": vs_plain[0], "ci_lower_vs_plain": vs_plain[1], "ci_upper_vs_plain": vs_plain[2],
        "aa_ratio": aa[0], "aa_ci_lower": aa[1], "aa_ci_upper": aa[2], "aa_half_width": T.half_width(aa[1], aa[2]),
        "counted_ratio_vs_sah": counted_vs_sah, "counted_ratio_vs_plain": counted_vs_plain,
        "delta_pearson_r": r, "delta_slope_ns_per_cost": slope,
        "fit_predict_ms_per_view": float(picks_info["fit_predict_ms_per_view"]),
        "usable_tree_bytes": T.usable_bytes(trees), "distinct_picked_trees": distinct,
        "distinct_picked_bytes": distinct_bytes,
        "sah_tree_bytes": sah_tree["bytes"] if sah_tree else None,
        "plain_tree_bytes": plain_tree["bytes"] if plain_tree else None,
        "median_build_ns": build_ns,
        "sah_ns_per_ray": sah_npr, "plain_ns_per_ray": plain_npr, "pick_ns_per_ray": pick_npr,
        "break_even_rays_vs_sah": T.break_even_rays(build_ns, sah_npr, pick_npr),
        "break_even_rays_vs_plain": T.break_even_rays(build_ns, plain_npr, pick_npr),
        "rejected_picks": int(picks_info["rejected_picks"]), "views": int(n_views),
        "directions": int(len(np.unique(directions))), "repeats": int(timing_info["repeats"]),
        "knn": picks_info["knn"], "parity": timing_info["parity"],
    }


def score_stage() -> Stage:
    def fn(ctx: Context):
        verify_pinned_files()
        scores: Dict[str, Any] = {}
        for mesh in ordered_meshes(ctx.out["measured"]):
            scores[mesh] = score_mesh(mesh, ctx.out["picked"][mesh], ctx.out["measured"][mesh], ctx.root)
        for mesh, s in scores.items():
            for c in GATE_SPEC.criteria:
                ctx.metrics[f"{c.metric}_{mesh}"] = round(_num(s[c.metric]), 9)
            ctx.metrics[f"aa_half_width_{mesh}"] = round(_num(s["aa_half_width"]), 9)
            ctx.metrics[f"aa_ratio_{mesh}"] = round(_num(s["aa_ratio"]), 9)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
        # The A/A control comes before the gate: a run that cannot resolve a tree against its own copy, or that favours
        # one of the two, says nothing about the arms, whatever their ratios are. Its figures are kept above either way.
        check_aa(scores, float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"]))
        return {"scores": str(path)}
    return Stage("score", fn, "A/A check (Incomplete when noisy or biased), then pick vs SAH and vs plain, CI, reported columns")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        rows = [T.gate_row(mesh, s) for mesh, s in scores.items()]
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 "Pooled median traversal time (ns) of the pick over the baseline, on the cap_holdout views; the CI "
                 "resamples whole directions (idea 56's split_bootstrap_draws and ratio_ci, 10000 resamples, seed "
                 f"{BAR.CI_SEED}). The A/A control was checked first and passed.", "",
                 "| mesh | pick/SAH | CI upper | pick/plain | CI upper | A/A ratio | A/A half-width | gate |",
                 "|---|---:|---:|---:|---:|---:|---:|---|"]
        for mesh, s in scores.items():
            ok = "pass" if GATE_SPEC.unit_passes(T.gate_row(mesh, s)) else "fail"
            lines.append(f"| {mesh} | {_fmt(s['ratio_vs_sah'])} | {_fmt(s['ci_upper_vs_sah'])} | "
                         f"{_fmt(s['ratio_vs_plain'])} | {_fmt(s['ci_upper_vs_plain'])} | {_fmt(s['aa_ratio'])} | "
                         f"{_fmt(100.0 * s['aa_half_width'], 3)} % | {ok} |")
        lines += ["", "## Counted cost against time (reported, not gated)", "",
                  "Paired per-view delta (pick minus SAH) of the counted composite against the delta of time. "
                  "Slope is ns of traversal time per unit of counted cost.", "",
                  "| mesh | counted pick/SAH | time pick/SAH | counted pick/plain | time pick/plain | Pearson r | "
                  "slope (ns per cost) |", "|---|---:|---:|---:|---:|---:|---:|"]
        for mesh, s in scores.items():
            lines.append(f"| {mesh} | {_fmt(s['counted_ratio_vs_sah'])} | {_fmt(s['ratio_vs_sah'])} | "
                         f"{_fmt(s['counted_ratio_vs_plain'])} | {_fmt(s['ratio_vs_plain'])} | "
                         f"{_fmt(s['delta_pearson_r'], 4)} | {_fmt(s['delta_slope_ns_per_cost'], 6)} |")
        lines += ["", "## Cost of the pick (reported, not gated)", "",
                  "| mesh | fit_predict ms/view | usable trees MB | distinct picked trees | picked MB | SAH tree MB | "
                  "plain tree MB | median joined build ms | break-even rays vs SAH | break-even rays vs plain |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        mb = 1024.0 * 1024.0
        for mesh, s in scores.items():
            build_ms = s["median_build_ns"] / 1.0e6 if s["median_build_ns"] is not None else None
            lines.append(f"| {mesh} | {_fmt(s['fit_predict_ms_per_view'], 4)} | {_fmt(s['usable_tree_bytes'] / mb, 2)} | "
                         f"{s['distinct_picked_trees']} | {_fmt(s['distinct_picked_bytes'] / mb, 2)} | "
                         f"{_fmt(_num(s['sah_tree_bytes']) / mb, 2)} | {_fmt(_num(s['plain_tree_bytes']) / mb, 2)} | "
                         f"{_fmt(_num(build_ms), 2)} | {_fmt(s['break_even_rays_vs_sah'], 0)} | "
                         f"{_fmt(s['break_even_rays_vs_plain'], 0)} |")
        lines += ["", "## Time per ray (reported)", "", "| mesh | SAH ns/ray | plain ns/ray | pick ns/ray | rejected picks | "
                  "views | repeats |", "|---|---:|---:|---:|---:|---:|---:|"]
        for mesh, s in scores.items():
            lines.append(f"| {mesh} | {_fmt(s['sah_ns_per_ray'], 2)} | {_fmt(s['plain_ns_per_ray'], 2)} | "
                         f"{_fmt(s['pick_ns_per_ray'], 2)} | {s['rejected_picks']} | {s['views']} | {s['repeats']} |")
        lines += ["", "## Counted parity (worst view, |counted / recorded - 1|)", "",
                  "| mesh | sah | sah_b | plain | pick |", "|---|---:|---:|---:|---:|"]
        for mesh, s in scores.items():
            p = s["parity"]
            lines.append(f"| {mesh} | {p['sah']:.2e} | {p['sah_b']:.2e} | {p['plain']:.2e} | {p['pick']:.2e} |")
        lines += ["", "## Not timed, not charged", "",
                  "- Shading, the GPU and any frame work: the kernel is `TraverseCountedTree<false>` on the CPU only.",
                  "- Tree builds are outside every timed loop; a per-view pick assumes the trees are prebuilt. Build "
                  "time is reported from a sample of 5 planes, three builds each.",
                  "- The kNN lookup is timed apart, in Python, and never added to a traversal time.",
                  "- Memory traffic of 153 resident trees: only the trees of the views in flight are resident.", "",
                  "## What this does not say", "",
                  "- Single thread, one laptop, editor processes may be running; it is not a claim about other hardware.",
                  "- Sponza views are exterior only.",
                  "- Quick runs time the bunny only, with 5 rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PARAMS = Params(
    common=dict(config=CFG, rays=int(CFG["rays"])),
    full=dict(mesh_names=list(MESHES), repeats=int(CFG["repeats"]), expected_units=len(MESHES)),
    # Quick: the bunny only, 5 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=list(CFG["quick_meshes"]), repeats=int(CFG["quick_repeats"]),
               expected_units=len(CFG["quick_meshes"])),
)

PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=PARAMS,
    stages=[build_stage(), picks_stage(), time_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
