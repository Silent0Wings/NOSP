"""
Idea 151 - idea 120's fixed variant: the frustum decision and its network on the GPU. The network arm (hidden pass and
output layer in compute shaders, weights in GPU buffers, the answer written as indirect draw commands and drawn from there)
against the exact frustum test done on the GPU, frame time per view, per size tier, on idea 96's 9 merged meshes.
Plan: .ignore/implementation/plan_frustum_early_stop_gpu_network.md. The gate is PROPOSED; the owner confirms it.

Where and when a network runs: trained on the GPU (playground/_shared/gpu_train.py); build-time inference for the
threshold on the GPU in one batch (checked against the numpy reference on a sample); run-time inference on the GPU inside
every timed frame of the network arm. No ONNX Runtime, no CPU inference and no read-back in a timed interval.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's and the ideas under it);
idea 120's core is loaded by path by gpu_frustum_core. Nothing of theirs is edited.

    source      the pins, read as they are; idea 96's mesh list and tiers taken as they are
    tool        this idea's tool at its pin, then --self-check (the three arms on a four-group scene, on the GPU)
    scene       per mesh: the merged OBJ's triangles grouped (idea 120's Morton groups), sorted by group for the draw
    views       per mesh: idea 95's measured poses where the exact test keeps 5 % to 95 % of the groups (48 drawn),
                training and calibration views on shells matched to those poses' radii, scene.bin for the tool
    room        TIMED, no network: the tool with exact, exact_b (A/A) and floor (every group kept, no test); the room is
                the share of the exact frame a perfect early stop could remove
    estimate    network rows and seconds of the train and timing stages, scaled from the quick run; over budget is BLOCKED
    train       per mesh: 3 seeds in one pass on the GPU (gpu_train.train_stacked_mlps), labels = the exact test's answer
    nets        per mesh and seed: logits of the calibration and evaluated views on the GPU (one batch, checked against
                numpy), tau on the calibration views, the network-must-decide guard, net.bin for the tool
    timing      TIMED: the tool with exact, exact_b, floor and net_seedS; header, counts and CPU references checked
    score       per tier: the pooled A/A control, the pooled worst-seed frame ratio (joint CI), the reported lines
    summary     the gate (GateSpec, one row per tier), the unearned mark, gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import dataclasses
import importlib.util
import json
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import gpu_frustum_core as G  # noqa: E402  (this idea's gate, files, reference forward pass, room and estimate)
import flow_common as fc  # type: ignore # noqa: E402
import gpu_train as GT  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

Q120 = G.Q120  # idea 120's core: frustum math, triangle groups, box classes, threshold rule, guard
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "frustum_gpu_network.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name (each idea's flow is called run_flow)."""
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
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json (image size, seeds), as idea 96 drew with it

GATE = G.GATE
DECLARED = G.DECLARED
GATE_SPEC = G.GATE_SPEC
TIMED_STAGES = ["room", "timing"]

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded
ARMS_FIXED = ["exact", "exact_b", "floor"]  # the baseline, its A/A twin, the no-test floor (report only)


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _rel(ctx: Context, path: Path) -> str:
    return Path(path).relative_to(ctx.root).as_posix()


def net_arms(seeds: List[int]) -> List[str]:
    return [f"net_seed{int(s)}" for s in seeds]


def arm_names(seeds: List[int]) -> List[str]:
    return list(ARMS_FIXED) + net_arms(seeds)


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


def read_poses(info: Dict[str, Any]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(eyes (P, 3), targets (P, 3), fovy (P,)) of idea 95's measured poses for one mesh, in index order (as idea 120
    reads them): a '# poses=...' line, then index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,..."""
    path = fc.REPO / info["poses"]
    if not path.is_file():
        raise fc.StepFailed(f"poses file missing: {info['poses']}")
    with open(path, encoding="utf-8", newline="") as f:
        lines = [line for line in f.read().splitlines() if line.strip() and not line.startswith("#")]
    rows = sorted(csv.DictReader(lines), key=lambda r: int(r["index"]))
    if [int(r["index"]) for r in rows] != list(range(len(rows))):
        raise fc.StepFailed(f"{info['poses']}: the pose indices are not 0..{len(rows) - 1}")
    eyes = np.asarray([[float(r["px"]), float(r["py"]), float(r["pz"])] for r in rows], np.float64)
    targets = np.asarray([[float(r["tx"]), float(r["ty"]), float(r["tz"])] for r in rows], np.float64)
    fovy = np.asarray([float(r["fovy"]) for r in rows], np.float64)
    return eyes, targets, fovy


def view_matrices(eyes: np.ndarray, forwards: np.ndarray, fovy: float, aspect: float,
                  unit: float) -> Tuple[np.ndarray, np.ndarray]:
    """(view-projections (V, 4, 4), planes (V, 6, 4)) with idea 120's near and far in unit radii."""
    vps = np.stack([Q120.view_proj(e, f, float(fovy), aspect, CFG["near_units"] * unit, CFG["far_units"] * unit)
                    for e, f in zip(eyes, forwards)])
    return vps, np.stack([Q120.frustum_planes(m) for m in vps])


def run_tool(ctx: Context, mesh: str, scene: Path, groups: int, views: int, arms: List[str], repeats: int,
             nets: Dict[str, Tuple[Path, float]]) -> Tuple[Dict[str, str], List[Dict[str, str]], List[Dict[str, str]], Path]:
    """One timed call of the tool for one mesh; the header is checked. Returns (header, sample rows, count rows, the
    samples file). A wrong renderer or battery power is INCOMPLETE (BLOCKED), any other header problem a failure."""
    folder = ctx.stage_dir / mesh
    folder.mkdir(parents=True, exist_ok=True)
    prefix = folder / "run"
    args: List[Any] = [TOOL, "--scene", scene, "--out", prefix, "--warmup", int(CFG["warmup"]), "--repeats", int(repeats),
                       "--width", int(CFG95["width"]), "--height", int(CFG95["height"])]
    for name, (path, tau) in nets.items():
        args += ["--net", f"{name}={path}:{float(tau):.9g}"]
    for arm in arms:
        spec = "floor" if arm == "floor" else ("exact" if arm.startswith("exact") else f"net:{arm[len('net_'):]}")
        args += ["--arm", f"{arm}={spec}"]
    proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3, 5))
    if proc.returncode == 3:
        raise Incomplete(f"BLOCKED: {mesh}: the tool reports no AC power; plug in and re-run")
    if proc.returncode == 5:
        raise Incomplete(f"BLOCKED: {mesh}: the tool found no OpenGL 4.3 context")
    samples = Path(f"{prefix}_samples.csv")
    head, rows = G.read_tool_csv(samples)
    _, counts = G.read_tool_csv(Path(f"{prefix}_counts.csv"))
    problems = G.header_problems(head, warmup=int(CFG["warmup"]), repeats=int(repeats), width=int(CFG95["width"]),
                                 height=int(CFG95["height"]), groups=groups, views=views,
                                 renderer_required=str(CFG["renderer_required"]))
    blocked = [p for p in problems if p.startswith(("renderer", "power"))]
    if blocked:
        raise Incomplete(f"BLOCKED: {mesh}: " + "; ".join(blocked))
    if problems:
        raise fc.StepFailed(f"{mesh}: samples header: " + "; ".join(problems))
    if len(counts) != views * len(arms):
        raise fc.StepFailed(f"{mesh}: {len(counts)} count rows, expected {views} views x {len(arms)} arms")
    return head, rows, counts, samples


def counts_problems(counts: List[Dict[str, str]], groups: int, views: int) -> List[str]:
    """Checks on the tool's counts that hold by construction: the exact arms agree with their own reference, no arm drops a
    group the exact test keeps, the floor keeps everything, and the GPU answers match the CPU reference but for a small
    share of borderline groups (float rounding)."""
    out: List[str] = []
    limit = float(CFG["cpu_mismatch_max_share"]) * groups * views
    by_arm: Dict[str, List[Dict[str, str]]] = {}
    for r in counts:
        by_arm.setdefault(r["arm"], []).append(r)
    for arm, rows in by_arm.items():
        missed = sum(int(r["missed_groups"]) for r in rows)
        extra = sum(int(r["extra_groups"]) for r in rows)
        mismatch = sum(int(r["cpu_mismatch"]) for r in rows)
        if missed:
            out.append(f"{arm} dropped {missed} groups the exact test keeps")
        if arm.startswith("exact") and extra:
            out.append(f"{arm} kept {extra} groups its own reference drops")
        if arm == "floor" and any(int(r["kept_groups"]) != groups for r in rows):
            out.append("the floor arm did not keep every group")
        if mismatch > limit:
            out.append(f"{arm}: {mismatch} GPU answers differ from the CPU reference (limit {limit:.1f})")
    return out


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root']}/state.json"
        run96 = F96.CFG["source_runs"][ctx.mode]
        pins = {**CFG["pins"], state_rel: run["state_sha256"], **run96.get("mask_pins", {}),
                f"{run96['root']}/state.json": run96["state_sha256"], **F96.CFG["pins"]}
        problems = _pin_problems(pins)
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        stages = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"]
        if "inputs" not in stages:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks its inputs stage")
        out = {"meshes": stages["inputs"]["outputs"]["meshes"], "order": stages["inputs"]["outputs"]["order"]}
        if sorted(out["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 has {sorted(out['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        print(f"  idea 96's {ctx.mode} run: {len(out['order'])} meshes")
        return out
    return Stage("source", guarded(fn), "the pins and idea 96's recorded mesh list, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with {IDEA.name}/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/frustum_gpu_network.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        proc = fc.run([TOOL, "--self-check"], log=log, ok_codes=(0, 5))
        if proc.returncode == 5:
            raise Incomplete("BLOCKED: the tool found no OpenGL 4.3 context on this machine")
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, then its --self-check (three arms on the GPU)")


def scene_stage() -> Stage:
    def fn(ctx: Context):
        scenes: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            obj = Path(info["mesh_args"][1])
            if not obj.is_file():
                raise fc.StepFailed(f"merged mesh missing: {obj}")
            verts, tris = Q120.read_obj(obj)
            if int(tris.shape[0]) != int(info["triangles"]):
                raise fc.StepFailed(f"{obj.name}: {tris.shape[0]} triangles, idea 96's state says {info['triangles']}")
            group_of, _, _, g_lo, g_hi = Q120.morton_groups(verts, tris, int(CFG["group_triangles"]))
            geo = G.group_geometry(tris, group_of, g_lo, g_hi)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "geometry.npz"
            np.savez(path, vertices=verts.astype(np.float32), **geo)
            scenes[mesh] = {"geometry": _rel(ctx, path), "groups": int(geo["boxes"].shape[0]),
                            "triangles": int(tris.shape[0])}
            print(f"  {mesh}: {scenes[mesh]['groups']} groups over {scenes[mesh]['triangles']} triangles")
        return {"scenes": scenes}
    return Stage("scene", guarded(fn), "per mesh: idea 120's triangle groups, their boxes, the mesh sorted by group")


def views_stage() -> Stage:
    def fn(ctx: Context):
        aspect = float(CFG95["width"]) / float(CFG95["height"])
        lo_band, hi_band = (float(v) for v in CFG["band"])
        need = int(CFG["eval_views"])
        views: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            geo = np.load(ctx.root / ctx.out["scenes"][mesh]["geometry"])
            boxes = geo["boxes"]
            unit = Q120.unit_radius_from_distances(info["distances"])
            fovy = float(info["fovy"])
            rig = np.asarray(info["rig_centre"], np.float64)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)

            eyes, targets, fovy_col = read_poses(info)
            if not np.allclose(fovy_col, fovy):
                raise fc.StepFailed(f"{mesh}: the poses' fovy differs from idea 96's {fovy}")
            fwd = Q120.look_forward(eyes, targets)
            vps_all, planes_all = view_matrices(eyes, fwd, fovy, aspect, unit)
            kept_share = G.in_view_labels(planes_all, boxes).mean(axis=1)
            cand = np.flatnonzero((kept_share >= lo_band) & (kept_share <= hi_band))
            if cand.size < need:
                raise Incomplete(f"BLOCKED: {mesh}: only {cand.size} poses have the exact test keep "
                                 f"{100 * lo_band:.0f} % to {100 * hi_band:.0f} % of the groups (need {need})")
            rows = cand[Q120.pick_views(cand.size, need, int(CFG["eval_seed"]))]
            cand_dist = np.linalg.norm(eyes[cand] - rig, axis=1) / unit
            radius_lo, radius_hi = float(cand_dist.min()), float(cand_dist.max())
            eval_features = Q120.frustum_features(eyes[rows], fwd[rows], rig, unit)
            eval_labels = G.in_view_labels(planes_all[rows], boxes)
            scene = G.write_scene_bin(folder / "scene.bin", boxes, geo["ranges"], planes_all[rows], eval_features,
                                      vps_all[rows], geo["vertices"], geo["indices"])
            np.savez_compressed(folder / "eval.npz", features=eval_features, labels=eval_labels)

            shares = {"eval": float(eval_labels.mean())}
            for split, count, seed in (("train", CFG["train_views_per_mesh"], CFG["train_seed"]),
                                       ("calib", CFG["calib_views_per_mesh"], CFG["calib_seed"])):
                cams, tfwd = Q120.split_views(rig, unit, radius_lo, radius_hi, CFG["target_frac"], int(count), int(seed))
                _, planes = view_matrices(cams, tfwd, fovy, aspect, unit)
                labels = G.in_view_labels(planes, boxes)
                np.savez_compressed(folder / f"{split}.npz", features=Q120.frustum_features(cams, tfwd, rig, unit),
                                    labels=labels)
                shares[split] = float(labels.mean())
            views[mesh] = {"dir": _rel(ctx, folder), "scene": _rel(ctx, scene), "eval_views": int(rows.size),
                           "candidate_views": int(cand.size), "train_views": int(CFG["train_views_per_mesh"]),
                           "calib_views": int(CFG["calib_views_per_mesh"]), "unit_radius": unit,
                           "train_radius": [radius_lo, radius_hi], "kept_share": shares}
            print(f"  {mesh}: {rows.size} evaluated views of {cand.size} candidates; the exact test keeps "
                  f"{100 * shares['eval']:.1f} % of the groups on them (train {100 * shares['train']:.1f} %, "
                  f"calibration {100 * shares['calib']:.1f} %)")
        counts = {v["eval_views"] for v in views.values()}
        if len(counts) != 1:
            raise fc.StepFailed(f"meshes differ in evaluated views: {sorted(counts)}")
        return {"views": views, "direction_ids": list(range(counts.pop()))}
    return Stage("views", guarded(fn), "per mesh: evaluated poses (kept-share band), training and calibration views on "
                                       "matched shells, scene.bin")


def room_stage() -> Stage:
    """The room, measured before any training: exact, exact_b and floor on the evaluated views. The floor keeps every
    group with no test and no network, so its decision time is the least any early stop can reach."""
    def fn(ctx: Context):
        arms = list(ARMS_FIXED)
        repeats = int(ctx.p["room_repeats"])
        room: Dict[str, Any] = {}
        t0 = time.time()
        for mesh in ctx.out["order"]:
            view = ctx.out["views"][mesh]
            groups = int(ctx.out["scenes"][mesh]["groups"])
            _, rows, counts, samples = run_tool(ctx, mesh, ctx.root / view["scene"], groups, int(view["eval_views"]),
                                                arms, repeats, {})
            problems = counts_problems(counts, groups, int(view["eval_views"]))
            if problems:
                raise fc.StepFailed(f"{mesh}: " + "; ".join(problems))
            dec = G.view_medians(rows, arms, int(view["eval_views"]), repeats, "decision_ns")
            frame = G.view_medians(rows, arms, int(view["eval_views"]), repeats, "frame_ns")
            share = G.room_share(dec["exact"], dec["floor"], frame["exact"])
            room[mesh] = {"samples": _rel(ctx, samples), "room": share, "tier": ctx.out["meshes"][mesh]["tier"],
                          "exact_decision_us": float(dec["exact"].mean()) / 1e3,
                          "floor_decision_us": float(dec["floor"].mean()) / 1e3,
                          "exact_frame_us": float(frame["exact"].mean()) / 1e3}
            print(f"  {mesh}: exact decision {room[mesh]['exact_decision_us']:.1f} us, floor decision "
                  f"{room[mesh]['floor_decision_us']:.1f} us, exact frame {room[mesh]['exact_frame_us']:.1f} us: room "
                  f"{100 * share:.2f} % of the frame")
        seconds = time.time() - t0
        tiers: Dict[str, List[float]] = {}
        for r in room.values():
            tiers.setdefault(r["tier"], []).append(r["room"])
        by_tier = {t: float(np.median(v)) for t, v in tiers.items()}
        for t, v in by_tier.items():
            ctx.metrics[f"room_{t}"] = round(v, 6)
            print(f"  {t}: room {100 * v:.2f} % of the exact frame (median over its meshes)")
        best = max(by_tier.values())
        if ctx.mode == "full" and bool(CFG["room_stop"]) and best < float(CFG["room_min"]):
            raise Incomplete(f"BLOCKED: no room: a perfect early stop could remove at most {100 * best:.2f} % of the exact "
                             f"frame in any tier (limit {100 * float(CFG['room_min']):.0f} %); nothing is trained")
        units = G.timing_units(len(room), len(ctx.out["direction_ids"]), len(arms), int(CFG["warmup"]) + repeats)
        return {"room": room, "room_by_tier": by_tier, "room_seconds": seconds, "room_units": units}
    return Stage("room", guarded(fn), "TIMED, no network: exact, exact_b and floor; the room a perfect early stop has")


def estimate_stage() -> Stage:
    """Network rows and seconds of the train and timing stages. A full run scales the quick run's recorded seconds per
    unit; over the budget is INCOMPLETE (BLOCKED). A quick run prints its rows only."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        groups = [int(ctx.out["scenes"][m]["groups"]) for m in ctx.out["order"]]
        t_units = G.train_units(int(CFG["train_views_per_mesh"]), groups, len(seeds), int(CFG["net"]["max_steps"]))
        m_units = G.timing_units(len(groups), len(ctx.out["direction_ids"]), len(arm_names(seeds)),
                                 int(CFG["warmup"]) + int(ctx.p["repeats"]))
        infer_rows = sum((int(CFG["calib_views_per_mesh"]) + len(ctx.out["direction_ids"])) * g * len(seeds) for g in groups)
        print(f"  train (GPU): {t_units:.3e} network rows at the step limit ({CFG['train_views_per_mesh']} views x groups x "
              f"{len(seeds)} seeds x {CFG['net']['max_steps']} steps); nets (GPU, one batch): {infer_rows:.3e} rows; "
              f"timing (GPU, in the frame): {m_units} timed samples, one network pass each on the network arms")
        out: Dict[str, Any] = {"train_units": t_units, "timing_units": m_units, "inference_rows": infer_rows}
        if ctx.mode != "full":
            out["note"] = "quick run: rows only, no time estimate"
            return out
        quick_state = fc.output_root(IDEA, "quick") / "state.json"
        if not quick_state.is_file():
            raise Incomplete("BLOCKED: run run_all.bat --quick first; the estimate scales its recorded seconds")
        stages = json.loads(quick_state.read_text(encoding="utf-8")).get("stages", {})
        if "train" not in stages or "timing" not in stages:
            raise Incomplete("BLOCKED: the quick run did not reach its train and timing stages; run run_all.bat --quick")
        q_train, q_time = stages["train"]["outputs"], stages["timing"]["outputs"]
        train_s = G.scale_seconds(float(q_train["train_seconds"]), int(q_train["train_units_run"]), t_units)
        time_s = G.scale_seconds(float(q_time["timing_seconds"]), int(q_time["timing_units"]), m_units)
        out.update({"train_seconds_estimate": train_s, "timing_seconds_estimate": time_s})
        print(f"  estimate from the quick run: train about {train_s:.0f} s, timing about {time_s:.0f} s")
        problem = G.budget_problem(train_s + time_s, float(CFG["budget_hours"]))
        if problem:
            raise Incomplete(problem)
        return out
    return Stage("estimate", guarded(fn), "network rows and seconds per stage, scaled from the quick run; over budget is BLOCKED")


def train_stage() -> Stage:
    """Per mesh, the seeds in one pass on the GPU (gpu_train.train_stacked_mlps): 8 features in, one logit per triangle
    group out, the label is the exact test's answer on that view."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        net_cfg = CFG["net"]
        try:
            device = GT.resolve_device()
        except RuntimeError as exc:
            raise Incomplete(f"BLOCKED: {exc}") from exc
        trained: Dict[str, Any] = {}
        seconds = 0.0
        units_run = 0
        for mesh in ctx.out["order"]:
            folder = ctx.root / ctx.out["views"][mesh]["dir"]
            data = np.load(folder / "train.npz")
            splits = [G.split_holdout(data["features"].shape[0], s, float(net_cfg["val_fraction"])) for s in seeds]
            res = GT.train_stacked_mlps(data["features"], data["labels"].astype(np.float32),
                                        np.stack([f for f, _ in splits]), np.stack([h for _, h in splits]), seeds=seeds,
                                        hidden=[int(h) for h in net_cfg["hidden"]],
                                        learning_rate=float(net_cfg["learning_rate"]), max_steps=int(net_cfg["max_steps"]),
                                        patience=int(net_cfg["patience"]), loss="bce", device=device)
            seconds += float(res["seconds"])
            out_dir = ctx.stage_dir / mesh
            out_dir.mkdir(parents=True, exist_ok=True)
            for model in res["models"]:
                weights, biases = G.layers_from_state({k: v.numpy() for k, v in model["state_dict"].items()})
                path = G.write_net_bin(out_dir / f"net_seed{model['seed']}.bin", weights, biases)
                trained.setdefault(mesh, {})[str(model["seed"])] = {
                    "net": _rel(ctx, path), "steps_run": model["steps_run"], "best_step": model["best_step"],
                    "val_loss": model["val_loss"]}
                units_run += int(data["features"].shape[0]) * int(data["labels"].shape[1]) * int(model["steps_run"])
                print(f"  {mesh} seed {model['seed']}: {model['steps_run']} steps, held-out loss {model['val_loss']:.5f}")
        return {"trained": trained, "train_device": device["device"], "train_device_name": device["device_name"],
                "train_cpu_fallback": bool(device["cpu_fallback"]), "train_seconds": seconds, "train_units_run": units_run}
    return Stage("train", guarded(fn), "per mesh: the seeds in one pass on the GPU, labels = the exact test's answer")


def predict_logits_device(weights: List[np.ndarray], biases: List[np.ndarray], features: np.ndarray,
                          device: Dict[str, Any]) -> np.ndarray:
    """The logits of many views in one batch on the training device (build-time inference; the GPU on a real run)."""
    import torch

    dev = torch.device(device["device"])
    with torch.no_grad():
        x = torch.from_numpy(np.asarray(features, np.float32)).to(dev)
        for l, (w, b) in enumerate(zip(weights, biases)):
            x = torch.addmm(torch.from_numpy(b).to(dev), x, torch.from_numpy(w).to(dev).t())
            if l < len(weights) - 1:
                x = torch.relu(x)
        return x.cpu().numpy().astype(np.float32)


def nets_stage() -> Stage:
    """Per mesh and seed: the logits of the calibration and evaluated views in one GPU batch (checked against the numpy
    reference on a sample), tau on the calibration views (idea 120's rule, wrong accepts at most the budget), and the
    network-must-decide guard on the evaluated views. Nothing here is timed."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        budget = float(CFG["accept_budget"])
        try:
            device = GT.resolve_device()
        except RuntimeError as exc:
            raise Incomplete(f"BLOCKED: {exc}") from exc
        nets: Dict[str, Dict[str, Any]] = {}
        check_n, tol = int(CFG["infer_check_rows"]), float(CFG["infer_check_tol"])
        for mesh in ctx.out["order"]:
            folder = ctx.root / ctx.out["views"][mesh]["dir"]
            calib, evald = np.load(folder / "calib.npz"), np.load(folder / "eval.npz")
            feats = np.concatenate([calib["features"], evald["features"]]).astype(np.float32)
            n_calib = calib["features"].shape[0]
            for s in seeds:
                path = ctx.root / ctx.out["trained"][mesh][str(s)]["net"]
                weights, biases = G.read_net_bin(path)
                logits = predict_logits_device(weights, biases, feats, device)
                ref = G.forward_logits(weights, biases, feats[:check_n])
                worst = float(np.abs(logits[:check_n] - ref).max())
                if not worst <= tol:
                    raise fc.StepFailed(f"{mesh} seed {s}: the batch logits differ from the numpy reference by {worst:.3g}")
                tau = Q120.choose_accept_tau(logits[:n_calib], calib["labels"], budget)
                eval_logits = logits[n_calib:]
                reasons = Q120.degenerate_reasons(eval_logits, tau)
                if reasons:
                    raise Incomplete(f"BLOCKED: degenerate learned output on {mesh} seed {s}: " + "; ".join(reasons))
                accepts = (eval_logits >= tau).sum(axis=1)
                wrong = int(((eval_logits >= tau) & ~evald["labels"]).sum())
                nets.setdefault(mesh, {})[str(s)] = {
                    "net": _rel(ctx, path), "model_sha256": fc.sha256_file(path), "tau": float(tau),
                    "accepts_eval": [int(a) for a in accepts], "accept_share_eval": float((eval_logits >= tau).mean()),
                    "wrong_accepts_eval": wrong, "logit_check_max_abs": worst}
                print(f"  {mesh} seed {s}: tau {tau:.6g}, accepts {100 * nets[mesh][str(s)]['accept_share_eval']:.1f} % of "
                      f"the groups on the evaluated views ({wrong} wrong), batch against numpy {worst:.2g}")
        return {"nets": nets, "inference_device": device["device"]}
    return Stage("nets", guarded(fn), "per mesh and seed: GPU batch logits (checked), tau, the network-must-decide guard")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        arms = arm_names(seeds)
        repeats = int(ctx.p["repeats"])
        timed: Dict[str, Any] = {}
        provenance: List[Dict[str, Any]] = []
        t0 = time.time()
        for mesh in ctx.out["order"]:
            view = ctx.out["views"][mesh]
            groups, views = int(ctx.out["scenes"][mesh]["groups"]), int(view["eval_views"])
            nets = {f"seed{s}": (ctx.root / ctx.out["nets"][mesh][str(s)]["net"], float(ctx.out["nets"][mesh][str(s)]["tau"]))
                    for s in seeds}
            head, _, counts, samples = run_tool(ctx, mesh, ctx.root / view["scene"], groups, views, arms, repeats, nets)
            problems = counts_problems(counts, groups, views)
            limit = float(CFG["cpu_mismatch_max_share"]) * groups * views
            for s in seeds:
                rows = sorted((r for r in counts if r["arm"] == f"net_seed{s}"), key=lambda r: int(r["view"]))
                got = np.asarray([int(r["net_accepts"]) for r in rows], np.int64)
                want = np.asarray(ctx.out["nets"][mesh][str(s)]["accepts_eval"], np.int64)
                if got.sum() == 0:
                    raise Incomplete(f"BLOCKED: degenerate learned output on {mesh} seed {s}: the GPU network accepted no "
                                     "group on any evaluated view")
                if float(np.abs(got - want).sum()) > limit:
                    problems.append(f"net_seed{s}: the tool's accepts per view differ from the flow's by "
                                    f"{int(np.abs(got - want).sum())} (limit {limit:.1f})")
                path = ctx.root / ctx.out["nets"][mesh][str(s)]["net"]
                if fc.sha256_file(path) != ctx.out["nets"][mesh][str(s)]["model_sha256"]:
                    problems.append(f"net_seed{s}: the network file changed after the nets stage")
                provenance.append({"mesh": mesh, "model": f"net_seed{s}", "file": _rel(ctx, path),
                                   "model_sha256": fc.sha256_file(path), "predictions": _rel(ctx, samples)})
            if problems:
                raise fc.StepFailed(f"{mesh}: " + "; ".join(problems))
            timed[mesh] = {"samples": _rel(ctx, samples), "counts": _rel(ctx, Path(str(samples).replace("_samples", "_counts"))),
                           "header": head, "arms": arms}
            print(f"  {mesh}: {views} views x {len(arms)} arms x {repeats} rounds timed on {head.get('renderer')}")
        units = G.timing_units(len(timed), len(ctx.out["direction_ids"]), len(arms), int(CFG["warmup"]) + repeats)
        return {"timed": timed, "prediction_provenance": provenance, "timing_seconds": time.time() - t0,
                "timing_units": units}
    return Stage("timing", guarded(fn), "TIMED: exact, exact_b, floor and the network arm per seed, on the GPU; checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        views = list(range(ids.size))
        repeats = int(ctx.p["repeats"])
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        names, nets = arm_names(seeds), net_arms(seeds)
        sums: Dict[str, Dict[str, Dict[str, np.ndarray]]] = {"frame_ns": {}, "decision_ns": {}, "decision_gpu_ns": {}}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            _, rows = G.read_tool_csv(ctx.root / ctx.out["timed"][mesh]["samples"])
            _, counts = G.read_tool_csv(ctx.root / ctx.out["timed"][mesh]["counts"])
            for column in sums:
                med = G.view_medians(rows, names, ids.size, repeats, column)
                sums[column][mesh] = {a: P.direction_sums(med[a], views, ids) for a in names}
            mean = lambda arm, key: float(np.mean([int(r[key]) for r in counts if r["arm"] == arm]))  # noqa: E731
            per_mesh[mesh] = {
                "tier": info["tier"], "triangles": info["triangles"], "groups": int(ctx.out["scenes"][mesh]["groups"]),
                "kept_groups_exact": mean("exact", "kept_groups"),
                "accepts_net": {a: mean(a, "net_accepts") for a in nets},
                "extra_groups_net": {a: mean(a, "extra_groups") for a in nets},
                "missed_groups_net": {a: mean(a, "missed_groups") for a in nets},
                "decision_ns": {a: G.percentiles(rows, a, "decision_ns") for a in names},
                "decision_gpu_ns": {a: G.percentiles(rows, a, "decision_gpu_ns") for a in names},
                "frame_ns": {a: G.percentiles(rows, a, "frame_ns") for a in names},
                "room": G.room_share(sums["decision_ns"][mesh]["exact"], sums["decision_ns"][mesh]["floor"],
                                     sums["frame_ns"][mesh]["exact"])}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(column: str, num_arms: List[str], meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [sums[column][m][a] for a in num_arms] for m in meshes},
                                      {m: sums[column][m]["exact"] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        problems: List[str] = []
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            frame = sums["frame_ns"]
            control = P.pooled_control({m: frame[m]["exact_b"] for m in meshes}, {m: frame[m]["exact"] for m in meshes},
                                       draws, level, limit, half)
            u = {"meshes": meshes, "control": control, "frame": pooled("frame_ns", nets, meshes),
                 "reported": {"decision": pooled("decision_ns", nets, meshes),
                              "decision_gpu": pooled("decision_gpu_ns", nets, meshes),
                              "floor_frame": pooled("frame_ns", ["floor"], meshes),
                              "floor_decision": pooled("decision_ns", ["floor"], meshes),
                              "room": float(np.median([per_mesh[m]["room"] for m in meshes]))}}
            units[unit] = u
            ctx.metrics[f"median_ratio_frame_{unit}"] = round(float(u["frame"]["median"]), 9)
            ctx.metrics[f"median_ratio_decision_{unit}"] = round(float(u["reported"]["decision"]["median"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, network / exact frame {_f(u['frame']['median'])} (CI upper "
                  f"{_f(u['frame']['ci_upper'])}), decision alone {_f(u['reported']['decision']['median'])}, room "
                  f"{100 * u['reported']['room']:.2f} %, pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps({"units": units, "per_mesh": per_mesh}, indent=1, default=float), encoding="utf-8")
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the pooled worst-seed frame ratio of the network "
                                       "arm to the exact arm (joint CI), the reported decision, floor and room lines")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        marks: Dict[str, List[str]] = {}
        for unit, u in units.items():
            if not all(np.isfinite(v) for v in (u["frame"]["median"], u["frame"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_frame": u["frame"]["median"], "ci_upper_frame": u["frame"]["ci_upper"]})
            marks[unit] = G.unearned_flags(u["reported"]["decision"]["median"])
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        unearned = {k: v for k, v in marks.items() if v}
        if result.verdict == "PASS" and unearned:
            text = "; ".join(f"{k}: {' and '.join(v)}" for k, v in unearned.items())
            result = dataclasses.replace(result, detail=result.detail + f"; PASS UNEARNED ({text})")
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | network / exact frame (pooled, worst seed) | CI upper | A/A | A/A half-width | gate |",
                 "|---|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            c = u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(u['frame']['median'])} | {_f(u['frame']['ci_upper'])} | "
                         f"{_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared direction indices resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). {CFG['warmup']} warm-up and "
                  f"{ctx.p['repeats']} timed rounds; the arm order rotates with the round and the view. Training on "
                  f"{ctx.out.get('train_device_name')} ({ctx.out.get('train_device')}); run-time inference on the GPU, inside "
                  "every timed frame of the network arm.", "",
                  "## Per tier, reported with the gate (never gated)", "",
                  "| tier | network / exact decision (wall) | network / exact decision (GPU timer) | floor / exact decision | "
                  "floor / exact frame | room (share of the exact frame) | marks |", "|---|---:|---:|---:|---:|---:|---|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {_f(r['decision']['median'])} | {_f(r['decision_gpu']['median'])} | "
                         f"{_f(r['floor_decision']['median'])} | {_f(r['floor_frame']['median'])} | {100 * r['room']:.2f} % | "
                         f"{', '.join(marks[unit]) or 'none'} |")
        lines += ["", "Mark 'decision' = the network arm's decision time alone is not below the exact arm's; a PASS with it "
                  "is unearned. The floor keeps every group with no test and no network: no early stop can decide faster.",
                  "", "## Time per decision (microseconds, every sample; reported, never gated)", "",
                  "| mesh | tier | groups | arm | wall p50 | wall p95 | wall p99 | GPU timer p50 | GPU timer p95 | GPU timer p99 |",
                  "|---|---|---:|---|---:|---:|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            for arm in s["decision_ns"]:
                w, g = s["decision_ns"][arm], s["decision_gpu_ns"][arm]
                lines.append(f"| {m} | {s['tier']} | {s['groups']} | {arm} | {w['p50'] / 1e3:.1f} | {w['p95'] / 1e3:.1f} | "
                             f"{w['p99'] / 1e3:.1f} | {g['p50'] / 1e3:.1f} | {g['p95'] / 1e3:.1f} | {g['p99'] / 1e3:.1f} |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | groups | kept by the exact test (mean) | network accepts (mean) | extra kept "
                  "groups (mean) | missed groups (mean) | room |", "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['groups']} | {s['kept_groups_exact']:.1f} | "
                         f"{float(np.mean(list(s['accepts_net'].values()))):.1f} | "
                         f"{float(np.mean(list(s['extra_groups_net'].values()))):.2f} | "
                         f"{float(np.mean(list(s['missed_groups_net'].values()))):.2f} | {100 * s['room']:.2f} % |")
        lines += ["", "## What this does not say", "",
                  "- Times are glFinish to glFinish on an idle GPU, one decision or one frame at a time; a real frame "
                  "queues more work and hides part of the fixed cost of a compute pass.",
                  "- The draw is one indirect command per group with no compaction; culled groups still cost a command.",
                  "- Extra kept groups are overdraw of the network arm; missed groups cannot happen (a group that is not "
                  "accepted gets the exact test). Both are counted, never gated.",
                  "- The decision is flat over the groups; a hierarchical GPU walk is not built here.",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never "
                  "a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        note = DECLARED + ("" if not unearned else " (PASS UNEARNED: " + json.dumps(unearned) + ")")
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier), with the "
                                         "unearned mark")


PARAMS = Params(
    # The digests of this idea's pinned files are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values())]}),
    # Full: idea 96's 9 merged meshes, all three seeds.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=G.UNITS_EXPECTED,
              seeds=list(CFG95["seeds"]), repeats=int(CFG["repeats"]), room_repeats=int(CFG["room_repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG95["quick_seeds"]), repeats=int(CFG["quick_repeats"]),
               room_repeats=int(CFG["quick_room_repeats"])),
)

STAGES = [source_stage(), tool_stage(), scene_stage(), views_stage(), room_stage(), estimate_stage(), train_stage(),
          nets_stage(), timing_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)

if __name__ == "__main__":
    PIPE.main()
