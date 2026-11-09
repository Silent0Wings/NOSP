"""
Idea 78 - idea 75's root split over bvh-index on a wider mesh set (24 Objaverse meshes and one generated
uneven-detail scene), on the shared pipeline engine.
Plan: .ignore/implementation/plan_root_bvh_wider_meshes.md (sections 2 to 4).

For each mesh, on idea 72's recipe (240 directions x 6 shells, seed 1337, 64 rays, cap_holdout split), the flow counts
the 153 axis-family planes as joined bvh-index trees (idea 75's tool), the plain bvh-index tree and the panel of idea 72
(both configs). The gated arm picks one joined tree per view with idea 76's kNN lookup, tuned on an inner cap of the
training views; a rejected plane costs the plain bvh-index tree. Two fixed-plane arms are chosen on training views
only. Counted cost only: nothing is timed (the seconds are used for the skip rule alone).

    prepare  verify each manifest mesh's sha256, record the missing ones, generate the uneven-detail scene
    measure  per mesh, cheapest first: disk check, 2-hour projection, dataset, poses, panel, joined trees, parity
    score    gated kNN arm, fixed-plane arms, oracles, the gate rows; scores.json
    summary  the gate (GateSpec) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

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

import wider_core as W  # noqa: E402  (this idea's pure rules; it appends idea 75's scripts folder for root_core)
import flow_common as fc  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

# Imported by path, never copied. Appended last: each of these folders holds a run_flow.py, and this idea's must win.
PANEL_DIR = _playground / "72_baseline_panel" / "scripts"          # baseline_panel: panel_run, read_pose_count, ...
ROOT_DIR = _playground / "75_root_split_bvh_index" / "scripts"     # root_core: read_costs_bin, joined_matrix, ...
BAR_DIR = _playground / "73_direction_distance_table" / "scripts"  # bar_core: MeshData, bar_row, interleaved_rows
KNN_DIR = _playground / "76_fair_knn_lookup" / "scripts"           # knn_core: tune, fit_predict
for _p in (PANEL_DIR, ROOT_DIR, BAR_DIR, KNN_DIR):
    if str(_p) not in sys.path:
        sys.path.append(str(_p))

import baseline_panel as BP  # type: ignore # noqa: E402  (idea 72, called and never edited)
import root_core as R  # type: ignore # noqa: E402  (idea 75, called and never edited)
import bar_core as BAR  # type: ignore # noqa: E402  (idea 73, frozen interface)
import knn_core as KNN  # type: ignore # noqa: E402  (idea 76, frozen interface)

CONFIG = IDEA / "configs" / "wider.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
MANIFEST = W.load_manifest(IDEA / CFG["meshes_file"])
SCENE = CFG["scene"]["name"]
TOOL = fc.REPO / CFG["tool"]
MIN_FREE_GB = float(CFG["min_free_gb"])
MAX_PROJECTED_SECONDS = float(CFG["max_projected_seconds"])
PARITY_TOLERANCE = float(CFG["parity_tolerance"])
SAH_PARITY_TOLERANCE = float(CFG["sah_parity_tolerance"])
BAR_MEMBERS: Tuple[str, ...] = tuple(BAR.MEMBERS)  # the eight table members (default-sah ... lbvh)

# The sentence of plan section 2, verbatim (declared before any code or run).
GATE = ("for every mesh measured, at least 20 meshes, on the held-out unseen directions (cap_holdout): pooled cost / "
        "pooled default SAH cost < 1, the upper end of its 95 % bootstrap CI over whole directions < 1, pooled cost "
        "below more than half of the measured panel members, and pooled cost below both bvh-index and the better of "
        "the two fixed-plane arms (the best constant over SAH trees and the best static root over bvh-index, each "
        "chosen on training views only), on the same views and rays.")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("ratio_vs_sah", "<", 1.0),
              Criterion("ci_upper", "<", 1.0),
              Criterion("panel_beaten_fraction", ">", 0.5),
              Criterion("ratio_vs_bvh_index", "<", 1.0),
              Criterion("ratio_vs_best_fixed", "<", 1.0)),
    quantifier_phrase="for every mesh measured",
    min_units=int(CFG["min_meshes"]),
    model_scored=False,
    baseline="plain bvh-index on the same cap views and rays (criterion 4); the default SAH tree (criterion 1); the "
             "better of two fixed-plane arms chosen on training views (criterion 5)",
    min_views_full=W.VIEWS, min_seeds_full=1,
    notes="counted composite (node tests x 1.0 + triangle tests x 1.2); the upper CI bound over whole directions; "
          "the panel criterion counts members strictly above the pooled cost; interleaved, the oracles, the per-shell "
          "ratios and the category roll-up are reported beside the gate, never gated")
DECLARED = "Gate declared before any code or run (plan_root_bvh_wider_meshes.md section 2)"

# Every mesh name, known before any file is read. Quick mode picks its cheapest meshes once the table exists.
ALL_MESHES: List[str] = [e["name"] for e in MANIFEST] + [SCENE]


# -- pure rules that the flow adds to wider_core (tested without binaries) -------------------------

def mesh_args(entry: Dict[str, Any]) -> List[Any]:
    """["--mesh", path] after the sha256 check. A missing file or a mismatch is a hard StepFailed here."""
    problem = W.mesh_file_problem(fc.REPO, entry)
    if problem is not None:
        raise fc.StepFailed(problem)
    return ["--mesh", fc.REPO / entry["path"]]


def make_dataset(out: Path, **kw: Any) -> Tuple[Path, bool]:
    """fc.ensure_dataset, and whether it was served from the cache (it did no generation)."""
    mark = len(fc.BINARY_LEDGER)
    path = fc.ensure_dataset(out, **kw)
    entries = [e for e in fc.BINARY_LEDGER[mark:] if e.get("kind") == "dataset"]
    return Path(path), not (entries and entries[-1].get("source") == "generated")


def priced_matrix(joined: np.ndarray, plain: np.ndarray) -> np.ndarray:
    """The matrix tuning and prediction see: a rejected plane costs plain bvh-index, as in the gated arm's score."""
    return np.where(np.isfinite(joined), joined, np.asarray(plain, np.float64)[:, None])


def with_rows(data: Any, train: np.ndarray, held: np.ndarray) -> Any:
    """A copy of `data` whose train_rows and cap_rows are the given rows (tuning's inner cap sees only `train`)."""
    import copy
    d = copy.copy(data)
    d.train_rows, d.cap_rows = train, held
    return d


def gated_picks(data: Any, priced: np.ndarray, train: np.ndarray, query: np.ndarray) -> Tuple[Dict[str, Any], np.ndarray]:
    """kNN tuned on the inner cap of `train`, then fitted on `train` and applied to `query`. No query cost is read."""
    W.guard_fit(train, query)
    params = KNN.tune(data, priced, CFG["knn_grid"])
    picks = np.asarray(KNN.fit_predict(data, train, query, priced, params["k"], params["beta"], params["lam"]), np.int64)
    return params, picks


def cell_oracle_sah(data: Any, rows: np.ndarray) -> np.ndarray:
    """Per row, the cheapest costVector cell (SAH trees); a rejected cell scores as the default SAH tree."""
    cost = np.asarray(data.cost, np.float64)[rows]
    sah = np.asarray(data.sah, np.float64)[rows]
    return np.where(np.isfinite(cost), cost, sah[:, None]).min(axis=1)


def score_mesh(mesh: str, data: Any, joined: np.ndarray, plain: np.ndarray, panel: Dict[str, np.ndarray]) -> Dict[str, Any]:
    """The gate row and the reported arms of one mesh. `panel` holds every countable column (A/ and tool keys too)."""
    train = np.asarray(data.train_rows, np.int64)
    cap = np.asarray(data.cap_rows, np.int64)
    sah = np.asarray(data.sah, np.float64)
    priced = priced_matrix(joined, plain)
    params, picks = gated_picks(data, priced, train, cap)
    gated = R.pick_cost(joined, plain, cap, picks)
    cap_panel = W.masked_panel(panel, BAR_MEMBERS, cap)
    bar = BAR.bar_row(mesh, gated, data, cap, cap_panel)
    arms = W.fixed_arms(joined, plain, data.cost, sah, train, cap)
    gated_pooled = float(np.mean(gated))
    plain_pooled = float(np.mean(np.asarray(plain, np.float64)[cap]))
    sah_pooled = float(np.mean(sah[cap]))
    oracle_sah = cell_oracle_sah(data, cap)
    oracle_joined = R.oracle_cost(joined, plain, cap)
    # Interleaved: reported, never gated. Tuned and fitted inside its own training rows (as idea 75).
    i_train, i_held = (np.asarray(x, np.int64) for x in BAR.interleaved_rows(data))
    i_data = with_rows(data, i_train, i_held)
    i_params, i_picks = gated_picks(i_data, priced, i_train, i_held)
    i_cost = R.pick_cost(joined, plain, i_held, i_picks)
    finite_pick = np.isfinite(joined[cap, picks])
    rej_data = ~np.isfinite(np.asarray(data.cost, np.float64))
    rej_tool = ~np.isfinite(joined)
    return {
        "gate": {"ratio_vs_sah": bar["ratio_vs_sah"], "ci_upper": bar["ci_upper"],
                 "panel_beaten_fraction": bar["panel_beaten_fraction"],
                 "ratio_vs_bvh_index": W.ratio_vs_bvh_index(gated_pooled, plain_pooled),
                 "ratio_vs_best_fixed": W.ratio_vs_best_fixed(gated_pooled, arms)},
        "bar": bar,
        "knn": {k: params[k] for k in ("k", "beta", "lam")},
        "arms": {"constant_plane": arms["constant_plane"], "static_plane": arms["static_plane"],
                 "constant_vs_sah": R.ratio(arms["constant_pooled"], sah_pooled),
                 "static_vs_bvh_index": R.ratio(arms["static_pooled"], plain_pooled),
                 "best_fixed_vs_bvh_index": R.ratio(arms["best_fixed_pooled"], plain_pooled),
                 "oracle_sah_vs_sah": R.ratio(float(np.mean(oracle_sah)), sah_pooled),
                 "oracle_joined_vs_sah": R.ratio(float(np.mean(oracle_joined)), sah_pooled),
                 "oracle_joined_vs_plain": R.ratio(float(np.mean(oracle_joined)), plain_pooled),
                 "gated_vs_plain": R.ratio(gated_pooled, plain_pooled),
                 "gated_vs_sah": R.ratio(gated_pooled, sah_pooled),
                 "rejected_pick_fraction": float(np.mean(~finite_pick)) if finite_pick.size else math.nan},
        "per_shell": W.per_shell_ratios(data.shell_id, sah, cap, gated),
        "interleaved": {"ratio_vs_sah": R.ratio(float(np.mean(i_cost)), float(np.mean(sah[i_held]))),
                        "ratio_vs_plain": R.ratio(float(np.mean(i_cost)), float(np.mean(np.asarray(plain, np.float64)[i_held]))),
                        "knn": {k: i_params[k] for k in ("k", "beta", "lam")},
                        "rows": {"train": int(i_train.size), "held": int(i_held.size)}},
        "rejected_mismatch_vs_dataset": int(np.sum(rej_data != rej_tool)),
        "rows": {"train": int(train.size), "cap": int(cap.size)},
    }


def _npz_key(member: str) -> str:
    return member.replace("/", ".")


def _member_of_key(key: str) -> str:
    return ("A/" + key[2:]) if key.startswith("A.") else key


def _f(v: Any) -> str:
    return f"{v:.6f}" if isinstance(v, (int, float)) and math.isfinite(v) else "n/a"


# -- stages -----------------------------------------------------------------------------------

def pins_stage() -> Stage:
    def fn(ctx: Context):
        problems = W.pin_problems(CFG["pins"], fc.REPO)
        if any("pinned " in p for p in problems):
            raise fc.StepFailed("imported files do not match their pins: " + "; ".join(problems))
        if problems:
            raise Incomplete("imported files are not pinned in configs/wider.json: " + "; ".join(problems))
        return {"pins": CFG["pins"]}
    return Stage("pins", fn, "sha256 of the four imported files (baseline_panel, root_core, bar_core, knn_core)")


def prepare_stage() -> Stage:
    def fn(ctx: Context):
        gen = S.require_binary("nosp_datagen.exe", "nosp_datagen (dataset and pose generator)")
        bunny = fc.REPO / CFG["scene"]["diagonal_source"]
        if not bunny.is_file():
            raise Incomplete(f"{CFG['scene']['diagonal_source']} is missing: the scene's diagonal D cannot be read")
        bunny_v, bunny_f = W.obj_mesh(bunny)
        verts, faces, diagonal = W.generate_scene(bunny_v, bunny_f)
        if len(faces) != W.SHELL_TRIANGLES + len(bunny_f):
            raise fc.StepFailed(f"the scene has {len(faces)} triangles, expected {W.SHELL_TRIANGLES} + {len(bunny_f)} bunny faces")
        folder = ctx.stage_dir / SCENE
        scene_path = folder / f"{SCENE}.obj"
        scene_sha = W.write_obj(scene_path, verts, faces)
        try:
            scene_rel = scene_path.resolve().relative_to(fc.REPO).as_posix()
        except ValueError:
            scene_rel = scene_path.resolve().as_posix()
        table = W.mesh_table(MANIFEST, {"name": SCENE, "path": scene_rel, "sha256": scene_sha,
                                        "triangles": len(faces)})
        missing: List[Dict[str, Any]] = []
        for name, entry in table.items():
            if name == SCENE:
                continue
            problem = W.mesh_file_problem(fc.REPO, entry)   # a sha mismatch is a StepFailed, an absence a skip
            if problem is not None and "not present" in problem:
                missing.append({"mesh": name, "reason": problem})
            elif problem is not None:
                raise fc.StepFailed(problem)
        (ctx.stage_dir / "table.json").write_text(json.dumps(table, indent=1), encoding="utf-8")
        ctx.metrics["meshes_in_table"] = len(table)
        ctx.metrics["meshes_missing_files"] = len(missing)
        return {"table": table, "scene": {"name": SCENE, "triangles": len(faces), "sha256": scene_sha,
                                          "diagonal": diagonal, "diagonal_source": CFG["scene"]["diagonal_source"],
                                          "diagonal_source_sha256": W.sha256_path(bunny), "path": scene_rel},
                "missing": missing, "generator": gen.name}
    return Stage("prepare", fn, "verify each mesh's sha256, record the missing files, generate the uneven-detail scene")


def measure_stage() -> Stage:
    def fn(ctx: Context):
        gen = S.require_binary("nosp_datagen.exe", "nosp_datagen (dataset and pose generator)")
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built (owner: idea 75, cpp/build_tool.bat); "
                             "the joined trees cannot be counted without it")
        table = ctx.out["table"]
        views, rays, shells, seed = int(CFG["directions"]), int(ctx.p["rays"]), CFG["shells"], int(CFG["datagen_seed"])
        want = views * len(shells.split(","))
        threads = max(1, os.cpu_count() or 1)
        wanted = (W.quick_mesh_names({m: table[m] for m in ctx.p["mesh_names"]}, int(CFG["quick_meshes"]))
                  if ctx.mode == "quick" else list(ctx.p["mesh_names"]))
        names = {m: table[m] for m in wanted}
        measured: Dict[str, Any] = {}
        skipped: List[Dict[str, Any]] = [x for x in ctx.out["missing"] if x["mesh"] in names]
        previous: Optional[Dict[str, Any]] = None
        generated: Optional[Dict[str, Any]] = None
        for mesh in W.ordered_mesh_names(names):
            entry = table[mesh]
            problem = W.disk_problem(shutil.disk_usage(ctx.stage_dir).free, MIN_FREE_GB, mesh)
            if problem is not None:
                raise Incomplete(problem)
            absent = W.mesh_file_problem(fc.REPO, entry)
            if absent is not None and "not present" in absent:
                skipped.append({"mesh": mesh, "reason": absent})
                print(f"  {mesh}: skipped, {absent}")
                continue
            triangles = entry["triangles"]
            projection = W.project_mesh_seconds(previous, generated, triangles)
            if W.over_budget(projection, MAX_PROJECTED_SECONDS):
                skipped.append(W.skip_record(mesh, triangles, projection, MAX_PROJECTED_SECONDS))
                print(f"  {mesh}: skipped, {skipped[-1]['reason']}")
                continue
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            args = mesh_args(entry)
            t0 = time.time()
            tag = W.dataset_tag(mesh, views, rays, seed, shells, entry["sha256"])
            dataset, cached = make_dataset(S.CACHE / f"{tag}.nospds", views=views, radius_scales=shells, rays=rays,
                                           seed=seed, existing=None, log_dir=folder,
                                           extra_args=[str(a) for a in args])
            t1 = time.time()
            poses = folder / "poses.csv"
            fc.run([gen, "--dump-poses", poses, *args, "--views", str(views), "--radius-scales", shells,
                    "--seed", str(seed)], log=folder / "dump_poses.log")
            if not poses.is_file():
                raise fc.StepFailed(f"nosp_datagen wrote no pose list at {poses}")
            pose_count = BP.read_pose_count(poses)
            if pose_count != want:
                raise fc.StepFailed(f"{mesh}: pose list has {pose_count} poses, expected {want}")
            sah = BP.dataset_sah_costs(dataset)
            if len(sah) != pose_count:
                raise fc.StepFailed(f"{mesh}: the dataset has {len(sah)} views but the pose list has {pose_count}")
            t2 = time.time()
            try:
                run = BP.panel_run(args, poses, folder / "panel", rays, runner=fc.run)
            except BP.ToolMissing as exc:
                raise Incomplete(str(exc)) from exc
            t3 = time.time()
            prefix = folder / "x75"
            fc.run([TOOL, "--poses", poses, "--out", prefix, *args, "--rays", rays, "--bucket", CFG["bucket"],
                    "--bins", CFG["bins"], "--ct", CFG["ct"], "--ci", CFG["ci"], "--threads", threads],
                   log=folder / "tool.log")
            t4 = time.time()
            costs = R.read_costs_bin(Path(f"{prefix}_costs.bin"), pose_count)
            plain = R.read_plain_csv(Path(f"{prefix}_plain.csv"), pose_count)
            panel_bvh = run.costs["bvh-index"]
            tool_err = R.parity_error(plain, panel_bvh)
            if not R.parity_ok(tool_err, PARITY_TOLERANCE):
                raise fc.StepFailed(f"{mesh}: plain bvh-index pooled differs from the panel's by {tool_err!r}, above "
                                    f"{PARITY_TOLERANCE:g}; the tool and the panel do not count the same tree")
            sah_err = W.sah_parity_error(run.costs["default-sah"], sah)
            if not R.parity_ok(sah_err, SAH_PARITY_TOLERANCE):
                raise fc.StepFailed(f"{mesh}: default SAH pooled differs from sahCost by {sah_err!r}, above "
                                    f"{SAH_PARITY_TOLERANCE:g}")
            arrays = {_npz_key(k): v for k, v in run.costs.items()}
            arrays.update({"joined": R.joined_matrix(costs), "plain": plain, "sah": sah})
            np.savez(folder / "costs.npz", **arrays)
            (folder / "entrants.json").write_text(json.dumps(run.entrants, indent=1), encoding="utf-8")
            datagen_s, poses_s, panel_s, tool_s = t1 - t0, t2 - t1, t3 - t2, t4 - t3
            measured[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "triangles": triangles,
                              "category": entry["category"], "views": pose_count,
                              "datagen_seconds": round(datagen_s, 1), "datagen_cached": bool(cached),
                              "poses_seconds": round(poses_s, 1), "panel_seconds": round(panel_s, 1),
                              "tool_seconds": round(tool_s, 1), "seconds": round(t4 - t0, 1),
                              "dataset": Path(dataset).as_posix(), "parity_error_plain": tool_err,
                              "parity_error_sah": sah_err,
                              "rejected_cells": int(R.rejected_mask(costs).sum())}
            print(f"  {mesh}: tool parity {tool_err:.2e}, sah parity {sah_err:.2e}")
            previous = {"mesh": mesh, "triangles": triangles, "tool_seconds": tool_s, "panel_seconds": panel_s}
            if not cached:
                generated = {"mesh": mesh, "triangles": triangles, "datagen_seconds": datagen_s}
        problem = W.missing_files_problem(len(measured), int(ctx.p["expected_units"]), skipped)
        if problem is not None:
            raise Incomplete(problem)
        ctx.metrics["meshes_measured"] = len(measured)
        ctx.metrics["meshes_skipped"] = len(skipped)
        (ctx.stage_dir / "skipped.json").write_text(json.dumps(skipped, indent=1), encoding="utf-8")
        return {"measured": measured, "skipped": skipped}
    return Stage("measure", fn, "per mesh, cheapest first: disk check, projection, dataset, poses, panel, tool, parity")


def score_stage() -> Stage:
    def fn(ctx: Context):
        table = ctx.out["table"]
        scores: Dict[str, Any] = {}
        for mesh, info in ctx.out["measured"].items():
            folder = ctx.root / info["dir"]
            z = np.load(folder / "costs.npz")
            panel = {_member_of_key(k): z[k] for k in z.files if k not in ("joined", "plain", "sah")}
            data = W.load_wider_mesh(Path(info["dataset"]), folder / "poses.csv", mesh)
            s = score_mesh(mesh, data, z["joined"], z["plain"], panel)
            s["category"] = table[mesh]["category"]
            s["measure"] = info
            scores[mesh] = s
            for c in GATE_SPEC.criteria:
                ctx.metrics[f"{c.metric}_{mesh}"] = _rounded(s["gate"][c.metric])
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
        return {"scores": str(path)}
    return Stage("score", fn, "gated kNN arm, fixed-plane arms, oracles; the gate row per mesh")


def _rounded(v: float) -> float:
    return round(float(v), 9) if math.isfinite(v) else float("nan")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        rows = [{"unit": m, **s["gate"]} for m, s in scores.items()]
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        passed = {m: GATE_SPEC.unit_passes({"unit": m, **s["gate"]}) for m, s in scores.items()}
        categories = {m: s["category"] for m, s in scores.items()}
        shells = sorted({k for s in scores.values() for k in s["per_shell"]}, key=int)
        metrics = W.rollup_metrics(shells)
        flat = {m: {**s["gate"], **{"constant_vs_sah": s["arms"]["constant_vs_sah"],
                                    "oracle_sah_vs_sah": s["arms"]["oracle_sah_vs_sah"],
                                    "oracle_joined_vs_plain": s["arms"]["oracle_joined_vs_plain"],
                                    "interleaved_ratio_vs_sah": s["interleaved"]["ratio_vs_sah"],
                                    "interleaved_ratio_vs_plain": s["interleaved"]["ratio_vs_plain"]}}
                for m, s in scores.items()}
        for m, s in scores.items():
            flat[m]["rank_among_panel"] = s["bar"].get("rank_among_panel")
            flat[m]["ratio_vs_best_member"] = s["bar"].get("ratio_vs_best_member")
            for k in shells:
                flat[m][f"shell_{k}"] = s["per_shell"].get(k)
        rollup = W.category_rollup(flat, categories, passed, metrics)
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} meshes pass ({result.detail}).", "",
                 "## Gate criteria per mesh", "",
                 "| mesh | category | ratio vs SAH | CI upper | panel beaten | ratio vs bvh-index | ratio vs best fixed "
                 "| gate |", "|---|---|---:|---:|---:|---:|---:|---|"]
        for m, s in scores.items():
            g = s["gate"]
            lines.append(f"| {m} | {s['category']} | {_f(g['ratio_vs_sah'])} | {_f(g['ci_upper'])} | "
                         f"{_f(g['panel_beaten_fraction'])} | {_f(g['ratio_vs_bvh_index'])} | "
                         f"{_f(g['ratio_vs_best_fixed'])} | {'pass' if passed[m] else 'fail'} |")
        lines += ["", "## Reported arms per mesh (not gated; cap_holdout)", "",
                  "| mesh | constant vs SAH | oracle over SAH trees vs SAH | oracle over joined trees vs plain | "
                  "rank among panel | gated vs best member | ratio vs bvh-index | kNN (k, beta, lam) | "
                  "rejected picks | not charged |", "|---|---:|---:|---:|---|---:|---:|---|---:|---|"]
        for m, s in scores.items():
            a, b, k = s["arms"], s["bar"], s["knn"]
            lines.append(f"| {m} | {_f(a['constant_vs_sah'])} | {_f(a['oracle_sah_vs_sah'])} | "
                         f"{_f(a['oracle_joined_vs_plain'])} | {b.get('rank_among_panel', 'n/a')} | "
                         f"{_f(b.get('ratio_vs_best_member'))} | {_f(s['gate']['ratio_vs_bvh_index'])} | "
                         f"({k['k']}, {k['beta']}, {k['lam']}) | {_f(a['rejected_pick_fraction'])} | "
                         "inference of the kNN lookup, rebuild of 153 joined trees, memory |")
        shells = sorted({k for s in scores.values() for k in s["per_shell"]}, key=int)
        lines += ["", "## Per-shell ratio to the default SAH, gated arm (reported)", "",
                  "| mesh | " + " | ".join(f"shell {k}" for k in shells) + " |", "|---|" + "---:|" * len(shells)]
        for m, s in scores.items():
            lines.append(f"| {m} | " + " | ".join(_f(s["per_shell"].get(k, math.nan)) for k in shells) + " |")
        lines += ["", "## Interleaved split (reported, not gated)", "",
                  "| mesh | ratio vs SAH | ratio vs plain bvh-index | kNN (k, beta, lam) |", "|---|---:|---:|---|"]
        for m, s in scores.items():
            i, kn = s["interleaved"], s["interleaved"]["knn"]
            lines.append(f"| {m} | {_f(i['ratio_vs_sah'])} | {_f(i['ratio_vs_plain'])} | "
                         f"({kn['k']}, {kn['beta']}, {kn['lam']}) |")
        lines += ["", "## Fixed-plane arms (chosen on training views only)", "",
                  "| mesh | constant plane | static root plane | constant vs SAH | static root vs bvh-index |",
                  "|---|---:|---:|---:|---:|"]
        for m, s in scores.items():
            a = s["arms"]
            lines.append(f"| {m} | {a['constant_plane']} | {a['static_plane']} | {_f(a['constant_vs_sah'])} | "
                         f"{_f(a['static_vs_bvh_index'])} |")
        lines += ["", "## Parity and rejected planes", "",
                  "| mesh | plain vs panel bvh-index (|ratio-1|) | default SAH vs sahCost (|ratio-1|) | "
                  "rejected cells | rejected cells differing from the dataset |", "|---|---:|---:|---:|---:|"]
        for m, s in scores.items():
            mm = s["measure"]
            lines.append(f"| {m} | {mm['parity_error_plain']:.3e} | {mm['parity_error_sah']:.3e} | "
                         f"{mm['rejected_cells']} | {s['rejected_mismatch_vs_dataset']} |")
        lines += ["", "## Category roll-up (approximate labels; means over the category's meshes)", "",
                  "| category | meshes | passed | " + " | ".join(metrics) + " |",
                  "|---|---:|---:|" + "---:|" * len(metrics)]
        for cat, r in rollup.items():
            lines.append(f"| {cat} | {r['count']} | {r['passed']} | " + " | ".join(_f(r[k]) for k in metrics) + " |")
        lines += ["", "## Skipped meshes", ""]
        lines += ([f"- {x['mesh']}: {x['reason']}" for x in ctx.out["skipped"]] or ["- none"])
        lines += ["", "## What this does not say", "",
                  "- Counted cost only. Nothing is timed; the seconds in the measure stage feed the skip rule alone.",
                  "- Category labels are approximate: the tags select the categories roughly.",
                  "- All views are exterior.",
                  "- Panel ratios are counted cost against the default SAH. They are not speed.",
                  "- Quick runs measure the three cheapest meshes and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:12]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        common=dict(shells=CFG["shells"], datagen_seed=CFG["datagen_seed"], rays=CFG["rays"], config=CFG),
        full=dict(mesh_names=list(ALL_MESHES), expected_units=int(CFG["min_meshes"])),
        # Quick: the three cheapest meshes only (chosen in measure, once the triangle counts are known). Never a verdict.
        quick=dict(mesh_names=list(ALL_MESHES), expected_units=int(CFG["quick_meshes"])),
    ),
    stages=[pins_stage(), prepare_stage(), measure_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
