"""
Idea 74 - an averaged soft classifier, on the shared pipeline engine.
Plan: .ignore/implementation/plan_enhance_top_ideas.md (sections 2-4 and the 74 entry).

Idea 56's classifier learns each view's single cheapest cell, from one jitter-0 ray grid. This flow labels each view
with the cost of every cell averaged over four other ray grids (jitters 5-8, traced by its own tool
nosp_x74_avgcost), turns the averaged costs into a soft target p ~ exp(-log(c_bar / min c_bar) / tau), and fits a
prior-residual head log p_constant + f(x) on target-centred pose features. tau is tuned on an inner cap of training
directions. The gated recipe is scored by nosp_pred_eval root mode on the cap_holdout views.

    build    cpp/build_tool.bat -> build-variants/x74/bin/nosp_x74_avgcost.exe (standalone, never in build/bin)
    measure  per mesh, cheapest first: disk check, 2-hour projection, poses, the tool, parity with costVector
    train    per mesh and seed: tau on the inner cap, the gated recipe, and the reported arms
    score    nosp_pred_eval root mode for the gated recipe; reported arms from costVector (same rays)
    summary  the gate (GateSpec) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
# Appended, not inserted: each of these folders may hold a run_flow.py, and this idea's own must win.
_idea51_scripts = _playground / "51_cost_model_distillation" / "scripts"
_idea56_scripts = _playground / "56_classifier_vs_sah" / "scripts"
_idea69_scripts = _playground / "69_classifier_onion_cache" / "scripts"
_idea73_scripts = _playground / "73_direction_distance_table" / "scripts"
for _other in (_idea56_scripts, _idea51_scripts, _idea69_scripts, _idea73_scripts):
    if str(_other) not in sys.path:
        sys.path.append(str(_other))

import bar_core as B  # noqa: E402
import cache_core as Q  # noqa: E402
import classifier_core as K  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import rank_candidates as R  # type: ignore # noqa: E402
import soft_core as SC  # noqa: E402
import stages as S  # type: ignore # noqa: E402
import train_surrogate as T  # type: ignore # noqa: E402
from dataset_preprocessor import (compute_norm_stats, compute_unit_directions,  # type: ignore # noqa: E402
                                  encode_pose_direction_logdist_rot6d)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "classifier.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
CFG69 = json.loads((fc.REPO / CFG["idea69_config"]).read_text(encoding="utf-8"))
CFG72 = json.loads((fc.REPO / CFG["panel_config"]).read_text(encoding="utf-8"))
MESHES: Tuple[str, ...] = tuple(B.MESHES)
TOOL = fc.REPO / "build-variants" / "x74" / "bin" / "nosp_x74_avgcost.exe"
CELLS = R.CANDIDATE_COUNT
MIN_FREE_GB = float(CFG["min_free_gb"])
MAX_PROJECTED_SECONDS = float(CFG["max_projected_seconds"])

# The gate sentence of plan section 2, verbatim.
GATE = B.GATE
GATE_SPEC = B.make_gate_spec(model_scored=True, min_seeds_full=3)
DECLARED = "Gate declared before any code or run (.ignore/implementation/plan_enhance_top_ideas.md section 2)"

# What this flow runs of other ideas. import_scan does not follow another idea's folder, so nothing else ties a
# verdict here to these bytes. A change there refuses the run until this table is updated. An empty entry is not
# yet pinned: the run refuses until the orchestrator fills it (nothing could be hashed when this was authored).
PINS: Dict[str, Tuple[Path, str]] = {
    "51/rank_candidates.py": (_idea51_scripts / "rank_candidates.py",
                              "b8943376de5477caeabf018d3302e6c566dc73656afafcc12343ddf18b1be783"),
    "51/train_surrogate.py": (_idea51_scripts / "train_surrogate.py",
                              "dbd7fc84ff2f5ab4b33efd965fa67e4f4bd1665b06f48f6fb18cb6b9794ab011"),
    "56/classifier_core.py": (_idea56_scripts / "classifier_core.py",
                              "1a6034337ab47667a3757a9244d29889dcb44f7242671c8426b5e8f48e40edd9"),
    "69/cache_core.py": (_idea69_scripts / "cache_core.py",
                         "6ded01f3e06bb639ede56fd2a3cb36782e956a15d571c681a5495cdf1079e1ce"),
    "73/bar_core.py": (_idea73_scripts / "bar_core.py",
                       "8bae8f06c89f9cb11f320501508cdf234009aac7bb68478759017126d75eabbc"),
}


def pin_problems(pins: Mapping[str, Tuple[Path, str]] = PINS) -> List[str]:
    out = []
    for name, (path, sha) in pins.items():
        if not sha:
            raise Incomplete(f"{name} is not pinned yet: fill its sha256 in PINS (scripts/run_flow.py) before a run")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            out.append(name)
    return out


# -- pure rules (tested without binaries) -----------------------------------------------------

def mesh_args(mesh: str) -> List[Any]:
    """The bunny is the tools' own SHA-checked default. Any other mesh is checked here, and passed by path."""
    entry = CFG72["meshes"][mesh]
    if entry is None:
        return []
    path = fc.REPO / entry["path"]
    if not path.is_file():
        raise fc.StepFailed(f"{entry['path']} is missing")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != entry["sha256"]:
        raise fc.StepFailed(f"{entry['path']}: sha256 {digest}, expected {entry['sha256']}")
    return ["--mesh", path]


def check_free_space(free_bytes: float, min_free_gb: float, mesh: str) -> None:
    free_gb = free_bytes / float(1024 ** 3)
    if free_gb < min_free_gb:
        raise Incomplete(f"disk: {free_gb:.2f} GB free before {mesh}, below min_free_gb {min_free_gb:g}; stopped")


def project_seconds(previous: Optional[Mapping[str, Any]], triangles: float) -> Optional[float]:
    """Linear scaling in triangles from the previous measured mesh's seconds (dataset reads included). None without one."""
    if previous is None or not previous.get("triangles"):
        return None
    return float(previous["seconds"]) * float(triangles) / float(previous["triangles"])


def skip_record(mesh: str, triangles: float, projected: float, previous: Mapping[str, Any]) -> Dict[str, Any]:
    return {"mesh": mesh, "triangles": triangles, "projected_seconds": round(projected, 1),
            "max_projected_seconds": MAX_PROJECTED_SECONDS, "previous_mesh": previous["mesh"],
            "reason": f"projected {projected:.0f} s exceeds {MAX_PROJECTED_SECONDS:g} s: {previous['seconds']:.0f} s on "
                      f"{previous['mesh']} ({previous['triangles']} triangles) scaled linearly to {triangles} triangles"}


def parity_error(tool_rows: Sequence[Tuple[int, int, float]], dataset_cost: np.ndarray) -> Dict[str, Any]:
    """Tool cost (jitter 0) against the dataset's costVector at float32 rounding. Cells the dataset rejected are
    skipped; a cell the dataset measured is compared as float32(tool) against the stored float32."""
    worst = 0.0
    checked = 0
    mismatches = 0
    for view, cell, value in tool_rows:
        stored = dataset_cost[view, cell]
        if not np.isfinite(stored):
            continue
        checked += 1
        got = float(np.float32(value))
        rel = abs(got - float(np.float32(stored))) / max(abs(float(stored)), 1e-30)
        worst = max(worst, rel)
        mismatches += 0 if got == float(np.float32(stored)) else 1
    return {"checked": checked, "max_rel_error": worst, "bit_mismatches": mismatches}


def read_parity(path: Path) -> List[Tuple[int, int, float]]:
    with open(path, newline="", encoding="utf-8") as f:
        return [(int(r["view"]), int(r["cell"]), float(r["cost"])) for r in csv.DictReader(f)]


def read_matrix(path: Path, views: int) -> np.ndarray:
    m = np.fromfile(path, dtype="<f8")
    if m.size != views * CELLS:
        raise fc.StepFailed(f"{path.name}: {m.size} values, expected {views} x {CELLS}")
    return m.reshape(views, CELLS)


def best_constant_cell(cost: np.ndarray, sah: np.ndarray, rows: np.ndarray) -> int:
    """The cell with the lowest pooled scored cost (a rejected cell scores as the view's SAH) over the given rows."""
    rows = np.asarray(rows, np.int64)
    got = np.asarray(cost, np.float64)[rows]
    scored = np.where(np.isfinite(got), got, np.asarray(sah, np.float64)[rows][:, None])
    return int(np.argmin(scored.sum(axis=0)))


def worst_seed_row(per_seed: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
    """The worst of the seeds is a real seed: the one with the largest ratio_vs_sah, with its complete bar_row."""
    return per_seed[int(np.argmax([float(s["ratio_vs_sah"]) for s in per_seed]))]


def features_of(data: Any) -> np.ndarray:
    return SC.encode_features(data.key_direction, data.key_log_radius, SC.rot6d_from_records(data.records))


def _mesh_dir(ctx: Context, name: str) -> Path:
    return ctx.root / ctx.out["measured"][name]["dir"]


# -- stages -----------------------------------------------------------------------------------

def build_stage() -> Stage:
    def fn(ctx: Context):
        S.require_binary("nosp_datagen.exe", "nosp_datagen (pose generator)")
        proc = fc.run([IDEA / "cpp" / "build_tool.bat"], log=ctx.stage_dir / "build_tool.log", ok_codes=(0, 2))
        if proc.returncode == 2:  # the bat's own code for a missing toolchain piece (vcvars64, cmake or ninja)
            tail = ((proc.stdout or "") + (proc.stderr or "")).strip().splitlines()
            raise Incomplete(f"cpp/build_tool.bat: toolchain missing: {tail[-1] if tail else 'no message'}")
        if not TOOL.is_file():
            raise Incomplete(f"{TOOL.name} was not produced by cpp/build_tool.bat; nothing can be labelled without it")
        return {"tool": TOOL.relative_to(fc.REPO).as_posix()}
    return Stage("build", fn, "cpp/build_tool.bat -> build-variants/x74/bin/nosp_x74_avgcost.exe")


def measure_stage() -> Stage:
    def fn(ctx: Context):
        problems = pin_problems()
        if problems:
            raise fc.StepFailed(f"imported files no longer match PINS: {problems}")
        gen = S.require_binary("nosp_datagen.exe", "nosp_datagen (pose generator)")
        shells = CFG["shells"]
        jitters = ",".join(str(j) for j in CFG["label_jitters"])
        parity_views = int(ctx.p["parity_views"])
        measured: Dict[str, Any] = {}
        skipped: List[Dict[str, Any]] = []
        previous: Optional[Dict[str, Any]] = None
        for mesh in ctx.p["mesh_names"]:
            check_free_space(shutil.disk_usage(ctx.stage_dir).free, MIN_FREE_GB, mesh)
            triangles = CFG72["triangles"][mesh]
            projected = project_seconds(previous, triangles)
            if projected is not None and projected > MAX_PROJECTED_SECONDS:
                skipped.append(skip_record(mesh, triangles, projected, previous))
                print(f"  {mesh}: skipped, {skipped[-1]['reason']}")
                continue
            t0 = time.time()
            try:
                data = B.load_mesh(mesh)
            except Incomplete as exc:
                skipped.append({"mesh": mesh, "triangles": triangles, "reason": f"idea 72's dataset is not on disk: {exc}"})
                print(f"  {mesh}: skipped, {skipped[-1]['reason']}")
                continue
            args = mesh_args(mesh)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            poses = folder / "poses.csv"
            fc.run([gen, "--dump-poses", poses, *args, "--views", str(CFG["directions"]), "--radius-scales", shells,
                    "--seed", str(CFG["datagen_seed"])], log=folder / "dump_poses.log")
            views = len(data.sah)
            prefix = folder / "avg"
            fc.run([fc.REPO / ctx.out["tool"], "--poses", poses, "--out", prefix, *args, "--rays", str(CFG["rays"]),
                    "--jitters", jitters, "--ct", str(CFG["ct"]), "--ci", str(CFG["ci"]), "--threads", str(CFG["threads"]),
                    "--parity-views", str(parity_views)], log=folder / "avgcost.log")
            matrices = [read_matrix(Path(f"{prefix}_cost_j{j}.bin"), views) for j in CFG["label_jitters"]]
            rejected = np.array([int(r["rejected"]) for r in csv.DictReader(open(f"{prefix}_rejected.csv", newline=""))], bool)
            parity = parity_error(read_parity(Path(f"{prefix}_parity.csv")), np.asarray(data.cost, np.float64))
            if parity["checked"] == 0 or parity["max_rel_error"] > float(CFG["parity_max_rel_error"]):
                raise fc.StepFailed(f"{mesh}: tool and costVector disagree at jitter 0: {parity}")
            cbar = SC.averaged_costs(matrices, np.asarray(data.cost, np.float64))
            tool_lost = int((np.isfinite(data.cost) & ~np.isfinite(cbar)).sum())
            np.savez(folder / "avg.npz", cbar=cbar, rejected=rejected)
            ctx.metrics[f"parity_max_rel_error_{mesh}"] = float(parity["max_rel_error"])
            ctx.metrics[f"parity_bit_mismatches_{mesh}"] = float(parity["bit_mismatches"])
            ctx.metrics[f"tool_rejected_cells_{mesh}"] = float(rejected.sum())
            ctx.metrics[f"dataset_finite_masked_by_average_{mesh}"] = float(tool_lost)
            seconds = time.time() - t0
            measured[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "triangles": triangles,
                              "seconds": round(seconds, 1), "views": views, "parity": parity, "dataset": str(data.dataset_path),
                              "dataset_finite_masked_by_average": tool_lost}
            previous = {"mesh": mesh, "triangles": triangles, "seconds": seconds}
        (ctx.stage_dir / "skipped.json").write_text(json.dumps(skipped, indent=1), encoding="utf-8")
        if not measured:
            why = "; ".join(f"{s['mesh']}: {s['reason']}" for s in skipped) or "no mesh was requested"
            raise Incomplete(f"no mesh was measured, so there is nothing to train or gate: {why}")
        ctx.metrics["meshes_measured"] = len(measured)
        ctx.metrics["meshes_skipped"] = len(skipped)
        return {"measured": measured, "skipped": skipped, "tool": ctx.out["tool"]}
    return Stage("measure", fn, "per mesh, cheapest first: disk check, projection, poses, the tool, parity with costVector")


def _null_export(*_args: Any, **_kwargs: Any) -> str:
    return ""


def _fit(ctx: Context, data: Any, feats: np.ndarray, target: np.ndarray, mask: np.ndarray, rows: np.ndarray, *,
         seed: int, prior: bool, weighted: bool, weight_decay: float, out_dir: Path, export: Any,
         allow_cap: bool = False) -> Mapping[str, Any]:
    if not allow_cap:  # only the reported interleaved split trains on rows that include cap views
        SC.assert_no_cap(data.cap_rows, fit=rows)
    sah = np.asarray(data.sah, np.float64)
    w = SC.view_weights(sah[rows], sah[rows]) if weighted else np.ones(len(rows))
    return SC.train_head(feats[rows], target[rows], mask[rows], w, seed=seed, steps=int(ctx.p["steps"]),
                         hidden=int(CFG["hidden"]), learning_rate=float(CFG["learning_rate"]),
                         batch_views=int(CFG["batch_views"]), weight_decay=weight_decay, prior=prior, out_dir=out_dir,
                         dataset=data.dataset_path, export=export, pose_input=R.POSE_INPUT)


def _idea69_arm(ctx: Context, data: Any, seed: int, out_dir: Path) -> np.ndarray:
    """Idea 56's hard-label classifier and idea 69's cache, called as idea 69 calls them. Returns the merged pick of
    every cap view. Cached picks use the cached classifier picks of the training views only."""
    records, costs = data.records, np.asarray(data.cost, np.float64)
    sah = np.asarray(data.sah, np.float64)
    train = np.asarray(data.train_rows, np.int64)
    cap = np.asarray(data.cap_rows, np.int64)
    stats = compute_norm_stats(records[train])
    encoded = encode_pose_direction_logdist_rot6d(records, stats)
    got = T.train_classifier(encoded, costs, train, seed=seed, epochs=int(ctx.p["idea69_epochs"]), cfg=CFG69,
                             out_dir=out_dir, dataset=Path(data.dataset_path))
    classifier = R.open_classifier(Path(got["onnx"]))
    train_picks = np.array([R.pick_direct(encoded[v], classifier) for v in train], np.int64)
    cap_picks = np.array([R.pick_direct(encoded[v], classifier) for v in cap], np.int64)
    dirs = np.asarray(data.direction_id, np.int64)
    height = compute_unit_directions(records, compute_norm_stats(records))[:, 1]  # idea 69's own expression
    inner_dirs = Q.inner_cap_directions(dirs[train], height[train], CFG69["inner_cap_fraction"])
    in_inner = np.isin(dirs[train], inner_dirs)
    inner, cache = train[in_inner], train[~in_inner]
    k = int(CFG69["neighbours"])
    cal = Q.neighbours(encoded[inner], dirs[inner], encoded[cache], dirs[cache], train_picks[~in_inner], k)
    draws = K.split_bootstrap_draws(len(np.unique(dirs[inner])), int(ctx.p["resamples"]), int(CFG69["bootstrap_seed"]))
    d_max = Q.fit_d_max(cal, Q.scored_cost(costs, sah, cal.pick, inner), Q.scored_cost(costs, sah, train_picks[in_inner], inner),
                        dirs[inner], draws, float(CFG69["ci_level"]), float(CFG69["d_max_upper_limit"]))
    nb = Q.neighbours(encoded[cap], dirs[cap], encoded[train], dirs[train], train_picks, k)
    return Q.merged_picks(nb, d_max, cap_picks)


def train_stage() -> Stage:
    def fn(ctx: Context):
        try:
            import onnx  # noqa: F401
            import onnxruntime  # noqa: F401
            import torch  # noqa: F401
        except ImportError as exc:
            raise Incomplete(f"{exc.name} is not installed in the flow interpreter; nothing to train")
        if T.torch is None:
            raise Incomplete("torch could not be imported by idea 51's trainer; nothing to train")
        taus = [float(t) for t in CFG["taus"]]
        out: Dict[str, Any] = {}
        for mesh in ctx.out["measured"]:
            data = B.load_mesh(mesh)
            avg = np.load(_mesh_dir(ctx, mesh) / "avg.npz")
            cbar = avg["cbar"]
            cost = np.asarray(data.cost, np.float64)
            sah = np.asarray(data.sah, np.float64)
            feats = features_of(data)
            train = np.asarray(data.train_rows, np.int64)
            cap = np.asarray(data.cap_rows, np.int64)
            fit_rows, inner_rows = B.inner_cap_rows(data)
            SC.assert_no_cap(cap, train=train, inner_fit=fit_rows, inner_cap=inner_rows)
            usable_train = SC.usable_cells(cost, train)
            # views whose averaged cost has no finite cell cannot give a soft target: kept out of fitting
            has_target = SC.finite_cells(cbar).any(axis=1)
            for seed in ctx.p["seeds"]:
                folder = ctx.stage_dir / mesh / f"seed{seed}"
                unit = f"{mesh}/{seed}"

                def soft(tau: float, cost_matrix: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
                    safe = np.where(SC.finite_cells(cost_matrix).any(axis=1)[:, None], cost_matrix, 1.0)
                    return SC.soft_target(safe, tau)

                def tuned(tau: float) -> float:
                    rows = fit_rows[has_target[fit_rows]]
                    target, mask = soft(tau, cbar)
                    got = _fit(ctx, data, feats, target, mask, rows, seed=seed, prior=True, weighted=True,
                               weight_decay=float(CFG["weight_decay"]), out_dir=folder / "tune", export=_null_export)
                    logits = SC.torch_logits(got["model"], feats[inner_rows])
                    picks = SC.pick(logits, SC.usable_cells(cost, rows))
                    return float(SC.scored_cost(cost, sah, inner_rows, picks).sum())

                tau, tau_scores = SC.choose_tau(taus, tuned)
                rows = train[has_target[train]]
                target, mask = soft(tau, cbar)
                gated = _fit(ctx, data, feats, target, mask, rows, seed=seed, prior=True, weighted=True,
                             weight_decay=float(CFG["weight_decay"]), out_dir=folder / "gated", export=T._export)
                usable = SC.usable_cells(cost, rows)
                logits = SC.predict_logits(gated["onnx"], feats[cap], R.OUTPUT, R.POSE_INPUT)
                gated_picks = SC.pick(logits, usable)
                # reported arms (all on the same cap views)
                hard_rows = train[has_target[train]]  # the same row filter as the gated recipe
                tgt_h, msk_h = SC.hard_target(cost[hard_rows])
                hard_target_all = np.zeros(cost.shape)
                hard_mask_all = np.zeros(cost.shape, bool)
                hard_target_all[hard_rows], hard_mask_all[hard_rows] = tgt_h, msk_h
                hard = _fit(ctx, data, feats, hard_target_all, hard_mask_all, hard_rows, seed=seed, prior=False, weighted=False,
                            weight_decay=0.0, out_dir=folder / "hard_ce", export=_null_export)
                hard_picks = SC.pick(SC.torch_logits(hard["model"], feats[cap]), SC.usable_cells(cost, hard_rows))
                # interleaved split: reported, not gated. The gated recipe (tau reused) on its training rows.
                i_train, i_held = B.interleaved_rows(data)
                i_train, i_held = np.asarray(i_train, np.int64), np.asarray(i_held, np.int64)
                i_rows = i_train[has_target[i_train]]
                i_target, i_mask = soft(tau, cbar)
                i_got = _fit(ctx, data, feats, i_target, i_mask, i_rows, seed=seed, prior=True, weighted=True,
                             weight_decay=float(CFG["weight_decay"]), out_dir=folder / "interleaved", export=_null_export,
                             allow_cap=True)
                i_picks = SC.pick(SC.torch_logits(i_got["model"], feats[i_held]), SC.usable_cells(cost, i_rows))
                i_cost = SC.scored_cost(cost, sah, i_held, i_picks)
                i_const = best_constant_cell(cost, sah, i_train)
                i_const_cost = SC.scored_cost(cost, sah, i_held, np.full(len(i_held), i_const))
                interleaved = {"views": int(len(i_held)), "ratio_vs_sah": float(i_cost.sum() / sah[i_held].sum()),
                               "constant_ratio_vs_sah": float(i_const_cost.sum() / sah[i_held].sum())}
                ok0 = SC.finite_cells(cost).any(axis=1)
                tgt0, msk0 = soft(tau, cost)
                j0_rows = train[ok0[train]]
                j0 = _fit(ctx, data, feats, tgt0, msk0, j0_rows, seed=seed, prior=True, weighted=True,
                          weight_decay=float(CFG["weight_decay"]), out_dir=folder / "soft_j0", export=_null_export)
                j0_picks = SC.pick(SC.torch_logits(j0["model"], feats[cap]), SC.usable_cells(cost, j0_rows))
                merged69 = _idea69_arm(ctx, data, int(seed), folder / "idea69")
                out[unit] = {"mesh": mesh, "seed": int(seed), "tau": tau, "tau_inner_cap_pooled_cost": tau_scores,
                             "onnx": gated["onnx"], "first_loss": gated["first_loss"], "final_loss": gated["final_loss"],
                             "picks": {"gated": gated_picks.tolist(), "hard_ce": hard_picks.tolist(),
                                       "soft_j0": j0_picks.tolist(), "idea69": np.asarray(merged69).tolist()},
                             "constant": best_constant_cell(cost, sah, train), "interleaved": interleaved,
                             "train_rows": int(len(rows)),
                             "inner_cap_rows": int(len(inner_rows)), "fit_rows_tuning": int(len(fit_rows))}
                ctx.metrics[f"tau_{mesh}_seed{seed}"] = tau
                print(f"{unit}: tau {tau}, loss {gated['first_loss']:.4f} -> {gated['final_loss']:.4f}", flush=True)
        path = ctx.stage_dir / "train.json"
        path.write_text(json.dumps(out), encoding="utf-8")
        return {"train": str(path)}
    return Stage("train", fn, "tau on the inner cap, the gated recipe and the reported arms, per mesh and seed")


def score_picks(ctx: Context, mesh: str, name: str, picks: Sequence[int], rows: Sequence[int], onnx: Path
                ) -> Tuple[Dict[int, Dict[str, float]], Dict[str, Any]]:
    """Root CSV with model hashes -> nosp_pred_eval -> {view: its measured row}. The pattern of idea 69 lines 165-175."""
    exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
    ds = Path(ctx.out["measured"][mesh]["dataset"])
    sha = po.sha256_file(ds)
    pred = ctx.stage_dir / f"{name}.csv"
    prov = po.write_predictions_csv(pred, "root", [R.root_row(int(v), int(c)) for v, c in zip(rows, picks)], onnx=onnx,
                                    model_sha256=po.sha256_file(onnx), train_sha256=sha, eval_sha256=sha)
    prefix = ctx.stage_dir / name
    proc = fc.run([exe, "--labels", ds, "--predictions", pred, "--out", prefix, "--split-name", name, *mesh_args(mesh)],
                  log=ctx.stage_dir / f"{name}.log", ok_codes=(0, 1, 3))
    if proc.returncode == 3:
        tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
        raise Incomplete(f"nosp_pred_eval could not score {name}: {tail}")
    with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
        views = {int(r["view_id"]): {"cost": float(r["pred_cost"]), "sah": float(r["sah_cost_rebuilt"]),
                                     "degenerate": int(r["degenerate"])} for r in csv.DictReader(f)}
    return views, dict(prov.__dict__)


def run_score(ctx: Context):
    trained = json.loads(Path(ctx.out["train"]).read_text(encoding="utf-8"))
    arms: Dict[str, Any] = {}
    provenance: List[Dict[str, Any]] = []
    for unit, info in trained.items():
        mesh = info["mesh"]
        data = B.load_mesh(mesh)
        cap = np.asarray(data.cap_rows, np.int64)
        views, prov = score_picks(ctx, mesh, f"{mesh}_seed{info['seed']}_gated", info["picks"]["gated"], cap, Path(info["onnx"]))
        if set(views) != {int(v) for v in cap}:
            raise fc.StepFailed(f"{unit}: nosp_pred_eval did not score exactly the cap views")
        provenance.append(prov)
        arms[unit] = {"gated_cost": [views[int(v)]["cost"] for v in cap], "gated_sah_rebuilt": [views[int(v)]["sah"] for v in cap],
                      "gated_rejected": int(sum(views[int(v)]["degenerate"] > 0 for v in cap))}
    path = ctx.stage_dir / "arms.json"
    path.write_text(json.dumps(arms), encoding="utf-8")
    return {"arms": str(path), "prediction_provenance": provenance}


def score_stage() -> Stage:
    return Stage("score", run_score, "gated recipe: nosp_pred_eval root mode on the cap views, with model hashes")


def _ratio(ctx: Context, cost: np.ndarray, sah: np.ndarray, dirs: np.ndarray, draws: np.ndarray) -> Tuple[float, float, float]:
    return K.ratio_ci(cost, sah, dirs, draws, float(CFG["ci_level"]))


def run_summary(ctx: Context):
    trained = json.loads(Path(ctx.out["train"]).read_text(encoding="utf-8"))
    arms = json.loads(Path(ctx.out["arms"]).read_text(encoding="utf-8"))
    rows: List[Dict[str, Any]] = []
    lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
             "| mesh | worst-seed ratio / SAH | CI upper | panel beaten | best panel member | vs best member |",
             "|---|---:|---:|---:|---|---:|"]
    reported: List[str] = []
    interleaved_lines: List[str] = []
    for mesh in ctx.out["measured"]:
        data = B.load_mesh(mesh)
        cap =np.asarray(data.cap_rows, np.int64)
        cost, sah = np.asarray(data.cost, np.float64), np.asarray(data.sah, np.float64)
        panel = B.panel_on(mesh, cap)
        dirs = np.asarray(data.direction_id, np.int64)[cap]
        draws = K.split_bootstrap_draws(len(np.unique(dirs)), int(ctx.p["resamples"]), int(CFG["bootstrap_seed"]))
        shell = np.asarray(data.shell_id, np.int64)[cap]
        per_seed: List[Dict[str, Any]] = []
        for unit, info in trained.items():
            if info["mesh"] != mesh:
                continue
            g = np.asarray(arms[unit]["gated_cost"], np.float64)
            per_seed.append(B.bar_row(mesh, g, data, cap, panel))
            sah_cap = sah[cap]
            if not np.allclose(np.asarray(arms[unit]["gated_sah_rebuilt"]), sah_cap, rtol=1e-4):
                ctx.metrics[f"sah_rebuilt_differs_{unit}"] = 1.0
            rep = {a: SC.scored_cost(cost, sah, cap, np.asarray(p, np.int64)) for a, p in info["picks"].items() if a != "gated"}
            rep["constant"] = SC.scored_cost(cost, sah, cap, np.full(len(cap), info["constant"]))
            rep["oracle"] = np.where(np.isfinite(cost[cap]).any(axis=1), np.nanmin(np.where(np.isfinite(cost[cap]), cost[cap], np.nan), axis=1), sah_cap)
            beaten = {a: int(sum(float(v.sum()) > float(c.sum()) for v in panel.values())) for a, c in rep.items()}
            shells = {int(s): float(g[shell == s].sum() / sah_cap[shell == s].sum()) for s in np.unique(shell)}
            ratios = {a: _ratio(ctx, c, sah_cap, dirs, draws) for a, c in rep.items()}
            reported.append(f"- {unit} tau {info['tau']}: gated {float(g.sum() / sah_cap.sum()):.4f}; "
                            + "; ".join(f"{a} {r[0]:.4f} [{r[1]:.4f}, {r[2]:.4f}] (beats {beaten[a]} of {len(panel)})"
                                        for a, r in ratios.items())
                            + "; per-shell gated " + ", ".join(f"{s}: {v:.4f}" for s, v in shells.items()))
            ctx.metrics[f"gated_ratio_{unit}"] = round(float(g.sum() / sah_cap.sum()), 6)
        best = worst_seed_row(per_seed)  # a real seed's complete bar_row
        rows.append({"unit": mesh, **{k: v for k, v in best.items() if k != "unit"}})
        lines.append(f"| {mesh} | {float(best['ratio_vs_sah']):.4f} | {float(best['ci_upper']):.4f} | "
                     f"{float(best['panel_beaten_fraction']):.3f} | {best.get('best_member')} | "
                     f"{float(best.get('ratio_vs_best_member', math.nan)):.4f} |")
        reported.append(f"- {mesh} gated arm, worst seed: rank among the panel {best.get('rank_among_panel', 'n/a')}; "
                        f"panel members beaten: {best.get('panel_beaten_names', 'n/a')}")
        seeds_here = [i["interleaved"] for i in trained.values() if i["mesh"] == mesh]
        worst_i = seeds_here[int(np.argmax([s["ratio_vs_sah"] for s in seeds_here]))]
        interleaved_lines.append(f"| {mesh} | {worst_i['views']} | {worst_i['ratio_vs_sah']:.4f} | "
                                 f"{worst_i['constant_ratio_vs_sah']:.4f} |")
    lines_interleaved = ["", "## Interleaved split (reported, not gated; worst seed, scored from costVector)", "",
                         "| mesh | held-out views | gated recipe / SAH | best constant / SAH |", "|---|---:|---:|---:|"]
    result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
    lines += ["", f"**Verdict: {result.verdict} - {result.passed}/{result.total} meshes pass**", "",
              "## Reported beside the gate, never gated (per mesh and seed; cap views, jitter-0 rays)", ""] + reported
    lines += lines_interleaved + interleaved_lines
    lines += ["", "## Skipped meshes", ""] + ([f"- {s['mesh']}: {s['reason']}" for s in ctx.out["skipped"]] or ["- none"])
    lines += ["", "## Not charged", "",
              "- Nothing is timed. Counted cost only (Ct * box tests + Ci * triangle tests).",
              "- Inference (one 40-wide network forward pass) is not charged.",
              "- Tool run time for the averaged labels, training time and memory are not charged.", ""]
    report = ctx.stage_dir / "gate_summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)


def summary_stage() -> Stage:
    return Stage("summary", run_summary, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        common=dict(config=CFG, hidden=int(CFG["hidden"])),
        full=dict(mesh_names=list(MESHES), steps=int(CFG["steps"]), seeds=list(CFG["seeds"]),
                  resamples=int(CFG["bootstrap_resamples"]), parity_views=int(CFG["parity_views"]),
                  idea69_epochs=int(CFG69["epochs"]), expected_units=int(CFG["min_meshes"])),
        # Quick: the cheapest meshes, few steps, one seed. It proves the wiring and is never a verdict.
        quick=dict(mesh_names=list(MESHES[:int(CFG["quick_meshes"])]), steps=int(CFG["quick"]["steps"]),
                   seeds=list(CFG["quick"]["seeds"]), resamples=int(CFG["quick"]["resamples"]),
                   parity_views=int(CFG["quick"]["parity_views"]), idea69_epochs=int(CFG["quick"]["idea69_epochs"]),
                   expected_units=int(CFG["quick_meshes"])),
    ),
    stages=[build_stage(), measure_stage(), train_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
