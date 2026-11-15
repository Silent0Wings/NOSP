"""
Idea 113 - texture mip residency predicted from the camera path: the synchronous mip upload stall per view on an ordered
held-out camera path, learned residency against the previous-frame feedback residency, at one byte budget. Per size tier, on
idea 96's 9 merged meshes, on idea 89's held-out far cap views. The camera views are idea 96's; the texture patches and the
training path are synthetic (split_*, fixed seeds); only the synchronous upload stall is timed, by idea 113's tool
(build-variants/x113). The constant and distance-rule ablations are timed and reported, never gated.
Plan: .ignore/implementation/plan_mip_residency_prefetch.md. The gate is REDESIGNED and waits for the owner (section 2).

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 93's pooled_core (P), idea 56's bootstrap draws
(K, through idea 92), idea 73's CI constants (BAR), idea 92's write_rows, idea 87's renderer check (G), idea 96's mesh inputs
and direction ids.

    source      the pins and idea 96's recorded inputs, check outputs and direction ids
    tool        idea 113's tool at its pin, then --self-check
    data        per mesh: synthetic texture patches (count from the triangles), the held-out need masks along the ordered path,
                the training pairs from the synthetic camera path
    train       per mesh and seed: the one-hidden-layer model (numpy, full-batch gradient descent)
    schedule    per mesh and arm: the residency plan of each scored view, the uploads CSV, the missed shares (reported);
                the network-must-decide guard and the budget guard end the run BLOCKED; the timing estimate must fit
    stall       per mesh: the tool times each arm's missing uploads per scored view
    score       per tier: the pooled A/A control and the pooled worst-seed median ratio with its joint CI; ablations reported
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import importlib.util
import json
import sys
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

import mip_residency_prefetch_core as Q  # noqa: E402  (this idea's gate, residency plans and model)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "mip_residency_prefetch.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name (each idea's flow is called run_flow). A pin mismatch is not an
    import error (--list and --describe-gate still work): the source stage, which runs first, ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


F96 = _load("idea96_flow", CFG["idea96_flow"])
F95, F93, F92, G, Z = F96.F95, F96.F93, F96.F92, F96.G, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded
BASE, MIPS = int(CFG["base_side"]), int(CFG["mips"])
SIDES = Q.mip_sides(BASE, MIPS)
BYTES_PER_MIP = Q.mip_bytes(BASE, MIPS)
FIRST = Q.FIRST_SCORED_VIEW
STATIC, DISTANCE = "static_coarse", "distance_rule"


def arm_names(seeds: List[int]) -> List[str]:
    """Every arm the tool times, in the order of the stall CSV: the baseline and its A/A twin, the learned arms, then the two
    ablations (reported, never gated)."""
    return ["baseline", "baseline_b", *[f"learned_seed{s}" for s in seeds], STATIC, DISTANCE]


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def source_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root"]


def _pin_problems(pins: Dict[str, str]) -> Tuple[List[str], List[str]]:
    """(unpinned, bad): an empty pin is unpinned (INCOMPLETE, the run is not set up); a missing or changed file is bad (ERROR)."""
    unpinned: List[str] = []
    bad: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not want:
            unpinned.append(f"{rel} is not pinned")
        elif not path.is_file():
            bad.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            bad.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    return unpinned, bad


def read_tool_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    """The tool's output: '# key=value' header lines (one key per line) and the CSV rows after them."""
    header: Dict[str, str] = {}
    body: List[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            if "=" in line:
                key, _, value = line[1:].strip().partition("=")
                header[key.strip()] = value.strip()
        elif line.strip():
            body.append(line)
    return header, list(csv.DictReader(body))


def header_problems(header: Dict[str, str], expected: Dict[str, str], *, allow_battery: bool) -> List[str]:
    problems: List[str] = []
    for key, value in expected.items():
        if header.get(key) != value:
            problems.append(f"{key} {header.get(key)!r}, expected {value!r}")
    if header.get("allow_battery") != ("1" if allow_battery else "0"):
        problems.append(f"allow_battery {header.get('allow_battery')!r} does not match the config")
    if not allow_battery:
        for key in ("power_start", "power_end"):
            if header.get(key) != "1":
                problems.append(f"{key} {header.get(key)!r}, expected AC power (1)")
    return problems


def read_poses(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """Positions and forwards of idea 95's poses, indexed by the file's `index` column (idea 96's cap rows are these indices).
    The file has a leading '#' comment line, then index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,... The forward is the unit vector from
    the position to the target (tx,ty,tz), which is the mesh's rig centre (checked in data_stage)."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader([line for line in f if not line.startswith("#")]))
    if not rows:
        raise Incomplete(f"{path.name} lists no poses")
    try:
        indices = [int(r["index"]) for r in rows]
        n = max(indices) + 1
        pos = np.zeros((n, 3), np.float64)
        fwd = np.zeros((n, 3), np.float64)
        for r, i in zip(rows, indices):
            p = np.asarray([float(r["px"]), float(r["py"]), float(r["pz"])], np.float64)
            t = np.asarray([float(r["tx"]), float(r["ty"]), float(r["tz"])], np.float64)
            d = t - p
            pos[i] = p
            fwd[i] = d / max(float(np.linalg.norm(d)), 1e-12)
    except KeyError as missing:
        raise Incomplete(f"{path.name} has no column {missing}") from None
    return pos, fwd


def _rel(ctx: Context, path: Path) -> str:
    return path.relative_to(ctx.root).as_posix()


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode, read: every pinned file checked (idea 96's code and config, its state.json
    and the pinned inputs), then idea 96's inputs, check outputs and direction ids taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        run96 = F96.CFG["source_runs"][ctx.mode]
        pins = {**CFG["pins"], f"{run['root']}/state.json": run["state_sha256"],
                **F96.CFG["pins"], f"{run96['root']}/state.json": run96["state_sha256"]}
        unpinned, bad = _pin_problems(pins)
        if bad:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(bad))
        if unpinned:
            raise Incomplete("the run is not set up: " + "; ".join(unpinned))
        state_rel = f"{run['root']}/state.json"  # idea 96's own run (run96 is idea 96's source, idea 95)
        stages = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "check") if s not in stages]
        if missing:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks its stages {missing}")
        out = {"meshes": stages["inputs"]["outputs"]["meshes"], "order": stages["inputs"]["outputs"]["order"],
               "direction_ids": stages["check"]["outputs"]["direction_ids"]}
        if sorted(out["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 drew {sorted(out['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        print(f"  idea 96's {ctx.mode} run: {len(out['order'])} meshes")
        return out
    return Stage("source", guarded(fn), "the pins and idea 96's recorded inputs and direction ids, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/113_mip_residency_prefetch/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/mip_residency_prefetch.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "idea 113's tool at its pin, then its --self-check")


def data_stage() -> Stage:
    """Per mesh: the synthetic texture patches (fixed seed per mesh, count from the triangles), the held-out need masks along the
    ordered camera path (the greedy nearest-neighbour walk over the cap views' poses), and the training pairs from the
    synthetic camera path. Written to data.npz for the later stages."""
    def fn(ctx: Context):
        if int(CFG["width"]) != int(CFG["height"]):
            raise Incomplete("the visibility cone is written for square images; width and height must be equal")
        out: Dict[str, str] = {}
        paths: Dict[str, List[int]] = {}
        textures: Dict[str, int] = {}
        for index, mesh in enumerate(ctx.out["order"]):
            info = ctx.out["meshes"][mesh]
            rig = np.asarray(info["rig_centre"], np.float64)
            radius = float(max(info["distances"]))
            n_tex = Q.textures_for(int(info["triangles"]), float(CFG["textures_per_triangle"]))
            lo_share, hi_share = CFG["patch_size_range"]
            tex = Q.split_textures(int(CFG["texture_seed"]) + index, n_tex, rig - radius, rig + radius,
                                   [lo_share * radius, hi_share * radius])
            pose_path = Path(info["poses"])
            pose_path = pose_path if pose_path.is_absolute() else fc.REPO / pose_path
            pos_all, fwd_all = read_poses(pose_path)
            cap = [int(v) for v in info["cap_far_rows"]]
            # The shell radius is the largest of idea 96's distances: each held-out view must sit at one of those distances from
            # the rig centre, and the forward must point at it (both checked here, not assumed).
            shells = np.asarray(info["distances"], np.float64)
            dist = np.linalg.norm(pos_all[cap] - rig[None, :], axis=1)
            off = [float(d) for d in dist if float(np.min(np.abs(shells - d))) > 1e-3 * max(1.0, radius)]
            if off:
                raise Incomplete(f"{mesh}: held-out views lie off the recorded shells (distances {off[:3]}...); "
                                 "the shell radius or the pose file does not match idea 96's inputs")
            ids = dict(zip(cap, info["direction_id"]))
            order = Q.path_order(pos_all[cap])
            views = [cap[i] for i in order]
            pos, fwd = pos_all[views], fwd_all[views]
            fovy = float(info["fovy"])
            wanted = Q.wanted_mips(pos, fwd, tex["centres"], tex["sizes"], fovy, int(CFG["height"]), BASE, MIPS)
            need = Q.need_masks(wanted, MIPS)
            pos_t, fwd_t = Q.split_camera_path(int(CFG["path_seed"]), int(CFG["train_views"]), rig, radius)
            wanted_t = Q.wanted_mips(pos_t, fwd_t, tex["centres"], tex["sizes"], fovy, int(CFG["height"]), BASE, MIPS)
            train_x, train_y = Q.training_pairs(pos_t, fwd_t, Q.need_masks(wanted_t, MIPS), rig, radius)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "data.npz"
            np.savez_compressed(path, need=need, views=np.asarray(views, np.int64),
                                direction_index=np.asarray([ctx.out["direction_ids"].index(ids[v]) for v in views], np.int64),
                                pos=pos, fwd=fwd, rig=rig, radius=np.float64(radius), fovy=np.float64(fovy),
                                centres=tex["centres"], sizes=tex["sizes"], train_x=train_x, train_y=train_y)
            out[mesh] = _rel(ctx, path)
            paths[mesh] = views
            textures[mesh] = n_tex
            print(f"  {mesh}: {n_tex} textures, {len(views)} held-out views on the path, {int(need.sum())} needed mips, "
                  f"{train_x.shape[0]} training pairs")
        return {"data": out, "path": paths, "textures": textures}
    return Stage("data", guarded(fn), "per mesh: synthetic textures, the need masks along the ordered path, the training pairs")


def train_stage() -> Stage:
    def fn(ctx: Context):
        out: Dict[str, Dict[str, Any]] = {}
        for mesh in ctx.out["order"]:
            with np.load(ctx.root / ctx.out["data"][mesh]) as z:
                x, y = z["train_x"], z["train_y"]
            out[mesh] = {}
            (ctx.stage_dir / mesh).mkdir(parents=True, exist_ok=True)
            for seed in ctx.p["seeds"]:
                model, losses = Q.train_model(x, y, int(seed), int(CFG["hidden"]), int(CFG["epochs"]), float(CFG["lr"]))
                path = ctx.stage_dir / mesh / f"model_seed{int(seed)}.npz"
                np.savez_compressed(path, **model, losses=np.asarray(losses, np.float64))
                out[mesh][str(int(seed))] = {"path": _rel(ctx, path), "loss_first": losses[0], "loss_last": losses[-1]}
                print(f"  {mesh} seed {int(seed)}: loss {losses[0]:.3f} -> {losses[-1]:.3f}")
        return {"models": out}
    return Stage("train", guarded(fn), "per mesh and seed: the one-hidden-layer model, numpy, full-batch gradient descent")


def schedule_stage() -> Stage:
    """Per mesh and arm, each scored view's residency plan at the one byte budget, the missing uploads, and the missed shares
    (reported, never gated). Ends BLOCKED when the budget holds every needed mip, when a learned arm is degenerate, or when the
    timing estimate does not fit the design's hours."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        rounds = int(CFG["warmup"]) + int(ctx.p["repeats"])
        gbps = float(CFG["assumed_upload_gb_per_s"])
        out: Dict[str, Any] = {}
        total_seconds = 0.0
        for mesh in ctx.out["order"]:
            with np.load(ctx.root / ctx.out["data"][mesh]) as z:
                need, views = z["need"], z["views"]
                pos, fwd, rig, radius = z["pos"], z["fwd"], z["rig"], float(z["radius"])
                centres, sizes, fovy = z["centres"], z["sizes"], float(z["fovy"])
            n_views, n_tex, n_mip = need.shape
            budget = float(CFG["budget_share"]) * n_tex * float(BYTES_PER_MIP.sum())
            gpu_gb = n_tex * float(BYTES_PER_MIP.sum()) / 1e9
            if gpu_gb > float(CFG["gpu_memory_limit_gb"]):
                raise Incomplete(f"BLOCKED: {mesh}: the texture pool needs {gpu_gb:.2f} GB, over the "
                                 f"{CFG['gpu_memory_limit_gb']} GB limit")
            if not Q.budget_binding(need[FIRST:], BYTES_PER_MIP, budget):
                raise Incomplete(f"BLOCKED: degenerate: {mesh}'s byte budget holds every mip the scored views need; "
                                 "no arm has a choice to make")
            plans: Dict[str, np.ndarray] = {}

            # The previous-frame feedback baseline: sequential, each view's plan from the previous view's needs and plan.
            base = np.zeros(need.shape, bool)
            resident_prev = np.zeros((n_tex, n_mip), bool)
            for v in range(n_views):
                score = (np.zeros((n_tex, n_mip)) if v < FIRST else Q.baseline_score(need[v - 1], resident_prev, n_mip))
                base[v] = Q.plan_residency(score, BYTES_PER_MIP, budget)
                resident_prev = base[v]
            plans["baseline"] = base
            plans["baseline_b"] = base  # the same plan, timed again (the A/A control)

            # The learned arms: the model's sigmoid output for the two previous poses, per seed.
            feats = Q.path_features(pos, fwd, rig, radius)
            for seed in seeds:
                with np.load(ctx.root / ctx.out["models"][mesh][str(seed)]["path"]) as z:
                    model = {k: z[k] for k in ("w1", "b1", "w2", "b2")}
                probs = Q.predict(model, feats).reshape(n_views, n_tex, n_mip)
                probs[:FIRST] = 0.0
                learned = np.stack([Q.plan_residency(probs[v], BYTES_PER_MIP, budget) for v in range(n_views)])
                reasons = Q.degenerate_reasons(probs[FIRST:], learned[FIRST:], base[FIRST:], need[FIRST:])
                if reasons:
                    raise Incomplete(f"BLOCKED: degenerate: {mesh} seed {seed}: " + "; ".join(reasons)
                                     + " (the network made no real choice)")
                plans[f"learned_seed{seed}"] = learned

            # The ablations (reported, never gated): the constant coarse-mip plan, and the distance rule on the extrapolated pose.
            constant = Q.plan_residency(Q.static_score(n_tex, n_mip), BYTES_PER_MIP, budget)
            static = np.zeros(need.shape, bool)
            static[FIRST:] = constant
            plans[STATIC] = static
            p_hat, f_hat = Q.extrapolated_poses(pos, fwd)
            predicted = Q.wanted_mips(p_hat, f_hat, centres, sizes, fovy, int(CFG["height"]), BASE, MIPS)
            distance = np.zeros(need.shape, bool)
            for v in range(FIRST, n_views):
                distance[v] = Q.plan_residency(Q.distance_score(predicted[v], n_mip), BYTES_PER_MIP, budget)
            plans[DISTANCE] = distance

            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            stats: Dict[str, Any] = {}
            uploads_paths: Dict[str, str] = {}
            bytes_timed: Dict[str, float] = {}
            for arm in arm_names(seeds):
                plan = plans[arm]
                rows: List[Tuple[int, int, int, int]] = []
                needed = missed = 0
                prefetch = 0.0
                prev_resident = np.zeros((n_tex, n_mip), bool)
                for v in range(FIRST, n_views):
                    resident = plan[v]
                    miss = Q.missing_uploads(need[v], resident)
                    needed += int(need[v].sum())
                    missed += int(miss.sum())
                    prefetch += float(((resident & ~prev_resident) * BYTES_PER_MIP[None, :]).sum())
                    prev_resident = resident
                    for t, m in zip(*np.nonzero(miss)):
                        rows.append((int(views[v]), int(t), int(m), int(SIDES[m])))
                path = folder / f"uploads_{arm}.csv"
                with open(path, "w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(["view", "tex", "mip", "side"])
                    writer.writerows(rows)
                uploads_paths[arm] = _rel(ctx, path)
                bytes_timed[arm] = float(sum(side * side * 4 for _, _, _, side in rows))
                scored = max(n_views - FIRST, 1)
                stats[arm] = {"needed": needed, "missed": missed,
                              "missed_share": (missed / needed) if needed else 0.0,
                              "uploads": len(rows), "prefetch_bytes_per_view": prefetch / scored}
            seconds = sum(bytes_timed.values()) * int(CFG["inner"]) * rounds / (gbps * 1e9)
            total_seconds += seconds
            out[mesh] = {"uploads": uploads_paths, "stats": stats, "budget_bytes": budget,
                         "timed_bytes": bytes_timed, "estimate_seconds": seconds}
            first = f"learned_seed{seeds[0]}"
            print(f"  {mesh}: missed share baseline {_f(stats['baseline']['missed_share'])}, {first} "
                  f"{_f(stats[first]['missed_share'])}; estimated timing {seconds / 60.0:.1f} min")
        hours = total_seconds / 3600.0
        if hours > float(CFG["max_hours"]):
            raise Incomplete(f"BLOCKED: the estimated stall timing is {hours:.2f} h at {gbps} GB/s, over the "
                             f"{CFG['max_hours']} h the design may take on this laptop")
        print(f"  estimated stall timing for all meshes: {hours:.2f} h (assumed {gbps} GB/s)")
        return {"schedule": out, "estimated_hours": hours}
    return Stage("schedule", guarded(fn), "per mesh and arm: residency plans, uploads CSV, missed shares; guards and time estimate")


def stall_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        names = arm_names(seeds)
        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            views = [int(v) for v in ctx.out["path"][mesh][FIRST:]]
            rows_file = F92.write_rows(folder / "view_rows.txt", views)
            uploads = ctx.out["schedule"][mesh]["uploads"]
            arms: List[str] = []
            for name in names:
                arms += ["--arm", f"{name}={ctx.root / uploads[name]}"]
            prefix = folder / "run"
            n_tex = int(ctx.out["textures"][mesh])
            args = [TOOL, "--view-rows", str(rows_file), "--textures", str(n_tex), "--mips", str(MIPS),
                    "--base-side", str(BASE), "--width", str(int(CFG["width"])), "--height", str(int(CFG["height"])),
                    "--warmup", str(int(CFG["warmup"])), "--repeats", str(int(ctx.p["repeats"])),
                    "--inner", str(int(CFG["inner"])), "--order-seed", str(int(CFG["order_seed"])),
                    "--out", str(prefix), *arms]
            if CFG["allow_battery"]:
                args.append("--allow-battery")
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
            stall_path = Path(f"{prefix}_stall.csv")
            if not stall_path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {stall_path.name} (exit {proc.returncode})")
            header, rows = read_tool_csv(stall_path)
            problem = G.renderer_problem(header, CFG["renderer_required"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
            problems = header_problems(header, {"order_seed": str(int(CFG["order_seed"])), "warmup": str(int(CFG["warmup"])),
                                                "repeats": str(int(ctx.p["repeats"])), "inner": str(int(CFG["inner"])),
                                                "textures": str(n_tex), "mips": str(MIPS), "base_side": str(BASE)},
                                       allow_battery=bool(CFG["allow_battery"]))
            if problems:
                raise fc.StepFailed(f"{mesh}: stall.csv header: " + "; ".join(problems))
            seen = {(int(r["view"]), r["arm"]) for r in rows}
            if len(rows) != len(views) * len(names) or seen != {(v, a) for v in views for a in names}:
                raise fc.StepFailed(f"{mesh}: stall.csv does not hold one row per (view, arm)")
            out[mesh] = {"stall": _rel(ctx, stall_path), "dir": _rel(ctx, folder)}
            print(f"  {mesh}: stall timed on {len(views)} scored views, {len(names)} arms")
        return {"stall": out}
    return Stage("stall", guarded(fn), "per mesh: the tool times each arm's missing uploads per scored view, header and rows checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        names = arm_names(seeds)
        learned = [f"learned_seed{s}" for s in seeds]
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        headers: Dict[str, Dict[str, str]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            with np.load(ctx.root / ctx.out["data"][mesh]) as z:
                dir_index = z["direction_index"][FIRST:]
            n_ids = len(ctx.out["direction_ids"])
            header, rows = read_tool_csv(ctx.root / ctx.out["stall"][mesh]["stall"])
            headers[mesh] = header
            per_arm: Dict[str, Dict[int, float]] = {a: {} for a in names}
            per_up: Dict[str, Dict[int, int]] = {a: {} for a in names}
            for r in rows:
                per_arm[r["arm"]][int(r["view"])] = float(r["stall_ns_median"])
                per_up[r["arm"]][int(r["view"])] = int(r["uploads"])
            views = [int(v) for v in ctx.out["path"][mesh][FIRST:]]
            # A view counts unless every arm uploads nothing there: then no arm pays a stall the others avoid.
            used = np.asarray([any(per_up[a][v] > 0 for a in names) for v in views], np.float64)
            sums[mesh] = {}
            for a in names:
                vals = np.asarray([per_arm[a][v] for v in views], np.float64) * used
                sums[mesh][a] = Q.direction_sums(vals, dir_index, n_ids)
            stats = ctx.out["schedule"][mesh]["stats"]
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"],
                              "textures": int(ctx.out["textures"][mesh]), "views_used": int(used.sum()),
                              "views_scored": len(views),
                              "missed_share": {a: stats[a]["missed_share"] for a in names},
                              "prefetch_bytes_per_view": {a: stats[a]["prefetch_bytes_per_view"] for a in names},
                              "stall_ns_mean": {a: float(np.mean([per_arm[a][v] for v, u in zip(views, used) if u > 0]))
                                                for a in names},
                              "budget_bytes": float(ctx.out["schedule"][mesh]["budget_bytes"])}
        draws = K.split_bootstrap_draws(n_ids, BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL
        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        problems: List[str] = []
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            # The A/A control: the baseline timed twice, the same statistic on both sides.
            control = P.pooled_control({m: sums[m]["baseline_b"] for m in meshes}, {m: sums[m]["baseline"] for m in meshes},
                                       draws, level, limit, half)
            gate = P.pooled_median_ci({m: [sums[m][a] for a in learned] for m in meshes},
                                      {m: sums[m]["baseline"] for m in meshes}, draws, level)
            # The ablations: reported only, the same pooled statistic against the same baseline, never a criterion.
            ablation = {a: P.pooled_median_ci({m: [sums[m][a]] for m in meshes}, {m: sums[m]["baseline"] for m in meshes},
                                              draws, level) for a in (STATIC, DISTANCE)}
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "ablation": ablation,
                           "missed_share_mean": {a: float(np.mean([per_mesh[m]["missed_share"][a] for m in meshes]))
                                                 for a in names}}
            ctx.metrics[f"median_ratio_vs_baseline_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_baseline_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled learned / baseline stall {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %; ablations (reported) "
                  + ", ".join(f"{a} {_f(ablation[a]['median'])}" for a in ablation))
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        for mesh in order:
            renderer = G.renderer_problem(headers[mesh], CFG["renderer_required"])
            if renderer:
                problems.append(f"{mesh}: {renderer}")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier or another GPU says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the pooled worst-seed median and its joint CI; ablations")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_baseline": u["gate"]["median"],
                         "ci_upper_vs_baseline": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        # A PASS is unearned when a constant or distance-rule ablation is at least as fast as the learned arm (ratio at most
        # the learned ratio): the learned network then did not beat the cheap rule it was meant to beat.
        unearned: List[str] = []
        for unit, u in units.items():
            learned_ratio = float(u["gate"]["median"])
            for name, label in ((STATIC, "constant"), (DISTANCE, "distance rule")):
                if float(u["ablation"][name]["median"]) <= learned_ratio:
                    unearned.append(f"{unit}: the {label} ablation ({_f(u['ablation'][name]['median'])}) is at least as "
                                    f"fast as learned ({_f(learned_ratio)})")
        verdict = result.verdict
        if verdict == "PASS" and unearned:
            verdict = "PASS (unearned)"
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 *([f"Unearned: {'; '.join(unearned)}.", ""] if unearned else []),
                 "| tier | meshes | learned / baseline stall (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Order seed {CFG['order_seed']}, "
                  f"{ctx.p['repeats']} timed rounds, {CFG['inner']} inner repeats per sample.", "",
                  "## Ablations (reported, never gated)", "",
                  "| tier | constant (keep coarse mips) / baseline | distance rule / baseline |",
                  "|---|---:|---:|"]
        for unit, u in units.items():
            ab = u["ablation"]
            lines.append(f"| {unit} | {_f(ab[STATIC]['median'])} | {_f(ab[DISTANCE]['median'])} |")
        lines += ["", "## Per tier, reported with the gate", "",
                  "| tier | missed share baseline | missed share learned (mean over seeds) | missed share constant | "
                  "budget bytes (mean) |", "|---|---:|---:|---:|---:|"]
        for unit, u in units.items():
            ms = u["missed_share_mean"]
            learned_mean = float(np.mean([ms[k] for k in ms if k.startswith("learned_seed")]))
            budgets = [s["budget_bytes"] for s in per_mesh.values() if s["tier"] == unit]
            lines.append(f"| {unit} | {_f(ms['baseline'])} | {_f(learned_mean)} | {_f(ms[STATIC])} | "
                         f"{float(np.mean(budgets)):.0f} |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | textures | views used / scored | stall ns per view (mean, baseline) | prefetch bytes "
                  "per view (baseline) | missed share baseline |", "|---|---|---:|---:|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['textures']} | {s['views_used']} / {s['views_scored']} | "
                         f"{s['stall_ns_mean']['baseline']:.1f} | {s['prefetch_bytes_per_view']['baseline']:.0f} | "
                         f"{_f(s['missed_share']['baseline'])} |")
        lines += ["", "## What this does not say", "",
                  "- The gate counts synchronous uploads only; prefetch uploads are asynchronous in a real engine and are "
                  "reported as bytes, not timed.",
                  "- The textures are synthetic and the visibility test is a centre test; one needed mip per texture.",
                  "- The learned arm sees the poses of views v-1 and v-2 and the baseline sees the need of view v-1; no arm "
                  "sees view v itself.",
                  "- The held-out order is a greedy nearest-neighbour walk over the cap views, not a recorded trajectory.",
                  "- Upload timing is hot (one pool, no disk, no decode): a floor on a real stall, not a frame time.",
                  "- Image quality and missed texels are reported only.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        note = DECLARED + (". Unearned PASS: " + "; ".join(unearned) if unearned else "")
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of the pinned files are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values())]}),
    # Full: idea 96's 9 merged meshes, all three seeds, the timed rounds of the config.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, few timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), data_stage(), train_stage(), schedule_stage(), stall_stage(), score_stage(),
          summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
