"""
Idea 108 - adaptive froxel resolution per region from the camera position: the froxel fog pass with a learned resolution per
region, against the fixed uniform 160 x 90 x 64 grid, on idea 96's 9 merged meshes, per size tier, with idea 93's pooled
statistic and idea 92's timing recipe. The learned levels come from a softmax per region over the camera position.
Plan: .ignore/implementation/plan_adaptive_froxels.md (status PROPOSED gate, implementation only).

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 92's K (bootstrap draws) and BAR (CI constants),
idea 93's P (pooled_median_ci, pooled_control), idea 96's Z (tiers, tier_shortfalls) and F95.guarded. Idea 100's node_core
is loaded by path for its build_tree (the regions are its nodes at depth 4).

    source      the pins (idea 96's code and config, idea 100's node_core, idea 93's pooled_core) and idea 96's state.json,
                read: its inputs (meshes, poses, far cap views) and check (the shared direction ids)
    tool        idea 108's tool at its pin, then --self-check
    scene       split_lights, split_fog_volumes (seeded), per mesh, written as JSON for the tool
    regions     idea 100's tree over idea 79's groups per mesh; a region is a node at depth 4 (plan 3.1)
    labels      the tool in --mode labels on the training rows: per row and region, the error of each level
    train       the softmax per region, 3 seeds, on the training part; held-out levels per seed
    timing      the tool in --mode timing on idea 96's far cap views: fixed, fixed_b, reference, learned per seed
    score       per tier: the pooled A/A control and the pooled worst-seed median with its joint CI
    summary     the gate (GateSpec, one row per tier) and gate_summary.md, marked PROPOSED

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import adaptive_froxels_core as Q  # noqa: E402  (this idea's gate, levels, labels, model and sums)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "adaptive_froxels.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name. A pin mismatch is not an import error (--list and
    --describe-gate still work): the source stage, which runs first, ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


F96 = _load("idea96_flow", CFG["idea96_flow"])
F95, F93, F92, Z = F96.F95, F96.F93, F96.F92, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json (image size, directions, seeds of idea 96)
N100 = _load("idea100_node_core", CFG["idea100_node_core"])

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded
GRID = CFG["grid"]
ARMS_FIXED = ("fixed", "fixed_b", "reference")


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def source_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root"]


def _pin_problems(pins: Dict[str, str]) -> List[str]:
    out: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not want:
            out.append(f"{rel} is not pinned")
        elif not path.is_file():
            out.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            out.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    return out


def pose_rows(path: Path) -> List[Dict[str, str]]:
    """The data rows of a pose file (idea 95's poses.csv), as dicts. TODO(main session): confirm the column names
    cam_x, cam_y, cam_z and the rig centre column against idea 95's cost stage before the first run."""
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def camera_positions(path: Path, rows: List[int]) -> np.ndarray:
    """(len(rows), 3) camera positions of the pose rows (0-based, data rows). ValueError for a missing column."""
    data = pose_rows(path)
    try:
        cams = np.array([[float(data[r]["cam_x"]), float(data[r]["cam_y"]), float(data[r]["cam_z"])] for r in rows])
    except KeyError as err:
        raise fc.StepFailed(f"{path.name}: column {err} is not in the pose file (TODO(main session): confirm the header)")
    return cams


def load_group_centroids(mesh: str) -> Dict[str, Any]:
    """Idea 79's group centroids and triangle counts for a merged mesh. TODO(main session): read idea 95's prepare folder
    (07_prepare/<mesh>/groups.*), confirming the file name and columns in
    playground/79_view_culled_imposter_buckets/cpp/src/nosp_x79_buckets.cpp (prepare mode) before the first run."""
    raise Incomplete(f"{mesh}: idea 79's group centroids are not read yet (TODO(main session), see load_group_centroids)")


def _tool_args(mesh_info: Dict[str, Any], mode: str, regions: Path, scene: Path, rows_file: Path, prefix: Path,
               arms: List[str]) -> List[str]:
    return [str(TOOL), "--mode", mode, *mesh_info["mesh_args"], "--scene", str(scene), "--regions", str(regions),
            "--poses", str(mesh_info["poses"]), "--view-rows", str(rows_file), "--out", str(prefix),
            "--width", str(CFG95["width"]), "--height", str(CFG95["height"]), "--fovy", repr(float(mesh_info["fovy"])),
            "--warmup", str(int(CFG["warmup"])), "--repeats", str(int(CFG["repeats"])),
            "--order-seed", str(int(CFG["order_seed"])), "--eps", repr(float(CFG["eps"])), *arms]


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode, read: every pinned file checked, then idea 96's inputs and check outputs
    taken as they are. An empty pin is INCOMPLETE, not an error: the pins are filled after the first build."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root']}/state.json"
        pins = {**CFG["pins"], state_rel: run["state_sha256"]}
        problems = _pin_problems(pins)
        if any("not pinned" in p for p in problems):
            raise Incomplete("pins are empty (TODO(main session): fill configs/adaptive_froxels.json after the source run): "
                             + "; ".join(problems))
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        stages = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "check") if s not in stages]
        if missing:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks its stages {missing}")
        out = {"meshes": stages["inputs"]["outputs"]["meshes"], "order": stages["inputs"]["outputs"]["order"],
               "direction_ids": stages["check"]["outputs"]["direction_ids"]}
        if sorted(out["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 holds {sorted(out['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        print(f"  idea 96's {ctx.mode} run: {len(out['order'])} meshes, {len(out['direction_ids'])} shared directions")
        return out
    return Stage("source", guarded(fn), "the pins and idea 96's recorded inputs and check, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/108_adaptive_froxels/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/adaptive_froxels.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([str(TOOL), "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "idea 108's tool at its pin, then its --self-check")


def scene_stage() -> Stage:
    """The synthetic scene per mesh: lights and fog boxes around the rig centre, out to the largest shell (seeded)."""
    def fn(ctx: Context):
        scene: Dict[str, str] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            centre, radius = info["rig_centre"], float(max(info["distances"]))
            lights = Q.split_lights(int(CFG["scene_seed"]), centre, radius)
            fog = Q.split_fog_volumes(int(CFG["scene_seed"]), centre, radius)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "scene.json"
            path.write_text(json.dumps({"lights": lights.tolist(), "fog": fog.tolist(), "radius": radius}, indent=1),
                            encoding="utf-8")
            scene[mesh] = path.relative_to(ctx.root).as_posix()
        return {"scene": scene}
    return Stage("scene", guarded(fn), "split_lights and split_fog_volumes per mesh (seeded), written as JSON for the tool")


def regions_stage() -> Stage:
    """Idea 100's tree over idea 79's groups per mesh; the regions are its nodes at depth 4 (plan 3.1). A region count is
    written with each mesh's region file (int32 per group)."""
    def fn(ctx: Context):
        regions: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            centroids = load_group_centroids(mesh)
            tree = N100.build_tree(centroids["centroids"], centroids["triangles"])
            of_group, count = Q.region_ids(tree.left, tree.right, tree.group, CFG["tree_depth"])
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "regions.bin"
            np.ascontiguousarray(of_group, dtype=np.int32).tofile(path)
            regions[mesh] = {"regions": path.relative_to(ctx.root).as_posix(), "count": int(count),
                             "groups": int(of_group.shape[0])}
            print(f"  {mesh}: {of_group.shape[0]} groups in {count} regions")
        return {"regions": regions}
    return Stage("regions", guarded(fn), "idea 100's tree per mesh; regions are its depth-4 nodes; written as int32 per group")


def labels_stage() -> Stage:
    """The tool in --mode labels on the training and calibration rows (never the held-out far cap views): per row and
    region, the error of each level against the reference; the labels are the cheapest level within eps."""
    def fn(ctx: Context):
        labels: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            n_views = len(pose_rows(Path(info["poses"])))
            train, calib = Q.split_train_rows(n_views, info["cap_far_rows"], int(CFG["train_seed"]),
                                              float(CFG["train_fraction"]))
            rows = np.concatenate([train, calib]).astype(np.int64)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            rows_file = F92.write_rows(folder / "label_rows.txt", rows.tolist())
            prefix = folder / "labels"
            regions = ctx.root / ctx.out["regions"][mesh]["regions"]
            regions_count = int(ctx.out["regions"][mesh]["count"])
            scene = ctx.root / ctx.out["scene"][mesh]
            args = _tool_args(info, "labels", regions, scene, rows_file, prefix, [])
            fc.run(args, log=folder / "labels_tool.log")
            err_path = Path(f"{prefix}_error.bin")
            if not err_path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {err_path.name}")
            err = np.fromfile(err_path, dtype=np.float32).reshape(rows.size, regions_count, 3)
            lab = Q.cheapest_levels(err, float(CFG["eps"]))
            lab_path = folder / "labels.npy"
            np.save(lab_path, lab)
            labels[mesh] = {"labels": lab_path.relative_to(ctx.root).as_posix(), "rows": rows.tolist(),
                            "train": int(train.size), "regions": regions_count}
        return {"labels": labels}
    return Stage("labels", guarded(fn), "the tool's per-level error on the training rows; labels = the cheapest level within eps")


def train_stage() -> Stage:
    """A softmax per region over the camera features (plan 3.3), fitted per seed on the training part; the held-out far cap
    views' levels are written as uint8 (views, R) for the timing arms. The calibration accuracy is reported."""
    def fn(ctx: Context):
        levels: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            lab_info = ctx.out["labels"][mesh]
            lab = np.load(ctx.root / lab_info["labels"])
            rows = lab_info["rows"]
            ntrain = int(lab_info["train"])
            rig, radius = info["rig_centre"], float(max(info["distances"]))
            feats = Q.camera_features(camera_positions(Path(info["poses"]), rows), rig, radius)
            held = Q.camera_features(camera_positions(Path(info["poses"]), info["cap_far_rows"]), rig, radius)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            per_seed: Dict[str, Any] = {}
            for s in ctx.p["seeds"]:
                w = Q.fit_softmax(feats[:ntrain], lab[:ntrain], int(s), steps=int(CFG["steps"]), lr=float(CFG["lr"]),
                                  l2=float(CFG["l2"]))
                calib_acc = float((Q.predict_levels(w, feats[ntrain:]) == lab[ntrain:]).mean())
                pred = Q.predict_levels(w, held).astype(np.uint8)
                path = folder / f"levels_seed{int(s)}.bin"
                np.ascontiguousarray(pred).tofile(path)
                per_seed[str(s)] = {"levels": path.relative_to(ctx.root).as_posix(), "calib_accuracy": calib_acc}
            levels[mesh] = per_seed
        return {"levels": levels}
    return Stage("train", guarded(fn), "a per-region softmax on the training part, 3 seeds; held-out levels written; "
                                       "calibration accuracy reported")


def timing_stage() -> Stage:
    """The tool in --mode timing on idea 96's far cap views: arms fixed, fixed_b (A/A), reference (quality only) and learned
    per seed. Header and rows checked; every view has every arm."""
    def fn(ctx: Context):
        timed: Dict[str, Any] = {}
        seeds = [int(s) for s in ctx.p["seeds"]]
        arm_names = list(ARMS_FIXED) + [f"learned_seed{s}" for s in seeds]
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            views = [int(v) for v in info["cap_far_rows"]]
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            rows_file = F92.write_rows(folder / "view_rows.txt", views)
            arms = ["--arm", "fixed=fixed", "--arm", "fixed_b=fixed", "--arm", "reference=reference"]
            for s in seeds:
                arms += ["--arm", f"learned_seed{s}=learned:{ctx.root / ctx.out['levels'][mesh][str(s)]['levels']}"]
            regions = ctx.root / ctx.out["regions"][mesh]["regions"]
            scene = ctx.root / ctx.out["scene"][mesh]
            prefix = folder / "run"
            args = _tool_args(info, "timing", regions, scene, rows_file, prefix, arms)
            fc.run(args, log=folder / "timing_tool.log")
            csv_path = Path(f"{prefix}_timing.csv")
            if not csv_path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {csv_path.name}")
            header, rows = Q.read_timing_csv(csv_path)
            if CFG["renderer_required"] not in header.get("renderer", ""):
                raise Incomplete(f"{mesh}: the renderer is {header.get('renderer', 'unknown')!r}; the verdict is INCOMPLETE "
                                 f"(BLOCKED), the GPU must be the RTX 3080")
            seen = {(int(r["view"]), r["arm"]) for r in rows}
            missing = [(v, a) for v in views for a in arm_names if (v, a) not in seen]
            if missing:
                raise fc.StepFailed(f"{mesh}: {len(missing)} (view, arm) rows missing, first {missing[:3]}")
            timed[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "timing": csv_path.relative_to(ctx.root).as_posix(),
                           "header": dict(header)}
            print(f"  {mesh}: {len(views)} far cap views, arms {arm_names}")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "the tool's timing of fixed, fixed_b, reference and the learned arms on the far cap "
                                        "views; header and rows checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        learned = [f"learned_seed{s}" for s in seeds]
        problems: List[str] = []
        fixed: Dict[str, np.ndarray] = {}
        fixed_b: Dict[str, np.ndarray] = {}
        nets: Dict[str, List[np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            views, directions = [int(v) for v in info["cap_far_rows"]], np.asarray(info["direction_id"], np.int64)
            header, rows = Q.read_timing_csv(ctx.root / ctx.out["timed"][mesh]["timing"])
            fixed[mesh] = Q.pooled_sums(rows, "fixed", views, directions, ids)
            fixed_b[mesh] = Q.pooled_sums(rows, "fixed_b", views, directions, ids)
            nets[mesh] = [Q.pooled_sums(rows, a, views, directions, ids) for a in learned]
            worst = max(float(n.sum() / fixed[mesh].sum()) for n in nets[mesh])
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"],
                              "worst_seed_ratio": worst,
                              "image_error_mean": {a: float(np.mean([r["image_error_mean"] for r in rows if r["arm"] == a]))
                                                   for a in ["fixed", *learned]},
                              "froxels_mean": {a: float(np.mean([r["froxels"] for r in rows if r["arm"] == a]))
                                               for a in ["fixed", *learned]}}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL
        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: fixed_b[m] for m in meshes}, {m: fixed[m] for m in meshes}, draws, level,
                                       limit, half)
            gate = P.pooled_median_ci({m: nets[m] for m in meshes}, {m: fixed[m] for m in meshes}, draws, level)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate}
            ctx.metrics[f"median_ratio_vs_fixed_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_fixed_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, learned / fixed {_f(gate['median'])} (CI upper {_f(gate['ci_upper'])}), "
                  f"pooled A/A {_f(control['median'])} half-width {100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} %")
        for mesh in order:
            header = ctx.out["timed"][mesh]["header"]
            if CFG["renderer_required"] not in header.get("renderer", ""):
                problems.append(f"{mesh}: renderer {header.get('renderer', 'unknown')!r}")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure is kept either way; a failing control or a short tier says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control of the fixed grid, the pooled worst-seed median of "
                                       "the learned arms and its joint CI; per-mesh figures reported")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_fixed": u["gate"]["median"],
                         "ci_upper_vs_fixed": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "",
                 "Gate status: PROPOSED 2026-11-13, not yet confirmed by the owner. This file is not a decision until the owner "
                 "confirms the gate (plan_adaptive_froxels.md section 2).", "",
                 f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | learned / fixed (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |",
                 "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        first = f"learned_seed{int(ctx.p['seeds'][0])}"
        lines += ["", "## Per mesh (reported, never gated)", "",
                  f"| mesh | tier | triangles | worst-seed ratio | fixed froxels | learned froxels ({first}) | "
                  f"image error fixed | image error learned ({first}) |", "|---|---|---:|---:|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {_f(s['worst_seed_ratio'])} | "
                         f"{s['froxels_mean']['fixed']:.0f} | {s['froxels_mean'][first]:.0f} | "
                         f"{s['image_error_mean']['fixed']:.5f} | {s['image_error_mean'][first]:.5f} |")
        lines += ["", "## What this does not say", "",
                  "- The scene (lights, fog, camera paths) is synthetic and seeded; a real game's content would change the numbers.",
                  "- The network reads only the camera position (plan section 4).",
                  "- The pass is timed hot, one view repeated, a floor on a real frame's cost (as idea 97 notes).",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a verdict.",
                  ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md (marked PROPOSED) and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in CFG["pins"]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds of 64 passes per query.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), scene_stage(), regions_stage(), labels_stage(), train_stage(), timing_stage(),
          score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
