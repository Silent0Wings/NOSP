"""
Idea 83 - does a small fixed library of joined trees keep idea 75's gain in time, and what does the pick cost per frame?
Plan: .ignore/implementation/plan_root_bvh_tree_library.md.

Idea 75 picks one of 153 joined trees per view. Here a library of K planes is chosen per mesh by greedy coverage of
the recorded cost matrix on training views only, plain bvh-index is kept as the fallback, and idea 76's lookup picks
inside the library. K = 8 is gated on idea 80's four meshes; K = 4, K = 16 and idea 81's 26 meshes are reported.

    build    the pins, idea 80's tool and its --self-check, then cpp/build_tool.bat -> nosp_x83_frame and its --self-check
    library  per mesh: the full pick recomputed and checked, the greedy library, the pick inside each library
    time     per gated mesh, cheapest first: idea 80's tool on the cap views, each distinct tree once, parity
    frame    per gated mesh: the C++ lookup and the swap cost of the K = 8 library (reported, never gated)
    time_reported  per reported mesh: the same timing; a mesh that fails is flagged and never blocks the verdict
    score   the ratios and CIs of every arm, then the A/A check on the gated meshes (Incomplete when noisy or biased)
    summary  the gate (GateSpec) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import json
import shutil
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
for _p in (_playground / "_shared", Path(__file__).resolve().parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
# Appended, not inserted: that folder holds a run_flow.py too, and this idea's own must win.
_sweep = _playground / "81_root_bvh_time_wider" / "scripts"
if str(_sweep) not in sys.path:
    sys.path.append(str(_sweep))

import library_core as L  # noqa: E402
import sweep_core as S  # noqa: E402  (idea 81, pinned; it loads idea 80's and idea 78's flows by path)
import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

F80, T, R, K, BAR, KNN = S.F80, S.T, S.R, S.K, S.BAR, S.KNN

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "library.json").read_text(encoding="utf-8"))
GATED: Tuple[str, ...] = tuple(CFG["gated_meshes"])
SIZES: Tuple[int, ...] = tuple(int(k) for k in CFG["library_sizes"])
GATED_ARM = L.lib_arm(int(CFG["gated_size"]))
ARMS: Tuple[str, ...] = ("pick",) + tuple(L.lib_arm(k) for k in SIZES)
TOOL_FRAME = fc.REPO / "build-variants" / "x83" / "bin" / "nosp_x83_frame.exe"
RAYS_PER_VIEW = int(CFG["rays"]) ** 2

# Plan section 2, copied verbatim.
GATE = ("for every mesh (bunny, dragon_res4, dragon_res3, crytek_sponza), on the held-out unseen directions "
        "(cap_holdout): pooled median traversal time of the per-view pick from a library of 8 joined trees chosen on "
        "training views only / pooled median traversal time of the default SAH tree < 1, the upper end of its 95 % "
        "bootstrap CI over whole directions < 1, and the same two conditions against plain bvh-index, with every arm "
        "traced from its own copy of its tree and two arms of one tree never timed back to back. An A/A control of two "
        "separate copies of the default SAH tree must have a CI half-width of at most 0.5 % and a ratio within 0.25 % "
        "of 1; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.")

ROW_KEYS = ("ratio_vs_sah", "ci_upper_vs_sah", "ratio_vs_plain", "ci_upper_vs_plain")
GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("ratio_vs_sah", "<", 1.0), Criterion("ci_upper_vs_sah", "<", 1.0),
              Criterion("ratio_vs_plain", "<", 1.0), Criterion("ci_upper_vs_plain", "<", 1.0)),
    quantifier_phrase="for every mesh (bunny, dragon_res4, dragon_res3, crytek_sponza)",
    min_units=4,
    model_scored=False,
    baseline="default SAH tree and plain bvh-index, timed on the same cap views and rays in the same rounds",
    notes="pooled median traversal time (ns, one thread, uncounted kernel) of the pick from a library of 8 joined trees "
          "over that of each baseline; the A/A control is checked before the gate; the other library sizes, idea 81's 26 "
          "meshes, memory and the per-frame pick and swap cost are reported beside the gate, never gated")
DECLARED = "Gate declared before any code or run (plan_root_bvh_tree_library.md section 2)"


# -- pure rules (tested without binaries) ------------------------------------------------------------------------

def ordered_meshes(names) -> List[str]:
    """The gated meshes first, then the reported ones, each cheapest first by the config's triangle counts."""
    return sorted(names, key=lambda m: (m not in GATED, CFG["meshes"][m]["triangles"]))


def gate_row(mesh: str, score: Mapping[str, Any]) -> Dict[str, Any]:
    """The unit row of the gate: the gated library size's four figures."""
    arm = score["arms"][GATED_ARM]
    return {"unit": mesh, **{k: arm[k] for k in ROW_KEYS}}


def check_no_rejected(mesh: str, rows) -> None:
    flagged = sorted({(r["view"], r["arm"]) for r in rows if int(r["rejected"]) != 0})
    if flagged:
        raise fc.StepFailed(f"{mesh}: the tool rejected {len(flagged)} timed trees, first {flagged[0]}; no arm may trace "
                            "a rejected plane here")


def frame_figures(swap_ns: np.ndarray, same_ns: np.ndarray, knn_ns: float, sah_ns_per_ray: float,
                  plain_ns_per_ray: float, pick_ns_per_ray: float) -> Dict[str, float]:
    """The per-frame cost of the pick from measured times: the swap is the pooled time after a swap minus the pooled
    time after the same tree, per view; the payback is in rays per frame."""
    n = len(swap_ns)
    swap = float(swap_ns.sum() - same_ns.sum()) / n
    fixed = knn_ns + swap
    return {"knn_ns_per_view": knn_ns, "swap_ns_per_view": swap,
            "swap_over_same": float(swap_ns.sum() / same_ns.sum()), "same_ns_per_view": float(same_ns.sum()) / n,
            "payback_rays_vs_sah": L.payback_rays(fixed, sah_ns_per_ray, pick_ns_per_ray),
            "payback_rays_vs_plain": L.payback_rays(fixed, plain_ns_per_ray, pick_ns_per_ray)}


# -- stages ------------------------------------------------------------------------------------------------------

def build_stage() -> Stage:
    def fn(ctx: Context):
        digests = S.check_pins(CFG["pins"])
        if not S.TOOL.is_file():
            raise Incomplete(f"{S.TOOL.name} is missing; build idea 80 first (cpp/build_tool.bat)")
        for mesh in ctx.p["mesh_names"]:
            S.mesh_args(CFG["meshes"][mesh])  # a missing or changed mesh stops here, not halfway through the timing
        fc.run([S.TOOL, "--self-check", "--bucket", CFG["bucket"], "--bins", CFG["bins"]],
               log=ctx.stage_dir / "self_check_x80.log")
        proc = fc.run([IDEA / "cpp" / "build_tool.bat"], log=ctx.stage_dir / "build_tool.log", ok_codes=(0, 2))
        if proc.returncode == 2:  # the bat's own code for a missing toolchain piece (vcvars64, cmake or ninja)
            tail = ((proc.stdout or "") + (proc.stderr or "")).strip().splitlines()
            raise Incomplete(f"cpp/build_tool.bat: toolchain missing: {tail[-1] if tail else 'no message'}")
        if not TOOL_FRAME.is_file():
            raise Incomplete(f"{TOOL_FRAME.name} was not produced by cpp/build_tool.bat")
        fc.run([TOOL_FRAME, "--self-check", "--bucket", CFG["bucket"], "--bins", CFG["bins"]],
               log=ctx.stage_dir / "self_check_x83.log")
        return {"tool": S.TOOL.relative_to(fc.REPO).as_posix(), "frame_tool": TOOL_FRAME.relative_to(fc.REPO).as_posix(),
                "pin_digests": digests}
    return Stage("build", fn, "the pins, idea 80's tool, cpp/build_tool.bat -> nosp_x83_frame, both --self-check")


def library_stage() -> Stage:
    def fn(ctx: Context):
        chosen: Dict[str, Any] = {}
        for mesh in ordered_meshes(ctx.p["mesh_names"]):
            try:
                rec = S.recorded(mesh, CFG["meshes"][mesh]["source"])
            except (FileNotFoundError, KeyError) as exc:
                raise Incomplete(f"{mesh}: an upstream record is missing: {exc}") from exc
            data, joined, plain = rec["data"], rec["joined"], rec["plain"]
            cap, train = np.asarray(data.cap_rows, np.int64), np.asarray(data.train_rows, np.int64)
            if len(cap) != int(CFG["cap_views"]):
                raise fc.StepFailed(f"{mesh}: {len(cap)} cap views, the plan says {CFG['cap_views']}")
            sah = np.asarray(data.sah, np.float64)
            priced = F80.priced_matrix(joined, plain)

            # The full 153-tree pick, exactly as recorded.
            params = KNN.tune(data, priced, rec["grid"])
            picks = np.asarray(KNN.fit_predict(data, train, cap, priced, params["k"], params["beta"], params["lam"]), np.int64)
            ratio = float(K.pooled_ratio(F80.pick_costs(joined, plain, cap, picks), sah[cap]))
            if not T.picks_match(ratio, rec["ratio"], float(CFG["picks_match_tolerance"])):
                raise fc.StepFailed(f"{mesh}: recomputed ratio {ratio!r} differs from the recorded {rec['ratio']!r}")
            trees: Dict[str, np.ndarray] = {"pick": L.full_pick_trees(joined, cap, picks)}

            # The library, from training rows only, then the pick inside each size of it.
            planes, curve = L.greedy_library(priced, plain, train, max(SIZES))
            arrays: Dict[str, np.ndarray] = {}
            sizes: Dict[str, Any] = {}
            for k in SIZES:
                arm, lib = L.lib_arm(k), planes[:k]
                matrix = L.library_matrix(priced, plain, lib)
                p = KNN.tune(data, matrix, rec["grid"])
                columns = np.asarray(KNN.fit_predict(data, train, cap, matrix, p["k"], p["beta"], p["lam"]), np.int64)
                trees[arm] = L.column_trees(lib)[columns]
                arrays[f"columns_{arm}"] = columns
                sizes[arm] = {"planes": [int(x) for x in lib], "knn": {key: p[key] for key in ("k", "beta", "lam")}}
                if arm == GATED_ARM:
                    seconds = []
                    for _ in range(int(CFG["fit_predict_repeats"])):
                        t0 = time.perf_counter()
                        KNN.fit_predict(data, train, cap, matrix, p["k"], p["beta"], p["lam"])
                        seconds.append(time.perf_counter() - t0)
                    sizes[arm]["python_fit_predict_ns_per_view"] = 1.0e9 * statistics.median(seconds) / len(cap)

            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            for arm in ARMS:
                arrays[f"tree_{arm}"] = trees[arm]
                arrays[f"cost_{arm}"] = L.tree_costs(joined, plain, cap, trees[arm])
            np.savez(folder / "picks.npz", cap=cap, direction_id=np.asarray(data.direction_id)[cap], sah_cap=sah[cap],
                     plain_cap=plain[cap], **arrays)
            chosen[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "poses": str(rec["poses"]),
                            "source": CFG["meshes"][mesh]["source"], "library": [int(x) for x in planes],
                            "train_cost_curve": curve, "sizes": sizes, "recorded_ratio": rec["ratio"],
                            "full_knn": {key: params[key] for key in ("k", "beta", "lam")}}
            print(f"  {mesh}: library of {len(planes)} planes, "
                  + ", ".join(f"{arm} uses {len(np.unique(trees[arm]))} trees" for arm in ARMS))
        return {"chosen": chosen}
    return Stage("library", fn, "per mesh: the full pick checked, the greedy library on training rows, the library picks")


def _arm_trees(z) -> Dict[str, np.ndarray]:
    return {arm: np.asarray(z[f"tree_{arm}"], np.int64) for arm in ARMS}


def time_mesh(ctx: Context, mesh: str) -> Dict[str, Any]:
    """Time one mesh with idea 80's tool and check what it timed. Incomplete when the disk or the power says stop;
    StepFailed when the tool's output is not what was asked for."""
    repeats, seed = int(ctx.p["repeats"]), int(CFG["order_seed"])
    F80.check_free_space(shutil.disk_usage(ctx.stage_dir).free, float(CFG["min_free_gb"]), mesh)
    info = ctx.out["chosen"][mesh]
    z = np.load(ctx.root / info["dir"] / "picks.npz")
    cap, arm_trees = np.asarray(z["cap"], np.int64), _arm_trees(z)
    folder = ctx.stage_dir / mesh
    folder.mkdir(parents=True, exist_ok=True)
    T.write_arms(folder / "arms.csv", L.arm_rows(cap.tolist(), arm_trees, "pick"))
    out = folder / "timing.csv"
    t0 = time.time()
    proc = fc.run([S.TOOL, "--poses", info["poses"], "--arms", folder / "arms.csv", "--out", out,
                   *S.mesh_args(CFG["meshes"][mesh]), "--rays", CFG["rays"], "--bucket", CFG["bucket"],
                   "--bins", CFG["bins"], "--ct", CFG["ct"], "--ci", CFG["ci"], "--warmup", CFG["warmup"],
                   "--repeats", repeats, "--order-seed", seed], log=folder / "tool.log", ok_codes=(0, 3))
    if proc.returncode == 3:
        raise Incomplete(f"{mesh}: not on AC power; plug in and re-run")
    seconds = time.time() - t0
    problems = R.header_problems(T.read_header(out), seed)
    if problems:
        raise fc.StepFailed(f"{mesh}: timing.csv header: " + "; ".join(problems))
    if not out.with_name("timing_trees.csv").is_file():
        raise fc.StepFailed(f"{mesh}: the tool wrote no timing_trees.csv")
    rows = T.read_timing(out)
    check_no_rejected(mesh, rows)
    try:
        composite = L.arm_series(rows, cap.tolist(), arm_trees, "composite")
    except ValueError as exc:
        raise fc.StepFailed(f"{mesh}: timing.csv is not what arms.csv asked for: {exc}") from exc
    f32, same = float(CFG["parity_float32_tolerance"]), float(CFG["parity_same_code_tolerance"])
    parity = {"sah": F80.check_parity(mesh, "sah", composite["sah"], np.asarray(z["sah_cap"]), f32),
              "sah_b": F80.check_parity(mesh, "sah_b", composite["sah_b"], np.asarray(z["sah_cap"]), f32),
              "plain": F80.check_parity(mesh, "plain", composite["plain"], np.asarray(z["plain_cap"]), f32)}
    for arm in ARMS:  # the planes against the recorded matrix; a view on plain is covered by the line above
        on_plane = arm_trees[arm] >= 0
        if on_plane.any():
            parity[arm] = F80.check_parity(mesh, arm, composite[arm][on_plane],
                                           np.asarray(z[f"cost_{arm}"])[on_plane], same)
    ctx.metrics[f"seconds_{mesh}"] = round(seconds, 1)
    print(f"  {mesh}: {seconds:.1f} s, {len(rows)} timed rows")
    return {"dir": folder.relative_to(ctx.root).as_posix(), "seconds": round(seconds, 1), "repeats": repeats,
            "parity": parity, "views": int(len(cap)), "timed_rows": len(rows)}


def time_stage() -> Stage:
    def fn(ctx: Context):
        return {"measured": {mesh: time_mesh(ctx, mesh) for mesh in ordered_meshes(ctx.p["mesh_names"]) if mesh in GATED}}
    return Stage("time", fn, "per gated mesh, cheapest first: disk check, idea 80's tool, each distinct tree once, parity")


def time_reported_stage() -> Stage:
    def fn(ctx: Context):
        measured: Dict[str, Any] = {}
        failed: Dict[str, str] = {}
        for mesh in ordered_meshes(ctx.p["mesh_names"]):
            if mesh in GATED:
                continue
            try:
                measured[mesh] = time_mesh(ctx, mesh)
            except fc.StepFailed as exc:  # a reported mesh never blocks the verdict; disk and power (Incomplete) still stop
                failed[mesh] = str(exc)
                print(f"  {mesh}: NOT MEASURED: {exc}")
        return {"measured_reported": measured, "failed_reported": failed}
    return Stage("time_reported", fn, "per reported mesh, cheapest first: the same timing; a failed mesh is flagged, not fatal")


def frame_stage() -> Stage:
    def fn(ctx: Context):
        frames: Dict[str, Any] = {}
        for mesh in ordered_meshes(ctx.p["frame_meshes"]):
            info = ctx.out["chosen"][mesh]
            size = info["sizes"][GATED_ARM]
            z = np.load(ctx.root / info["dir"] / "picks.npz")
            cap, trees = np.asarray(z["cap"], np.int64), np.asarray(z[f"tree_{GATED_ARM}"], np.int64)
            others = L.swap_partners(trees, size["planes"])
            if others is None:
                frames[mesh] = {"skipped": "the library holds plain bvh-index alone, so there is no tree to swap to"}
                continue
            rec = S.recorded(mesh, info["source"])
            data = rec["data"]
            matrix = L.library_matrix(F80.priced_matrix(rec["joined"], rec["plain"]), rec["plain"], size["planes"])
            folder = ctx.stage_dir / mesh
            L.write_swap(folder / "swap.csv", cap.tolist(), trees.tolist(), others.tolist())
            L.write_knn_fit(folder / "knn_fit.csv", data, np.asarray(data.train_rows, np.int64), matrix)
            L.write_knn_query(folder / "knn_query.csv", data, cap)
            out = folder / "frame.csv"
            knn = size["knn"]
            proc = fc.run([TOOL_FRAME, "--poses", info["poses"], "--swap", folder / "swap.csv",
                           "--knn-fit", folder / "knn_fit.csv", "--knn-query", folder / "knn_query.csv", "--out", out,
                           *S.mesh_args(CFG["meshes"][mesh]), "--rays", CFG["rays"], "--bucket", CFG["bucket"],
                           "--bins", CFG["bins"], "--ct", CFG["ct"], "--ci", CFG["ci"], "--warmup", CFG["warmup"],
                           "--repeats", ctx.p["repeats"], "--knn-k", knn["k"], "--knn-beta", knn["beta"],
                           "--knn-lam", repr(float(knn["lam"])), "--knn-repeats", ctx.p["knn_repeats"]],
                          log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: not on AC power; plug in and re-run")
            header, rows = L.read_frame(out)
            problems = L.frame_header_problems(header)
            if problems:
                raise fc.StepFailed(f"{mesh}: frame.csv header: " + "; ".join(problems))
            if [r["view"] for r in rows] != cap.tolist():
                raise fc.StepFailed(f"{mesh}: frame.csv does not hold the cap views in order")
            agree = int(np.sum(np.asarray([r["knn_column"] for r in rows]) == np.asarray(z[f"columns_{GATED_ARM}"])))
            frames[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "knn_ns_per_query": float(header["knn_ns_per_query"]),
                            "knn_agree": agree, "views": int(len(cap)),
                            "swapped_from": sorted({int(o) for o in others.tolist()})}
            print(f"  {mesh}: lookup {frames[mesh]['knn_ns_per_query']:.0f} ns per view, agrees on {agree} of {len(cap)}")
        return {"frames": frames}
    return Stage("frame", fn, "per gated mesh: the C++ lookup and the swap cost of the gated library (reported)")


def score_mesh(mesh: str, info: Mapping[str, Any], timing: Mapping[str, Any], frame: Any, root: Path) -> Dict[str, Any]:
    z = np.load(root / info["dir"] / "picks.npz")
    cap, arm_trees = np.asarray(z["cap"], np.int64), _arm_trees(z)
    directions = np.asarray(z["direction_id"], np.int64)
    folder = root / timing["dir"]
    rows = T.read_timing(folder / "timing.csv")
    trees = T.read_trees(folder / "timing_trees.csv")
    ns = L.arm_series(rows, cap.tolist(), arm_trees, "median_ns")
    counted = L.arm_series(rows, cap.tolist(), arm_trees, "composite")
    draws = K.split_bootstrap_draws(len(np.unique(directions)), BAR.CI_RESAMPLES, BAR.CI_SEED)

    def ci(num: np.ndarray, den: np.ndarray) -> Tuple[float, float, float]:
        point, lower, upper = K.ratio_ci(num, den, directions, draws, BAR.CI_LEVEL)
        return float(point), float(lower), float(upper)

    n_views = len(cap)
    per_ray = {name: float(ns[name].sum()) / n_views / RAYS_PER_VIEW for name in ("sah", "plain", *ARMS)}
    arms: Dict[str, Any] = {}
    for arm in ARMS:
        vs_sah, vs_plain, vs_pick = ci(ns[arm], ns["sah"]), ci(ns[arm], ns["plain"]), ci(ns[arm], ns["pick"])
        used = sorted({int(t) for t in arm_trees[arm].tolist()})
        arms[arm] = {"ratio_vs_sah": vs_sah[0], "ci_lower_vs_sah": vs_sah[1], "ci_upper_vs_sah": vs_sah[2],
                     "ratio_vs_plain": vs_plain[0], "ci_lower_vs_plain": vs_plain[1], "ci_upper_vs_plain": vs_plain[2],
                     "ratio_vs_pick": vs_pick[0], "ci_lower_vs_pick": vs_pick[1], "ci_upper_vs_pick": vs_pick[2],
                     "counted_ratio_vs_sah": K.pooled_ratio(counted[arm], counted["sah"]),
                     "counted_ratio_vs_plain": K.pooled_ratio(counted[arm], counted["plain"]),
                     "ns_per_ray": per_ray[arm], "trees_used": len(used),
                     "views_on_plain": int(np.sum(arm_trees[arm] == L.PLAIN_TREE))}
    for k in SIZES:
        planes = info["sizes"][L.lib_arm(k)]["planes"]
        arms[L.lib_arm(k)].update(library_planes=len(planes), library_bytes=L.library_bytes(trees, planes))
    aa = ci(ns["sah_b"], ns["sah"])
    plain_tree = T.tree_by_id(trees, T.PLAIN_TREE)
    if plain_tree is None:
        raise fc.StepFailed(f"{mesh}: timing_trees.csv has no plain bvh-index row")
    score: Dict[str, Any] = {
        "arms": arms, "aa_ratio": aa[0], "aa_ci_lower": aa[1], "aa_ci_upper": aa[2],
        "aa_half_width": T.half_width(aa[1], aa[2]),
        # Like the library figures, this counts plain bvh-index: the full pick needs it for its rejected planes.
        "all_trees_bytes": T.usable_bytes(trees) + int(plain_tree["bytes"]),
        "sah_ns_per_ray": per_ray["sah"], "plain_ns_per_ray": per_ray["plain"], "views": int(n_views),
        "directions": int(len(np.unique(directions))), "repeats": int(timing["repeats"]), "parity": timing["parity"],
        "library": info["library"], "train_cost_curve": info["train_cost_curve"],
        "category": CFG["meshes"][mesh].get("category", ""), "role": CFG["meshes"][mesh]["role"],
    }
    if frame and "dir" in frame:
        _, frame_rows = L.read_frame(root / frame["dir"] / "frame.csv")
        figures = frame_figures(np.array([r["swap_ns"] for r in frame_rows]), np.array([r["same_ns"] for r in frame_rows]),
                                float(frame["knn_ns_per_query"]), per_ray["sah"], per_ray["plain"], per_ray[GATED_ARM])
        score["frame"] = {**figures, "knn_agree": frame["knn_agree"], "views": frame["views"],
                          "python_fit_predict_ns_per_view": info["sizes"][GATED_ARM]["python_fit_predict_ns_per_view"]}
    elif frame:
        score["frame"] = dict(frame)
    return score


def score_stage() -> Stage:
    def fn(ctx: Context):
        S.check_pins(CFG["pins"])  # a resumed run skips `build`
        scores: Dict[str, Any] = {}
        measured = {**ctx.out["measured"], **ctx.out["measured_reported"]}
        for mesh in ordered_meshes(measured):
            scores[mesh] = score_mesh(mesh, ctx.out["chosen"][mesh], measured[mesh], ctx.out["frames"].get(mesh), ctx.root)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        for mesh, s in scores.items():
            s["aa_problem"] = (S.aa_problems({mesh: s}, half, limit) or [None])[0]
            if mesh in GATED:
                for key in ROW_KEYS:
                    ctx.metrics[f"{key}_{mesh}"] = round(float(s["arms"][GATED_ARM][key]), 9)
                ctx.metrics[f"aa_ratio_{mesh}"] = round(float(s["aa_ratio"]), 9)
                ctx.metrics[f"aa_half_width_{mesh}"] = round(float(s["aa_half_width"]), 9)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
        # The figures above are kept either way; a control that fails says nothing about the arms. Only a gated mesh
        # blocks: a reported mesh with a failed control is flagged in the summary.
        problems = [s["aa_problem"] for mesh, s in scores.items() if mesh in GATED and s["aa_problem"]]
        if problems:
            raise Incomplete("; ".join(problems))
        return {"scores": str(path)}
    return Stage("score", fn, "every arm's ratios and CIs, then the A/A check on the gated meshes")


def _cell(arm: Mapping[str, Any], key: str) -> str:
    return f"{arm['ratio_vs_' + key]:.4f} ({arm['ci_upper_vs_' + key]:.4f})"


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        gated = [m for m in scores if m in GATED]
        result = GATE_SPEC.evaluate([gate_row(m, scores[m]) for m in gated], expected=int(ctx.p["expected_units"]))
        fmt, mb = F80._fmt, 1024.0 * 1024.0
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"The gated arm is `{GATED_ARM}`: the pick from a library of at most {CFG['gated_size']} joined trees plus "
                 "plain bvh-index. Below 1 is better. A tree shared by two arms on a view is timed once.", "",
                 f"| mesh | {GATED_ARM}/SAH | CI upper | {GATED_ARM}/plain | CI upper | A/A ratio | A/A half-width | gate |",
                 "|---|---:|---:|---:|---:|---:|---:|---|"]
        for m in gated:
            s, a = scores[m], scores[m]["arms"][GATED_ARM]
            ok = "pass" if GATE_SPEC.unit_passes(gate_row(m, s)) else "fail"
            lines.append(f"| {m} | {a['ratio_vs_sah']:.4f} | {a['ci_upper_vs_sah']:.4f} | {a['ratio_vs_plain']:.4f} | "
                         f"{a['ci_upper_vs_plain']:.4f} | {s['aa_ratio']:.4f} | {100.0 * s['aa_half_width']:.3f} % | {ok} |")
        for title, key in (("the default SAH", "sah"), ("plain bvh-index", "plain"), ("the full 153-tree pick", "pick")):
            arms = [a for a in ARMS if not (key == "pick" and a == "pick")]
            lines += ["", f"## Every arm against {title} (reported, not gated)", "",
                      "Time ratio, with the upper end of its 95 % CI in brackets.", "",
                      "| mesh | role | category | " + " | ".join(arms) + " | A/A |", "|---|---|---|" + "---:|" * len(arms) + "---|"]
            for m, s in scores.items():
                lines.append(f"| {m} | {s['role']} | {s['category']} | " + " | ".join(_cell(s["arms"][a], key) for a in arms)
                             + f" | {'ok' if not s['aa_problem'] else 'FAILED'} |")
        flagged = [m for m, s in scores.items() if s["aa_problem"] and m not in GATED]
        if flagged:
            lines += ["", "A/A control failed on these reported meshes, so their rows say nothing: " + ", ".join(flagged) + "."]
        for m, reason in ctx.out["failed_reported"].items():
            lines += ["", f"Not measured (reported mesh): {reason}"]

        lines += ["", "## Counted cost of every arm against the default SAH (reported, not gated)", "",
                  "The tool's counted pass on the cap views, at the recorded 64 rays per side. Not time.", "",
                  "| mesh | " + " | ".join(ARMS) + " |", "|---|" + "---:|" * len(ARMS)]
        for m, s in scores.items():
            lines.append(f"| {m} | " + " | ".join(f"{s['arms'][a]['counted_ratio_vs_sah']:.4f}" for a in ARMS) + " |")

        lines += ["", f"## Median of `{GATED_ARM}` by scene type, reported meshes with a clean control (not gated)", "",
                  f"| category | meshes | {GATED_ARM}/SAH | {GATED_ARM}/plain | {GATED_ARM}/full pick |", "|---|---:|---:|---:|---:|"]
        groups: Dict[str, List[Mapping[str, Any]]] = {}
        for m, s in scores.items():
            if s["role"] == "reported" and not s["aa_problem"]:
                groups.setdefault(s["category"], []).append(s["arms"][GATED_ARM])
        for category in sorted(groups):
            g = groups[category]
            lines.append(f"| {category} | {len(g)} | " + " | ".join(
                f"{statistics.median(a['ratio_vs_' + key] for a in g):.4f}" for key in ("sah", "plain", "pick")) + " |")

        lines += ["", "## Memory and library use (reported, not gated)", "",
                  "Every MB figure counts its joined trees plus plain bvh-index. `on plain` is the number of cap views on "
                  "which the arm traced plain bvh-index: a rejected plane for the full pick, the fallback for the library.", "",
                  "| mesh | planes found | all usable trees MB | " + " | ".join(f"{L.lib_arm(k)} MB" for k in SIZES)
                  + f" | trees used by pick | by {GATED_ARM} | pick on plain | {GATED_ARM} on plain |",
                  "|---|---:|---:|" + "---:|" * len(SIZES) + "---:|---:|---:|---:|"]
        for m, s in scores.items():
            lines.append(f"| {m} | {len(s['library'])} | {s['all_trees_bytes'] / mb:.2f} | "
                         + " | ".join(f"{s['arms'][L.lib_arm(k)]['library_bytes'] / mb:.2f}" for k in SIZES)
                         + f" | {s['arms']['pick']['trees_used']} | {s['arms'][GATED_ARM]['trees_used']} | "
                           f"{s['arms']['pick']['views_on_plain']} | {s['arms'][GATED_ARM]['views_on_plain']} |")

        lines += ["", "## Per-frame budget of the gated library (reported, not gated)", "",
                  "Lookup: the C++ kNN pick per view, and on how many cap views it agrees with the Python pick. Swap: the "
                  "pooled time of a pass right after another library tree minus a pass right after the same tree, per view "
                  f"of {CFG['rays']} x {CFG['rays']} rays. Payback: rays per frame at which the lookup plus one swap is "
                  "repaid by the per-ray saving, taking the swap as a fixed cost.", "",
                  "| mesh | lookup ns/view | agrees | Python lookup ns/view | swap ns/view | after swap / after same | "
                  "payback rays vs SAH | vs plain |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for m, s in scores.items():
            f = s.get("frame")
            if not f:
                continue
            if "skipped" in f:
                lines.append(f"| {m} | not measured: {f['skipped']} | | | | | | |")
                continue
            lines.append(f"| {m} | {f['knn_ns_per_view']:.0f} | {f['knn_agree']} / {f['views']} | "
                         f"{f['python_fit_predict_ns_per_view']:.0f} | {f['swap_ns_per_view']:.0f} | {f['swap_over_same']:.4f} | "
                         f"{fmt(f['payback_rays_vs_sah'], 0)} | {fmt(f['payback_rays_vs_plain'], 0)} |")

        lines += ["", "## Training cost of the greedy library (reported)", "",
                  "Pooled counted cost on training views of the best tree in the library per view, over plain bvh-index "
                  "alone. Training views only; this is not a result.", "",
                  "| mesh | " + " | ".join(f"K={k}" for k in range(1, max(SIZES) + 1)) + " |", "|---|" + "---:|" * max(SIZES)]
        for m, s in scores.items():
            curve = s["train_cost_curve"]
            lines.append(f"| {m} | " + " | ".join(f"{curve[min(k, len(curve) - 1)] / curve[0]:.4f}"
                                                 for k in range(1, max(SIZES) + 1)) + " |")

        lines += ["", "## What this does not say", "",
                  "- Traversal only, one thread, one laptop. Trees are prebuilt and builds are outside every timed loop.",
                  "- The library is chosen per mesh and does not transfer between meshes.",
                  "- The reported meshes are a selected set: those where counted cost predicted a gain for the full pick.",
                  "- The swap cost is a cache effect on one machine, measured at one ray density.",
                  "- Quick runs time the bunny only, with 5 rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PARAMS = Params(
    # The tool's source is a parameter, so an edit to it re-runs every stage, `build` included.
    common=dict(config=CFG, frame_source_sha256=fc.sha256_file(IDEA / "cpp" / "src" / "nosp_x83_frame.cpp")),
    full=dict(mesh_names=list(CFG["meshes"]), frame_meshes=list(GATED), repeats=int(CFG["repeats"]),
              knn_repeats=int(CFG["knn_repeats"]), expected_units=len(GATED)),
    # Quick: the bunny only, 5 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=list(CFG["quick_meshes"]), frame_meshes=list(CFG["quick_meshes"]),
               repeats=int(CFG["quick_repeats"]), knn_repeats=int(CFG["quick_knn_repeats"]),
               expected_units=len(CFG["quick_meshes"])),
)

PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=PARAMS,
    stages=[build_stage(), library_stage(), time_stage(), frame_stage(), time_reported_stage(), score_stage(),
            summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
