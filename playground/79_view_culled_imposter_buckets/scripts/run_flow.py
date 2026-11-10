"""
Idea 79 - view-culled imposter buckets: per mesh, 96 spatial partitions (32 directions x the three far shells 2, 4, 8),
each a bvh-index tree over the triangles that a ball of camera positions cannot see, plus one full-mesh bvh-index
fallback. The runtime picks the partition whose ball holds the camera. A small network per mesh predicts which groups
of triangles each ball may leave out, trained on measured labels (the groups hit by rays from poses inside the ball).
Plan: .ignore/implementation/plan_view_culled_imposter_buckets.md (sections 2 to 6 and 12).

The recipe is idea 72's (240 directions x 6 shells, seed 1337, 64 x 64 rays, cap_holdout split). The gated views are
the held-out cap directions at the shells 2, 4 and 8 (108 views per mesh); training uses the other directions only.
Counted cost only: nothing is timed (the seconds are used for the label-stage skip rule alone).

A mesh is gated when at least min_closed_share of its triangles are in closed components, read in prepare before any
label run. Every other mesh is reported beside the gate: no labels, no network, one measure call on the far views with
the arms backface and view_exact only. A gated mesh whose exact back-face arm has holes above the tolerance is demoted:
reported with its full results, treated as open, and kept out of the gate rows. Every stage body runs under guarded(),
so a ValueError from a pure rule ends the run with a verdict instead of a traceback.

    pins      sha256 of the imported files of ideas 73, 75 and 78
    tool      the built tool exists, then --self-check (kept triangles, boxes, closest hit, ball, closure)
    prepare   per mesh: the tool's prepare mode (groups, bucket, covering radius, closure audit in topology.json);
              gated and beside meshes; fewer than min_meshes gated meshes ends the run INCOMPLETE
    labels    the measured labels (64 poses inside each ball, traced on the full mesh) for gated meshes only; cheapest
              first; projected seconds from counted label work; a skipped mesh ends the run INCOMPLETE (a missing unit)
    precheck  on training views only: the measured oracle must cost less than plain bvh-index on every gated mesh;
              otherwise FAIL "NOTHING TO LEARN" (full mode) before any training
    train     per seed, a residual MLP (train_masks.py, torch in the training venv) with an early-stopped ring of
              calibration entries; conformal threshold; ONNX export; group masks per entry; a lookup and a margin mask
              per mesh, reported only
    measure   gated meshes: plain, backface, view_exact, measured, lookup, margin and one arm per seed, with hole counts
              per view, stress poses and paths; beside meshes: backface and view_exact on the far views
    score     pooled ratios, whole-direction bootstrap CIs, the fixed-plane arms, arm bytes, tree sizes; scores.json
    summary   the gate (GateSpec) over gated, not demoted meshes, and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import functools
import hashlib
import json
import math
import os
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

import bucket_core as BC  # noqa: E402  (this idea's pure rules, numpy only)
import train_masks as TM  # noqa: E402  (this idea's training; torch is imported inside its functions only)
import flow_common as fc  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402,F401
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

# Imported by path, never copied. Appended last: each of these folders holds a run_flow.py, and this idea's must win.
ROOT_DIR = _playground / "75_root_split_bvh_index" / "scripts"     # root_core: parity_error, parity_ok, ratio
BAR_DIR = _playground / "73_direction_distance_table" / "scripts"  # bar_core: load_mesh, panel_on, bar_row, interleaved_rows
WIDER_DIR = _playground / "78_root_bvh_wider_meshes" / "scripts"   # wider_core: pin_problems, disk_problem, fixed_arms, ...
for _p in (BAR_DIR, ROOT_DIR, WIDER_DIR):
    if str(_p) not in sys.path:
        sys.path.append(str(_p))

import bar_core as BAR  # type: ignore # noqa: E402  (idea 73, frozen interface)
import root_core as R  # type: ignore # noqa: E402  (idea 75, frozen interface)
import wider_core as W  # type: ignore # noqa: E402  (idea 78, frozen interface)

CONFIG = IDEA / "configs" / "buckets.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
PANEL = json.loads((fc.REPO / CFG["mesh_config"]).read_text(encoding="utf-8"))

# The sentence of plan section 2, verbatim (declared before any code or run; amended before any run by owner rounds 24
# and 26). Split across string pieces only for line length.
GATE = ("for every gated mesh, at least 5 gated meshes, taking the worst of 3 seeds: on the held-out unseen directions "
        "(cap_holdout) at distance shells 2, 4 and 8: pooled cost of the network arm (the exact back-face triangles plus "
        "the groups the network calls hidden) / pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over "
        "whole directions < 1, pooled cost below more than half of the measured panel members, pooled cost below "
        "bvh-index, below the better of the two fixed-plane arms (the best constant over SAH trees and the best static "
        "root over bvh-index, each chosen on training views only) and below the exact back-face arm, and on every one of "
        "those views at most 10 % of the rays that hit the full mesh, on a 64 x 64 grid aimed at the mesh's bounding disc, "
        "land on a removed triangle. A mesh is gated when at least 50 % of its triangles are in closed components, read "
        "before any label run; a gated mesh whose exact back-face arm has holes above the larger of 0.1 % and one ray on a "
        "view is treated as open; every other mesh is reported beside the gate, and fewer than 5 gated meshes ends the "
        "run INCOMPLETE.")

LOWER_IS_BETTER = ["ratio_vs_sah", "ci_upper", "ratio_vs_bvh_index", "ratio_vs_best_fixed", "ratio_vs_backface",
                   "worst_view_hole_share"]
HIGHER_IS_BETTER = ["panel_beaten_fraction"]

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("ratio_vs_sah", "<", 1.0),
              Criterion("ci_upper", "<", 1.0),
              Criterion("panel_beaten_fraction", ">", 0.5),
              Criterion("ratio_vs_bvh_index", "<", 1.0),
              Criterion("ratio_vs_best_fixed", "<", 1.0),
              Criterion("ratio_vs_backface", "<", 1.0),
              Criterion("worst_view_hole_share", "<=", 0.10)),
    quantifier_phrase="for every gated mesh",
    min_units=int(CFG["min_meshes"]),
    model_scored=True,
    baseline="the default SAH tree (ratio_vs_sah); plain bvh-index on the same cap views and rays (ratio_vs_bvh_index); "
             "the better of the two fixed-plane arms, each chosen on training views (ratio_vs_best_fixed: the best "
             "constant over SAH trees and the best static root over bvh-index); the exact back-face arm "
             "(ratio_vs_backface)",
    min_views_full=BAR.DIRECTIONS, min_seeds_full=3,
    notes="counted composite (node tests x 1.0 + triangle tests x 1.2); CI upper over whole directions; each criterion "
          "is the worst of 3 seeds; gated views are the cap directions at shells 2, 4 and 8 (108 per mesh); a hole is a "
          "ray that hits the full mesh on a removed triangle; a mesh is gated at a closed share of at least "
          "min_closed_share and is demoted (not gated) when its back-face arm has holes above the tolerance; the "
          "beside-gate meshes, the closed share, the arm bytes, the interleaved split and the measured arm are reported, "
          "never gated")
DECLARED = ("Gate declared before any code or run and amended before any run by owner rounds 24 and 26 "
            "(plan_view_culled_imposter_buckets.md section 2)")


# -- pure rules that the flow adds (tested without binaries) ---------------------------------------------

def guarded(fn):
    """A ValueError from a pure rule (bucket_core, train_masks) inside a stage body ends the stage as StepFailed, so the
    run writes a verdict instead of a traceback (CODE-06). The pipeline catches StepFailed, not ValueError."""
    @functools.wraps(fn)
    def run(ctx: Context):
        try:
            return fn(ctx)
        except ValueError as exc:
            raise fc.StepFailed(f"a pure rule rejected its input: {exc}") from exc
    return run


def mesh_args(mesh: str) -> List[Any]:
    """[] for the bunny (the tools' own SHA-checked default); else ["--mesh", path] after the sha256 check."""
    entry = PANEL["meshes"][mesh]
    if entry is None:
        return []
    path = fc.REPO / entry["path"]
    if not path.is_file():
        raise fc.StepFailed(f"{entry['path']} is missing")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != entry["sha256"]:
        raise fc.StepFailed(f"{entry['path']}: sha256 {digest}, expected {entry['sha256']}")
    return ["--mesh", path]


def _num(v: Any) -> str:
    return f"{float(v):.17g}"


def geometry_args(info: Dict[str, Any], directions: int) -> List[str]:
    """The tool's common geometry arguments of one mesh (info is that mesh's entry of the prepare stage)."""
    return ["--target", ",".join(_num(v) for v in info["rig_centre"]),
            "--shell-distances", ",".join(_num(v) for v in info["distances"]),
            "--directions", str(int(directions)),
            "--max-group", str(int(CFG["max_group"])), "--margin", _num(CFG["margin"]),
            "--bucket", str(int(CFG["bucket"])), "--bins", str(int(CFG["bins"])),
            "--ct", _num(CFG["ct"]), "--ci", _num(CFG["ci"])]


def _jsafe(v: Optional[float]) -> Any:
    """JSON has no infinity: +inf and -inf are stored as the strings "inf" and "-inf"; NaN and None as null."""
    if v is None:
        return None
    v = float(v)
    if math.isnan(v):
        return None
    if math.isinf(v):
        return "inf" if v > 0 else "-inf"
    return v


def _rounded(v: float) -> float:
    return round(float(v), 9) if math.isfinite(v) else float("nan")


def _mean(values: Any) -> float:
    arr = np.asarray(values, np.float64)
    return float(np.mean(arr)) if arr.size else math.nan


def _threads() -> int:
    return max(1, os.cpu_count() or 1)


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _f(v: Any) -> str:
    return f"{v:.6f}" if isinstance(v, (int, float)) and math.isfinite(v) else "n/a"


def _show(v: Any) -> str:
    return "n/a" if v is None else str(v)


def far_views(rows: Any, data: Any) -> np.ndarray:
    """The rows whose distance shell is one of the far shells (2, 4, 8), sorted."""
    return BC.far_rows(np.asarray(rows, np.int64), data.shell_id, CFG["far_shell_indices"])


def write_rows(path: Path, rows: Any) -> Path:
    """The tool's --view-rows file: one pose row number per line, no header."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{int(r)}\n" for r in rows), encoding="utf-8")
    return path


def arm_bytes(path: Path) -> Dict[str, int]:
    """Bytes per arm of the entry trees, from the measure output's _entries.csv (reported, never gated). Only rows that
    built a tree (removed_triangles > 0) count; the shared full tree is not in these rows and is not added."""
    totals: Dict[str, int] = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if not float(row["removed_triangles"]) > 0:
                continue
            totals[row["arm"]] = totals.get(row["arm"], 0) + int(float(row["bytes"]))
    return totals


def csv_rows(path: Path) -> List[Dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def check_backface_holes(mesh: str, prefix: Path, stress_required: bool = True) -> Dict[str, Any]:
    """A back face of a closed component is never its closest hit, so a hole in the backface arm is a bug unless it is a
    float tie on a shared silhouette edge. A view is over tolerance when its holes exceed BC.hole_allowance (the larger of
    the share and one ray); only this per-view test decides over_tolerance (round 26, item 4). Stress rows are reported
    only (plan section 7): their worst share enters worst_share, never over_tolerance. Over tolerance does not raise: the
    mesh is demoted by measure_stage. Raises StepFailed for a missing backface arm or views file, and for a missing stress
    file when stress_required. Returns the largest share seen and whether any view is over."""
    tol = float(CFG["backface_hole_tolerance"])
    views_path = Path(f"{prefix}_views.csv")
    if not views_path.is_file():
        raise fc.StepFailed(f"{mesh}: {views_path.name} is missing from the measure output")
    views = BC.read_views_csv(views_path)
    if "backface" not in views:
        raise fc.StepFailed(f"{mesh}: the measure output has no backface arm")
    arm = views["backface"]
    worst, _ = BC.worst_hole_share(arm, arm.view)
    over = bool(np.any(arm.holes > BC.hole_allowance(arm.hit_rays, tol)))
    stress = Path(f"{prefix}_stress.csv")
    if stress.is_file():
        stress_rows = [r for r in csv_rows(stress) if r["arm"] == "backface"]
    elif stress_required:
        raise fc.StepFailed(f"{mesh}: {stress.name} is missing from the measure output")
    else:
        stress_rows = []
    shares = []
    for r in stress_rows:
        shares.append(float(r["worst_hole_share"]))
    seen = [v for v in [float(worst), *shares] if math.isfinite(v)]
    return {"worst_share": float(max(seen)) if seen else 0.0, "over_tolerance": over}


def reported_arms(prefix: Path, arms: Dict[str, Any], rows: np.ndarray) -> Dict[str, Any]:
    """Reported, never gated, per arm on `rows`: tree size (kept triangles and nodes of the frustum query), hole shares,
    fallback views, triangles removed, build seconds (concurrent wall time, not counted), and the stress and path rows.
    Also the per-view normal-cone baseline on the same rows (exact eye, radius 0, no hole count)."""
    entries = csv_rows(Path(f"{prefix}_entries.csv"))
    stress = csv_rows(Path(f"{prefix}_stress.csv"))
    paths = csv_rows(Path(f"{prefix}_paths.csv"))
    out: Dict[str, Any] = {}
    for name, arm in arms.items():
        pos = BC.view_positions(arm, rows)
        shares = BC.hole_share(arm.holes[pos], arm.hit_rays[pos])
        finite = shares[np.isfinite(shares)]
        own_entries = [r for r in entries if r["arm"] == name]
        removed = [float(r["removed_triangles"]) for r in own_entries]
        built = [float(r["build_seconds"]) for r in own_entries]
        stress_share = [float(r["worst_hole_share"]) for r in stress if r["arm"] == name]
        stress_share = [v for v in stress_share if math.isfinite(v)]
        own_paths = [r for r in paths if r["arm"] == name]
        path_share = [float(r["worst_hole_share"]) for r in own_paths]
        path_share = [v for v in path_share if math.isfinite(v)]
        out[name] = {"cull_visible": _mean(arm.cull_visible[pos]), "cull_nodes": _mean(arm.cull_node_tests[pos]),
                     "mean_hole_share": _mean(finite),
                     "worst_hole_share": float(BC.worst_hole_share(arm, rows)[0]),
                     "fallback_views": int(np.sum(arm.entry[pos] == -1)),
                     "mean_removed_triangles": _mean(removed), "mean_build_seconds": _mean(built),
                     "stress_worst_hole_share": max(stress_share) if stress_share else math.nan,
                     "path_swaps": sum(int(r["swaps"]) for r in own_paths),
                     "path_fallback_frames": sum(int(r["fallback_frames"]) for r in own_paths),
                     "path_cost": sum(float(r["cost"]) for r in own_paths),
                     "path_worst_hole_share": max(path_share) if path_share else math.nan}
    submitted = {int(r["view"]): float(r["triangles_submitted"]) for r in csv_rows(Path(f"{prefix}_normal_cone.csv"))}
    return {"arms": out, "normal_cone_triangles": _mean([submitted[int(v)] for v in rows])}


def _ratio(num: float, den: float) -> float:
    return R.ratio(float(num), float(den))


# -- stages ------------------------------------------------------------------------------------------------

def pins_stage() -> Stage:
    def fn(ctx: Context):
        problems = W.pin_problems(CFG["pins"], fc.REPO)
        if any("pinned " in p for p in problems):
            raise fc.StepFailed("configs/buckets.json pins: imported files do not match their pins: "
                                + "; ".join(problems))
        if problems:
            raise Incomplete("configs/buckets.json pins: imported files are not pinned yet: " + "; ".join(problems))
        return {"pins": CFG["pins"]}
    return Stage("pins", guarded(fn), "sha256 of the imported files of ideas 73, 75 and 78")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built (build it with cpp/build_tool.bat); the flow cannot run "
                             "without the tool")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "the tool exists, then --self-check (kept triangles, boxes, closest hit, ball, "
                                      "closure)")


def prepare_stage() -> Stage:
    def fn(ctx: Context):
        meshes: Dict[str, Any] = {}
        gated: List[str] = []
        beside: List[Dict[str, Any]] = []
        for mesh in ctx.p["mesh_names"]:
            problem = W.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"], mesh)
            if problem is not None:
                raise Incomplete(problem)
            data = BAR.load_mesh(mesh)
            rig_centre, radii, fovy = BC.pose_frame(BAR.PANEL_DIR / mesh / "poses.csv")
            distances = radii[CFG["far_shell_indices"]]
            cap_y = BC.cap_min_y(data.key_direction, data.cap_rows)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            info = {"rig_centre": [float(v) for v in rig_centre], "distances": [float(v) for v in distances]}
            str_args = [str(a) for a in mesh_args(mesh)]
            fc.run([TOOL, "--mode", "prepare", "--out-dir", folder, *str_args,
                    *geometry_args(info, ctx.p["directions"])], log=folder / "prepare.log")
            topo_path = folder / "topology.json"
            if not topo_path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {topo_path.name}")
            topology = json.loads(topo_path.read_text(encoding="utf-8"))
            closed_share = (float(topology["closed_triangles"]) / float(topology["triangles"])
                            if topology["triangles"] else 0.0)
            is_gated = BC.is_gated(int(topology["closed_triangles"]), int(topology["triangles"]),
                                   float(CFG["min_closed_share"]))
            if ctx.mode != "full" and not is_gated:
                print(f"  {mesh}: closed share {closed_share:.6f} is below min_closed_share {CFG['min_closed_share']}; "
                      "quick mode treats it as gated anyway")
                is_gated = True
            meshes[mesh] = {"dir": _rel(ctx, folder), "mesh_args": str_args,
                            "rig_centre": info["rig_centre"], "distances": info["distances"],
                            "unit_radius": float(radii[BAR.UNIT_SHELL]), "fovy": float(fovy),
                            "cap_min_y": float(cap_y), "triangles": int(topology["triangles"]),
                            "closed_share": float(closed_share), "gated": bool(is_gated),
                            "topology": topology}
            if is_gated:
                gated.append(mesh)
                state = "gated"
            else:
                reason = (f"closed share {closed_share:.6f} is below min_closed_share {CFG['min_closed_share']}; "
                          "no labels, no network, reported beside the gate")
                beside.append({"mesh": mesh, "closed_share": float(closed_share), "reason": reason})
                state = "beside the gate"
            print(f"  {mesh}: {topology['triangles']} triangles, {topology['closed_components']} closed components, "
                  f"closed share {closed_share:.6f}, {state}, covering radius {topology['covering_radius_rad']}")
        if ctx.mode == "full" and len(gated) < int(CFG["min_meshes"]):
            raise Incomplete(f"{len(gated)} gated meshes of {len(meshes)} prepared, fewer than min_meshes "
                             f"{CFG['min_meshes']} (closed share at least {CFG['min_closed_share']}); the run is "
                             "INCOMPLETE")
        ctx.metrics["meshes_prepared"] = len(meshes)
        ctx.metrics["meshes_gated"] = len(gated)
        return {"meshes": meshes, "gated": gated, "beside": beside}
    return Stage("prepare", guarded(fn), "per mesh: the tool's prepare mode and the closed share; gated and beside meshes")


def labels_stage() -> Stage:
    def fn(ctx: Context):
        prep = ctx.out["meshes"]
        order = sorted(ctx.out["gated"], key=lambda m: (int(prep[m]["triangles"]), m))
        poses, rays = int(CFG["label_poses"]), int(CFG["rays"])
        threads = _threads()
        measured: List[str] = []
        skipped: List[Dict[str, Any]] = []
        seconds: Dict[str, float] = {}
        previous: Optional[Tuple[str, int, int, float]] = None
        for mesh in order:
            info = prep[mesh]
            triangles = int(info["triangles"])
            folder = ctx.root / info["dir"]
            entries = int(BC.read_bucket_csv(folder / "bucket.csv").radius.shape[0])
            problem = W.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"], mesh)
            if problem is not None:
                raise Incomplete(problem)
            if previous is not None:
                prev_mesh, prev_entries, prev_tri, prev_s = previous
                prev_work = BC.label_work(prev_entries, poses, rays, prev_tri)
                work = BC.label_work(entries, poses, rays, triangles)
                projected = prev_s * work / prev_work if prev_work > 0 else math.inf
                if projected > float(CFG["max_projected_seconds"]):
                    reason = (f"projected {projected:.0f} s from {prev_mesh} ({prev_s:.1f} s for {prev_tri} triangles, "
                              f"scaled by counted label work), above max_projected_seconds {CFG['max_projected_seconds']}")
                    skipped.append({"mesh": mesh, "triangles": triangles, "projected_seconds": _jsafe(projected),
                                    "reason": reason})
                    print(f"  {mesh}: skipped, {reason}")
                    continue
            t0 = time.time()
            fc.run([TOOL, *info["mesh_args"], *geometry_args(info, ctx.p["directions"]), "--mode", "labels",
                    "--out-dir", folder, "--poses-per-entry", poses, "--rays", rays,
                    "--seed", int(CFG["label_seed"]), "--cap-min-y", _num(info["cap_min_y"]),
                    "--fovy", _num(info["fovy"]), "--budget", _num(CFG["budget"]), "--threads", threads],
                   log=folder / "labels.log")
            elapsed = time.time() - t0
            for name in ("labels_max.bin", "measured_remove.bin", "label_poses.csv"):
                if not (folder / name).is_file():
                    raise fc.StepFailed(f"{mesh}: the labels mode wrote no {name}")
            measured.append(mesh)
            seconds[mesh] = round(elapsed, 1)
            previous = (mesh, entries, triangles, elapsed)
            print(f"  {mesh}: labels in {elapsed:.1f} s on {threads} threads")
        ctx.metrics["meshes_measured"] = len(measured)
        ctx.metrics["meshes_label_skipped"] = len(skipped)
        if skipped:
            reasons = "; ".join(f"{x['mesh']}: {x['reason']}" for x in skipped)
            raise Incomplete(f"{len(skipped)} gated mesh(es) skipped by the label-time rule, a missing unit; the run is "
                             f"INCOMPLETE ({reasons})")
        return {"measured": measured, "label_seconds": seconds, "label_threads": threads}
    return Stage("labels", guarded(fn), "measured labels per entry for gated meshes, cheapest first; a skip is INCOMPLETE")


def precheck_stage() -> Stage:
    def fn(ctx: Context):
        prep = ctx.out["meshes"]
        ratios: Dict[str, float] = {}
        parity: Dict[str, Dict[str, float]] = {}
        for mesh in ctx.out["measured"]:
            info = prep[mesh]
            folder = ctx.root / info["dir"]
            data = BAR.load_mesh(mesh)
            train_far = far_views(data.train_rows, data)
            out = ctx.stage_dir / mesh
            rows_file = write_rows(out / "train_far_rows.txt", train_far)
            prefix = out / "precheck"
            fc.run([TOOL, *info["mesh_args"], *geometry_args(info, ctx.p["directions"]), "--mode", "measure",
                    "--poses", BAR.PANEL_DIR / mesh / "poses.csv", "--view-rows", rows_file, "--out", prefix,
                    "--rays", int(CFG["rays"]), "--fovy", _num(info["fovy"]), "--threads", _threads(),
                    "--stress-poses", 0, "--stress-seed", int(CFG["stress_seed"]), "--path-frames", 0,
                    "--arm", f"measured=backface+mask:{folder / 'measured_remove.bin'}"], log=out / "precheck.log")
            arms = BC.read_views_csv(Path(f"{prefix}_views.csv"))
            plain = BC.arm_cost(arms["plain"], train_far)
            measured_cost = BC.arm_cost(arms["measured"], train_far)
            panel = BAR.panel_on(mesh, train_far)
            tool_err = R.parity_error(plain, panel["bvh-index"])
            if not R.parity_ok(tool_err, float(CFG["parity_tolerance"])):
                raise fc.StepFailed(f"{mesh}: plain bvh-index pooled differs from the panel's by {tool_err!r}, above "
                                    f"{CFG['parity_tolerance']:g}; the tool and the panel do not count the same tree")
            sah_err = W.sah_parity_error(panel["default-sah"], data.sah[train_far])
            if not R.parity_ok(sah_err, float(CFG["sah_parity_tolerance"])):
                raise fc.StepFailed(f"{mesh}: default SAH pooled differs from sahCost by {sah_err!r}, above "
                                    f"{CFG['sah_parity_tolerance']:g}")
            ratio = R.ratio(_mean(measured_cost), _mean(plain))
            if not math.isfinite(ratio):
                raise fc.StepFailed(f"{mesh}: the measured/plain ratio on training views is undefined")
            ratios[mesh] = ratio
            parity[mesh] = {"plain_vs_panel": tool_err, "sah_vs_sahcost": sah_err}
            ctx.metrics[f"measured_vs_plain_{mesh}"] = _rounded(ratio)
            print(f"  {mesh}: measured / plain on training views {ratio:.6f}")
        losing = {m: r for m, r in ratios.items() if r >= 1.0}
        if losing:
            detail = ("NOTHING TO LEARN: the measured-label oracle must cost less than plain bvh-index on every gated "
                      "mesh on the training views, and does not for " + ", ".join(
                          f"{m} (measured / plain {r:.6f})" for m, r in sorted(losing.items()))
                      + "; no model is trained")
            if ctx.mode == "full":
                raise GateFailed(detail)
            print(detail)
        return {"measured_vs_plain": ratios, "precheck_parity": parity}
    return Stage("precheck", guarded(fn), "measured oracle versus plain bvh-index on training views; parity; "
                                          "NOTHING TO LEARN")


def train_stage() -> Stage:
    def fn(ctx: Context):
        prep = ctx.out["meshes"]
        budget = float(CFG["budget"])
        train_cfg = CFG["train"]
        trained: Dict[str, Any] = {}
        reported: Dict[str, Any] = {}
        provenance: List[Dict[str, Any]] = []
        for mesh in ctx.out["measured"]:
            info = prep[mesh]
            folder = ctx.root / info["dir"]
            out = ctx.stage_dir / mesh
            out.mkdir(parents=True, exist_ok=True)
            bucket = BC.read_bucket_csv(folder / "bucket.csv")
            groups = BC.read_groups_csv(folder / "groups.csv")
            E, G = int(bucket.radius.shape[0]), int(groups.removable.shape[0])
            labels = folder / "labels_max.bin"
            share_max = BC.read_float_matrix(labels, E, G)
            traced = BC.read_label_poses_csv(folder / "label_poses.csv")
            removable = np.asarray(groups.removable, bool)
            usable = BC.trainable_mask(share_max, removable)
            rig_centre = np.asarray(info["rig_centre"], np.float64)
            cap_min_y = float(info["cap_min_y"])
            min_traced = int(train_cfg["min_traced"])
            fit, calib = BC.inner_entries(bucket, traced, float(train_cfg["inner_fraction"]), rig_centre, cap_min_y,
                                          min_traced)
            fit_mask = np.zeros((E, G), bool)
            fit_mask[fit] = usable[fit]
            calib_mask = np.zeros((E, G), bool)
            calib_mask[calib] = usable[calib]
            fit_rows = np.flatnonzero(fit_mask.reshape(-1))
            calib_rows = np.flatnonzero(calib_mask.reshape(-1))
            per_seed: Dict[str, Any] = {}
            if not fit_mask.any():
                for name in ("lookup", "margin"):
                    path = out / f"{name}.mask"
                    BC.write_mask(path, np.zeros((E, G), bool))
                    reported.setdefault(mesh, {})[name] = _rel(ctx, path)
                reported[mesh]["margin_tau"] = None
                for seed in ctx.p["seeds"]:
                    path = out / f"net_seed{seed}.mask"
                    BC.write_mask(path, np.zeros((E, G), bool))
                    per_seed[str(seed)] = {"mask": _rel(ctx, path), "tau": None, "first_loss": None, "final_loss": None,
                                           "ring_auc": None, "removed_fraction": None, "best_step": None,
                                           "steps_run": 0, "calibration_failed": True}
                print(f"  {mesh}: no usable training rows in the fit entries; all-False masks, no provenance")
                trained[mesh] = per_seed
                continue
            # Reported only, once per mesh: the nearest labelled entry on the same shell, and the back-face margin.
            measured_remove = BC.read_mask(folder / "measured_remove.bin", E, G)
            lookup = BC.nearest_entry_mask(bucket, traced, measured_remove, rig_centre, cap_min_y, min_traced)
            score = BC.group_margin(bucket, groups, rig_centre)
            tau_m = BC.calibrate_threshold(score[calib], share_max[calib], removable, budget)
            margin = (BC.mask_from_probs(score, tau_m, removable) if math.isfinite(tau_m)
                      else np.zeros((E, G), bool))
            lookup_path, margin_path = out / "lookup.mask", out / "margin.mask"
            BC.write_mask(lookup_path, lookup)
            BC.write_mask(margin_path, margin)
            reported[mesh] = {"lookup": _rel(ctx, lookup_path), "margin": _rel(ctx, margin_path),
                              "margin_tau": _jsafe(tau_m)}
            X = BC.features(bucket, groups, rig_centre, float(info["unit_radius"]))
            visible = np.asarray(BC.visible_labels(share_max, budget), np.float32).reshape(-1)
            weights = TM.make_weights(visible[fit_rows], train_cfg["false_removal_weight"])
            ring = calib_rows.size > 0
            ring_weights = TM.make_weights(visible[calib_rows], train_cfg["false_removal_weight"]) if ring else None
            labels_sha = fc.sha256_file(labels)
            eval_sha = fc.sha256_file(BAR.PANEL_DIR / mesh / "poses.csv")
            for seed in ctx.p["seeds"]:
                cfg = dict(train_cfg)
                cfg["steps"] = int(ctx.p["steps"])
                result = TM.train_visibility(X[fit_rows], visible[fit_rows], weights, seed=int(seed), cfg=cfg,
                                             out_dir=out,
                                             ring_features=X[calib_rows] if ring else None,
                                             ring_visible=visible[calib_rows] if ring else None,
                                             ring_weights=ring_weights)
                probs = np.asarray(TM.predict_visible(result["onnx"], X), np.float64).reshape(E, G)
                tau = BC.calibrate_threshold(probs[calib], share_max[calib], removable, budget)
                failed = not math.isfinite(tau)
                if failed:
                    mask = np.zeros((E, G), bool)
                    print(f"  {mesh} seed {seed}: calibration failed (tau {tau}); the mask is all False")
                else:
                    mask = BC.mask_from_probs(probs, tau, removable)
                mask_path = out / f"net_seed{seed}.mask"
                BC.write_mask(mask_path, mask)
                ring_auc = BC.ring_auc(probs[calib], share_max[calib], removable)
                removed = BC.removed_fraction(mask[calib], removable)
                onnx_path = Path(result["onnx"])
                provenance.append({"csv": _rel(ctx, mask_path), "onnx": _rel(ctx, onnx_path), "mode": "group-mask",
                                   "rows": int(E * G), "model_sha256": fc.sha256_file(onnx_path),
                                   "train_dataset_sha256": labels_sha, "eval_dataset_sha256": eval_sha})
                per_seed[str(seed)] = {"mask": _rel(ctx, mask_path), "tau": _jsafe(tau),
                                       "first_loss": _jsafe(result["first_loss"]),
                                       "final_loss": _jsafe(result["final_loss"]),
                                       "ring_auc": _jsafe(ring_auc), "removed_fraction": _jsafe(removed),
                                       "best_step": int(result["best_step"]), "steps_run": int(result["steps_run"]),
                                       "calibration_failed": bool(failed),
                                       "threads": result["threads"], "torch_version": result["torch_version"]}
                print(f"  {mesh} seed {seed}: loss {result['first_loss']:.4f} -> {result['final_loss']:.4f}, "
                      f"tau {tau}, ring AUC {ring_auc:.4f}, best step {result['best_step']} of {result['steps_run']}")
            trained[mesh] = per_seed
        return {"trained": trained, "reported_masks": reported, "prediction_provenance": provenance}
    return Stage("train", guarded(fn), "per gated mesh and seed: residual MLP with a ring, conformal threshold, ONNX, "
                                       "group masks; lookup and margin masks reported only")


def measure_stage() -> Stage:
    def fn(ctx: Context):
        prep = ctx.out["meshes"]
        results: Dict[str, str] = {}
        checks: Dict[str, Dict[str, Any]] = {}
        demoted: Dict[str, str] = {}
        tol = float(CFG["backface_hole_tolerance"])
        for mesh in ctx.out["gated"]:
            info = prep[mesh]
            folder = ctx.root / info["dir"]
            data = BAR.load_mesh(mesh)
            far = far_views(np.arange(BAR.VIEWS, dtype=np.int64), data)
            out = ctx.stage_dir / mesh
            rows_file = write_rows(out / "far_rows.txt", far)
            prefix = out / "measure"
            reported = ctx.out["reported_masks"][mesh]
            arms = ["--arm", "backface=backface", "--arm", "view_exact=view_exact",
                    "--arm", f"measured=backface+mask:{folder / 'measured_remove.bin'}",
                    "--arm", f"lookup=backface+mask:{ctx.root / reported['lookup']}",
                    "--arm", f"margin=backface+mask:{ctx.root / reported['margin']}"]
            for seed in ctx.p["seeds"]:
                mask = ctx.root / ctx.out["trained"][mesh][str(seed)]["mask"]
                arms += ["--arm", f"net_seed{seed}=backface+mask:{mask}"]
            fc.run([TOOL, *info["mesh_args"], *geometry_args(info, ctx.p["directions"]), "--mode", "measure",
                    "--poses", BAR.PANEL_DIR / mesh / "poses.csv", "--view-rows", rows_file, "--out", prefix,
                    "--rays", int(CFG["rays"]), "--fovy", _num(info["fovy"]), "--threads", _threads(),
                    "--stress-poses", int(CFG["stress_poses"]), "--stress-seed", int(CFG["stress_seed"]),
                    "--path-frames", int(CFG["path_frames"]), *arms], log=out / "measure.log")
            check = check_backface_holes(mesh, prefix)
            checks[mesh] = check
            if check["over_tolerance"]:
                demoted[mesh] = (f"backface arm holes above the larger of {tol} of the hit rays and one ray on a view "
                                 f"(worst share {check['worst_share']:.6f}); treated as open, reported beside the gate")
                print(f"  {mesh}: demoted, {demoted[mesh]}")
            results[mesh] = _rel(ctx, prefix)
            print(f"  {mesh}: measured {len(far)} far views")
        for entry in ctx.out["beside"]:
            mesh = entry["mesh"]
            info = prep[mesh]
            folder = ctx.root / info["dir"]
            data = BAR.load_mesh(mesh)
            far = far_views(np.arange(BAR.VIEWS, dtype=np.int64), data)
            out = ctx.stage_dir / mesh
            rows_file = write_rows(out / "far_rows.txt", far)
            prefix = out / "measure"
            fc.run([TOOL, *info["mesh_args"], *geometry_args(info, ctx.p["directions"]), "--mode", "measure",
                    "--poses", BAR.PANEL_DIR / mesh / "poses.csv", "--view-rows", rows_file, "--out", prefix,
                    "--rays", int(CFG["rays"]), "--fovy", _num(info["fovy"]), "--threads", _threads(),
                    "--stress-poses", 0, "--stress-seed", int(CFG["stress_seed"]), "--path-frames", 0,
                    "--arm", "backface=backface", "--arm", "view_exact=view_exact"], log=out / "measure.log")
            checks[mesh] = check_backface_holes(mesh, prefix, stress_required=False)
            results[mesh] = _rel(ctx, prefix)
            print(f"  {mesh}: beside the gate, measured {len(far)} far views with backface and view_exact")
        return {"results": results, "backface_checks": checks, "demoted": demoted}
    return Stage("measure", guarded(fn), "far views: gated arms with holes per view, stress and paths; beside meshes: "
                                         "backface and view_exact")


def score_stage() -> Stage:
    def fn(ctx: Context):
        prep = ctx.out["meshes"]
        seeds = [int(s) for s in ctx.p["seeds"]]
        demoted = ctx.out["demoted"]
        scores: Dict[str, Any] = {}
        beside: Dict[str, Any] = {}
        for mesh in ctx.out["gated"]:
            info = prep[mesh]
            joined_rel = f"{CFG['joined_root']}/{mesh}/joined.npz"
            joined_path = fc.REPO / joined_rel
            if not joined_path.is_file():
                raise Incomplete(f"{joined_rel} is missing (idea 75's measure stage writes it); the fixed-plane arms "
                                 "cannot be scored without it")
            with np.load(joined_path) as z:
                joined = np.asarray(z["joined"], np.float64)
                plain_all = np.asarray(z["plain"], np.float64)
            data = BAR.load_mesh(mesh)
            far_all = far_views(np.arange(BAR.VIEWS, dtype=np.int64), data)
            train_far = far_views(data.train_rows, data)
            cap_far = far_views(data.cap_rows, data)
            prefix = ctx.root / ctx.out["results"][mesh]
            arms = BC.read_views_csv(Path(f"{prefix}_views.csv"))
            panel = BAR.panel_on(mesh, cap_far)
            fixed = W.fixed_arms(joined, plain_all, data.cost, data.sah, train_far, cap_far)
            sah_pooled = _mean(data.sah[cap_far])
            plain_pooled = _mean(BC.arm_cost(arms["plain"], cap_far))
            per_seed: List[Dict[str, Any]] = []
            for seed in seeds:
                arm = arms[f"net_seed{seed}"]
                cost = BC.arm_cost(arm, cap_far)
                bar = BAR.bar_row(mesh, cost, data, cap_far, panel)
                pooled = float(np.mean(cost))
                worst_share, left_out = BC.worst_hole_share(arm, cap_far)
                gate = {"ratio_vs_sah": bar["ratio_vs_sah"], "ci_upper": bar["ci_upper"],
                        "panel_beaten_fraction": bar["panel_beaten_fraction"],
                        "ratio_vs_bvh_index": W.ratio_vs_bvh_index(pooled, plain_pooled),
                        "ratio_vs_best_fixed": W.ratio_vs_best_fixed(pooled, fixed),
                        "ratio_vs_backface": _ratio(pooled, _mean(BC.arm_cost(arms["backface"], cap_far))),
                        "worst_view_hole_share": float(worst_share)}
                per_seed.append({"seed": seed, "gate": gate, "bar": bar, "pooled": pooled,
                                 "views_left_out": int(left_out)})
            is_demoted = mesh in demoted
            gate_row = BC.worst_of_seeds([s["gate"] for s in per_seed], LOWER_IS_BETTER, HIGHER_IS_BETTER)
            arms_vs_sah = {name: _ratio(_mean(BC.arm_cost(arm, cap_far)), sah_pooled) for name, arm in arms.items()}
            _, held = BAR.interleaved_rows(data)
            held_far = np.intersect1d(np.asarray(held, np.int64), far_all)
            s = {"triangles": int(info["triangles"]), "gate": gate_row, "per_seed": per_seed,
                 "demoted": is_demoted, "demoted_reason": demoted.get(mesh, ""),
                 "arms_vs_sah": arms_vs_sah,
                 "measured_vs_plain": float(ctx.out["measured_vs_plain"][mesh]),
                 "view_exact_vs_plain": _ratio(_mean(BC.arm_cost(arms["view_exact"], cap_far)), plain_pooled),
                 "measured_vs_plain_cap": _ratio(_mean(BC.arm_cost(arms["measured"], cap_far)), plain_pooled),
                 "constant_plane": fixed["constant_plane"], "static_plane": fixed["static_plane"],
                 "constant_vs_sah": _ratio(fixed["constant_pooled"], sah_pooled),
                 "static_vs_bvh_index": _ratio(fixed["static_pooled"], plain_pooled),
                 "interleaved_far": {"rows": int(held_far.size),
                                     "net_ratio_vs_sah": {str(s_): _ratio(_mean(BC.arm_cost(arms[f"net_seed{s_}"], held_far)),
                                                                         _mean(data.sah[held_far])) for s_ in seeds}},
                 "closed_triangle_share": float(info["closed_share"]),
                 "arm_bytes": arm_bytes(Path(f"{prefix}_entries.csv")),
                 "precheck_parity": ctx.out["precheck_parity"][mesh],
                 "backface_worst_hole_share": float(ctx.out["backface_checks"][mesh]["worst_share"]),
                 "reported": reported_arms(prefix, arms, cap_far),
                 "rows": {"far": int(far_all.size), "train_far": int(train_far.size), "cap_far": int(cap_far.size)}}
            scores[mesh] = s
            if not is_demoted:
                for c in GATE_SPEC.criteria:
                    ctx.metrics[f"{c.metric}_{mesh}"] = _rounded(gate_row[c.metric])
            print(f"  {mesh}: worst-seed ratio vs SAH {_f(gate_row['ratio_vs_sah'])}, hole share "
                  f"{_f(gate_row['worst_view_hole_share'])}" + (" (demoted)" if is_demoted else ""))
        for entry in ctx.out["beside"]:
            mesh = entry["mesh"]
            data = BAR.load_mesh(mesh)
            prefix = ctx.root / ctx.out["results"][mesh]
            arms = BC.read_views_csv(Path(f"{prefix}_views.csv"))
            cap_far = far_views(data.cap_rows, data)
            sah_pooled = _mean(data.sah[cap_far])
            beside[mesh] = {"triangles": int(prep[mesh]["triangles"]),
                            "closed_triangle_share": float(entry["closed_share"]), "reason": entry["reason"],
                            "plain_vs_sah": _ratio(_mean(BC.arm_cost(arms["plain"], cap_far)), sah_pooled),
                            "backface_vs_sah": _ratio(_mean(BC.arm_cost(arms["backface"], cap_far)), sah_pooled),
                            "view_exact_vs_sah": _ratio(_mean(BC.arm_cost(arms["view_exact"], cap_far)), sah_pooled),
                            "backface_worst_hole_share": float(ctx.out["backface_checks"][mesh]["worst_share"]),
                            "rows": {"cap_far": int(cap_far.size)}}
            print(f"  {mesh}: beside the gate, backface vs SAH {_f(beside[mesh]['backface_vs_sah'])}")
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps({"gated": scores, "beside": beside}, indent=1, default=float), encoding="utf-8")
        return {"scores": str(path)}
    return Stage("score", guarded(fn), "pooled ratios, CIs, fixed-plane arms, tree sizes, arm bytes; gate rows; beside "
                                       "sections")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        doc = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        gated, beside = doc["gated"], doc["beside"]
        rows = [{"unit": m, **s["gate"]} for m, s in gated.items() if not s["demoted"]]
        full = ctx.mode == "full"
        if full and len(rows) < int(CFG["min_meshes"]):
            raise Incomplete(f"{len(rows)} gated meshes are not demoted, fewer than min_meshes {CFG['min_meshes']}; "
                             "the run is INCOMPLETE")
        expected = len(rows) if full else int(ctx.p["expected_units"])
        result = GATE_SPEC.evaluate(rows, expected=expected)
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} meshes pass ({result.detail}).", "",
                 "## Gate criteria per mesh (worst of the seeds; demoted meshes shown, not gated)", "",
                 "| mesh | triangles | closed share | ratio vs SAH | CI upper | panel beaten | ratio vs bvh-index "
                 "| ratio vs best fixed | ratio vs back-face | worst hole share | gate |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
        for m, s in gated.items():
            g = s["gate"]
            if s["demoted"]:
                status = "demoted (not gated)"
            else:
                status = "pass" if GATE_SPEC.unit_passes({"unit": m, **g}) else "fail"
            lines.append(f"| {m} | {s['triangles']} | {_f(s['closed_triangle_share'])} | {_f(g['ratio_vs_sah'])} | "
                         f"{_f(g['ci_upper'])} | {_f(g['panel_beaten_fraction'])} | {_f(g['ratio_vs_bvh_index'])} | "
                         f"{_f(g['ratio_vs_best_fixed'])} | {_f(g['ratio_vs_backface'])} | "
                         f"{_f(g['worst_view_hole_share'])} | {status} |")
        lines += ["", "## Beside the gate and demoted meshes, with reasons", "",
                  "| mesh | status | reason |", "|---|---|---|"]
        for m, s in gated.items():
            if s["demoted"]:
                lines.append(f"| {m} | demoted, gated mesh treated as open | {s['demoted_reason']} |")
        for m, b in beside.items():
            lines.append(f"| {m} | beside the gate | {b['reason']} |")
        if not beside and not any(s["demoted"] for s in gated.values()):
            lines.append("| - | none | - |")
        lines += ["", "## Beside the gate (reported, not gated; cap_holdout far views)", "",
                  "| mesh | closed share | plain vs SAH | backface vs SAH | view_exact vs SAH | backface worst hole share |",
                  "|---|---:|---:|---:|---:|---:|"]
        for m, b in beside.items():
            lines.append(f"| {m} | {_f(b['closed_triangle_share'])} | {_f(b['plain_vs_sah'])} | "
                         f"{_f(b['backface_vs_sah'])} | {_f(b['view_exact_vs_sah'])} | "
                         f"{_f(b['backface_worst_hole_share'])} |")
        lines += ["", "## Reported arms per mesh (not gated; cap_holdout)", "",
                  "| mesh | plain vs SAH | backface vs SAH | view_exact vs SAH | measured vs SAH | lookup vs SAH "
                  "| margin vs SAH | measured vs plain | constant plane vs SAH | static root vs bvh-index "
                  "| net vs SAH per seed | closed triangle share |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|"]
        for m, s in gated.items():
            a = s["arms_vs_sah"]
            nets = "; ".join(f"{x['seed']}: {_f(x['gate']['ratio_vs_sah'])}" for x in s["per_seed"])
            lines.append(f"| {m} | {_f(a['plain'])} | {_f(a['backface'])} | {_f(a['view_exact'])} | {_f(a['measured'])} | "
                         f"{_f(a.get('lookup'))} | {_f(a.get('margin'))} | {_f(s['measured_vs_plain_cap'])} | "
                         f"{_f(s['constant_vs_sah'])} | {_f(s['static_vs_bvh_index'])} | {nets} | "
                         f"{_f(s['closed_triangle_share'])} |")
        lines += ["", "## Precheck and parity (training views)", "",
                  "| mesh | measured vs plain | plain vs panel bvh-index (abs error) | default SAH vs sahCost (abs error) |",
                  "|---|---:|---:|---:|"]
        for m, s in gated.items():
            p = s["precheck_parity"]
            lines.append(f"| {m} | {_f(s['measured_vs_plain'])} | {p['plain_vs_panel']:.3e} | {p['sah_vs_sahcost']:.3e} |")
        lines += ["", "## Calibration ring per seed (reported, not gated)", "",
                  "| mesh | seed | ring AUC | removed fraction | best step | steps run | calibration failed |",
                  "|---|---:|---:|---:|---:|---:|---|"]
        for m in gated:
            for seed, t in ctx.out["trained"][m].items():
                lines.append(f"| {m} | {seed} | {_f(t['ring_auc'])} | {_f(t['removed_fraction'])} | "
                             f"{_show(t['best_step'])} | {_show(t['steps_run'])} | "
                             f"{'yes' if t['calibration_failed'] else 'no'} |")
        lines += ["", "## Views left out and rank among the panel (reported, not gated)", "",
                  "| mesh | seed | views left out (no hit ray) | rank among panel |", "|---|---:|---:|---:|"]
        for m, s in gated.items():
            for x in s["per_seed"]:
                lines.append(f"| {m} | {x['seed']} | {x['views_left_out']} | {_show(x['bar'].get('rank_among_panel'))} |")
        lines += ["", "## Label stage (reported, not gated; wall-clock under the machine's load)", "",
                  "| mesh | label seconds | threads |", "|---|---:|---:|"]
        for m in gated:
            lines.append(f"| {m} | {_f(ctx.out['label_seconds'].get(m))} | {ctx.out['label_threads']} |")
        lines += ["", "## Interleaved split, far held rows (reported, not gated)", "",
                  "| mesh | rows | net vs SAH per seed |", "|---|---:|---|"]
        for m, s in gated.items():
            nets = "; ".join(f"{k}: {_f(v)}" for k, v in s["interleaved_far"]["net_ratio_vs_sah"].items())
            lines.append(f"| {m} | {s['interleaved_far']['rows']} | {nets} |")
        lines += ["", "## Tree size and holes (reported, not gated; cap_holdout, far shells)", "",
                  "Frustum culling clips nothing at shells 2, 4 and 8, so these columns are tree sizes, not culling. "
                  "The normal-cone row uses the exact eye (radius 0) and reports no hole share.", "",
                  "| mesh | arm | kept triangles / plain | nodes / plain | mean hole share | worst hole share "
                  "| fallback views | mean triangles removed per entry | mean build seconds (concurrent, not a cost) |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
        for m, s in gated.items():
            rep = s["reported"]
            base = rep["arms"]["plain"]
            for name, a in rep["arms"].items():
                fallback = "n/a" if name == "plain" else str(a["fallback_views"])
                lines.append(f"| {m} | {name} | {_f(_ratio(a['cull_visible'], base['cull_visible']))} | "
                             f"{_f(_ratio(a['cull_nodes'], base['cull_nodes']))} | {_f(a['mean_hole_share'])} | "
                             f"{_f(a['worst_hole_share'])} | {fallback} | {_f(a['mean_removed_triangles'])} | "
                             f"{_f(a['mean_build_seconds'])} |")
            lines.append(f"| {m} | per-view normal cones (exact eye, radius 0) | "
                         f"{_f(_ratio(rep['normal_cone_triangles'], base['cull_visible']))} | n/a | n/a | n/a | n/a | "
                         "n/a | n/a |")
        lines += ["", "## Stress poses and scripted paths (reported, not gated)", "",
                  "| mesh | arm | stress worst hole share | path swaps | path fallback frames | path worst hole share "
                  "| path cost (raw sum; no full-tree baseline) |", "|---|---|---:|---:|---:|---:|---:|"]
        for m, s in gated.items():
            for name, a in s["reported"]["arms"].items():
                if name in ("plain", "view_exact"):
                    continue
                lines.append(f"| {m} | {name} | {_f(a['stress_worst_hole_share'])} | {a['path_swaps']} | "
                             f"{a['path_fallback_frames']} | {_f(a['path_worst_hole_share'])} | {_f(a['path_cost'])} |")
        lines += ["", "## Arm bytes of the entry trees (not charged; rows that built a tree only; the shared full "
                      "tree is not counted)", "", "| mesh | entry-tree bytes by arm |", "|---|---|"]
        for m, s in gated.items():
            lines.append(f"| {m} | " + ", ".join(f"{k} {v}" for k, v in sorted(s["arm_bytes"].items())) + " |")
        lines += ["", "## What this does not say", "",
                  "- Counted cost only. Nothing is timed. The label seconds are wall-clock under the machine's load and "
                  "feed the skip rule alone.",
                  "- Camera rays only. Shadow and reflection rays start outside the balls and are not covered.",
                  "- The 96 trees per mesh and their fallback tree are not charged; the arm bytes count the entry trees "
                  "that built a tree, not the shared full tree, and are reported only.",
                  "- Tree size, not culling: at shells 2, 4 and 8 the frustum clips nothing. The normal-cone row uses the "
                  "exact eye and reports no hole share.",
                  "- The network's interleaved rows were part of its training.",
                  "- Not measured: break-even rays against default SAH, near shells 0.4, 0.6 and 1 (served by the "
                  "fallback), and a full-tree baseline for the path cost, which is a raw sum.",
                  "- The entry lookup and the swap of a tree on leaving a ball are not timed (no per-exit cost).",
                  "- Stress poses sit at 0.9 x the ball radius only; rim poses between 0.9 and 1.0 are not sampled.",
                  "- A demoted gated mesh is treated as open and reported beside the gate; a mesh beside the gate has no "
                  "labels and no network.",
                  "- Quick runs measure curved_torus only, with 16 directions per shell, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:12]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        common=dict(config=CFG),
        full=dict(mesh_names=list(BAR.MESHES), expected_units=int(CFG["min_meshes"]),
                  directions=int(CFG["directions"]), seeds=list(CFG["seeds"]), steps=int(CFG["train"]["steps"])),
        quick=dict(mesh_names=[CFG["quick_mesh"]], expected_units=1, directions=int(CFG["quick_directions"]),
                   seeds=list(CFG["quick_seeds"]), steps=int(CFG["train"]["quick_steps"])),
    ),
    stages=[pins_stage(), tool_stage(), prepare_stage(), labels_stage(), precheck_stage(), train_stage(),
            measure_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
