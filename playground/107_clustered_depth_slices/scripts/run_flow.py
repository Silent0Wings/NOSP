"""
Idea 107 - learned depth slicing of the camera-aligned light clusters: the CPU time of the clustered binning with slices
from a small model (ridge on the camera position) against the best constant gamma, per size tier, on idea 96's 9 merged
meshes and idea 89's held-out far cap views. Plan: .ignore/implementation/plan_clustered_depth_slices.md. The gate is
REDESIGNED 2026-11-13 (third re-audit, owner round 51 item 5; [ambigious] [need revision]) and is not yet declared by the
owner: this flow must not be run until it is (plan section 2).

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 93's pooled_core (P), idea 92's bootstrap
draws (K) and CI constants (BAR), idea 92's write_rows (the tool's view rows), idea 95's configs/size_tiers.json (the
image size, as idea 96 drew with it).

Scale. Each mesh has its own unit radius: half its nearest far shell (idea 96's distances[0] / 2). The lights are
anisotropic clusters on one side of the rig (1024 per mesh), the training cameras sit at 1.5 to 9 unit radii, the gate views
at 2, 4 and 8 unit radii.

Cost (plan section 3.4). cost(gamma) = light tests (cluster memberships) + kappa * the shading proxy, the shading proxy being
the sum over slices of the slice's share of the surface band times its memberships. kappa = pixels per tile / 64. The
label of a training view is the grid gamma with the least cost; the constant is the grid gamma with the least cost summed
over the training views of every seed.

Arms. base (gamma 1, reported only), const (the constant, the gate's comparison), const_b (the constant again, the A/A
control), learned_seedS (the ridge model of seed S, the gated arm).

    source      the pins and idea 96's recorded outputs (state.json: source, inputs, check), read, not re-run
    tool        this idea's tool at its pin, then --self-check
    data        per mesh: synthetic lights (split_lights, the scene seed); per model seed: synthetic training views
                (split_train_views), their labels (the cheapest grid gamma) and the 25 grid costs
    train       per mesh and model seed: ridge regression of log(gamma) on the camera features; the constant's gamma
    plan        per mesh and gate view: near, far and each arm's gamma; the degenerate-network and in-view guards end the run
    time        per mesh, the tool on the gate views; header and rows checked (order rule, no adjacent same arm)
    score       per tier: the pooled A/A control of the constant, the learned pooled statistic against the constant with its
                CI; the guard that the learned arm changed some count; reported rows against gamma 1
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import shutil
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

import clustered_depth_slices_core as Q  # noqa: E402  (this idea's gate, slices, costs, labels and model)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "clustered_depth_slices.json").read_text(encoding="utf-8"))
ORDER_RULE = "idea80_no_adjacent_same_arm"  # the tool's header value (cpp/src, kOrderRule)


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
F95, F93, F92, Z = F96.F95, F96.F93, F96.F92, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json, as idea 96 drew with it
write_rows = F92.write_rows

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded
ARMS_FIXED = ("base", "const", "const_b")  # gamma 1 (reported), the constant (the comparison), its A/A twin


def learned_arm(seed: int) -> str:
    return f"learned_seed{int(seed)}"


def arm_names(seeds: List[int]) -> List[str]:
    return [*ARMS_FIXED, *(learned_arm(s) for s in seeds)]


def unit_of(info: Dict[str, Any]) -> float:
    """The mesh's unit radius: half its nearest far shell (idea 96's distances, the smallest first)."""
    return float(min(info["distances"])) * float(CFG["unit_radius_of_nearest_far_shell"])


def kappa_value() -> float:
    """Shading weight: pixels per tile divided by the weight of one binning test in shading units (plan section 3.4)."""
    pixels_per_tile = (float(CFG95["width"]) / float(CFG["tiles_x"])) * (float(CFG95["height"]) / float(CFG["tiles_y"]))
    return pixels_per_tile / float(CFG["binning_to_shading_ratio"])


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _path(p: Any) -> Path:
    path = Path(str(p))
    return path if path.is_absolute() else fc.REPO / path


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


def read_poses(path: Path) -> Dict[int, Dict[str, float]]:
    """idea 95's poses.csv: the '#' comment line is skipped; rows keyed by index."""
    with open(path, encoding="utf-8", newline="") as f:
        lines = [line for line in f if not line.startswith("#")]
    out: Dict[int, Dict[str, float]] = {}
    for row in csv.DictReader(lines):
        out[int(row["index"])] = {k: float(v) for k, v in row.items() if k != "index"}
    return out


def pose_of(poses: Dict[int, Dict[str, float]], view: int) -> Dict[str, Any]:
    p = poses[int(view)]
    return {"camera": [p["px"], p["py"], p["pz"]], "target": [p["tx"], p["ty"], p["tz"]],
            "up": [p["ux"], p["uy"], p["uz"]], "fovy": p["fovy"]}


def tan_halves(fovy_deg: float) -> tuple:
    """tan(fovy / 2) vertical and horizontal (the image aspect of idea 95's size, as idea 96 drew it)."""
    ty = math.tan(math.radians(float(fovy_deg)) / 2.0)
    return ty * CFG95["width"] / CFG95["height"], ty


def scene_lights(index: int, rig: List[float], unit: float) -> np.ndarray:
    """The mesh's synthetic lights (the scene seed, offset by the mesh's position in the run order)."""
    return Q.split_lights(int(CFG["scene_seed"]) + 1000 * index, rig, int(CFG["lights_per_mesh"]), unit,
                          clusters=int(CFG["light_clusters"]))


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode, read: every pinned file checked (idea 96's code and config, the
    idea 97 and 93 files this flow leans on), then idea 96's inputs and check outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root']}/state.json"
        run96 = F96.CFG["source_runs"][ctx.mode]
        pins = {**CFG["pins"], state_rel: run["state_sha256"], **run["input_pins"], **F96.CFG["pins"],
                f"{run96['root']}/state.json": run96["state_sha256"], **run96["mask_pins"]}
        problems = _pin_problems(pins)
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        stages = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("source", "inputs", "check") if s not in stages]
        if missing:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks its stages {missing}")
        out = {"merged": stages["source"]["outputs"]["merged"], "meshes": stages["inputs"]["outputs"]["meshes"],
               "order": stages["inputs"]["outputs"]["order"], "direction_ids": stages["check"]["outputs"]["direction_ids"],
               "hole_shares": stages["check"]["outputs"]["hole_shares"]}
        if sorted(out["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 drew {sorted(out['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        print(f"  idea 96's {ctx.mode} run: {len(out['order'])} meshes read")
        return out
    return Stage("source", guarded(fn), "the pins and idea 96's recorded outputs (inputs, check), read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/107_clustered_depth_slices/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/clustered_depth_slices.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, then its --self-check")


def data_stage() -> Stage:
    """Per mesh: the scene's lights; per model seed: the training views, their cheapest-gamma labels and their grid costs,
    one CSV per pair (columns camera_x, camera_y, camera_z, label_gamma, cost_<gamma> for each grid gamma)."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        kappa = kappa_value()
        header = "camera_x,camera_y,camera_z,label_gamma," + ",".join(f"cost_{g:.4f}" for g in Q.GAMMAS)
        for index, mesh in enumerate(ctx.out["order"]):
            info = ctx.out["meshes"][mesh]
            rig = [float(v) for v in info["rig_centre"]]
            unit = unit_of(info)
            lights = scene_lights(index, rig, unit)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            lights_path = folder / "lights.csv"
            np.savetxt(lights_path, lights, delimiter=",", header="x,y,z,r", comments="", fmt="%.9g")
            tan_x, tan_y = tan_halves(info["fovy"])
            out[mesh] = {"lights": lights_path.relative_to(ctx.root).as_posix(), "unit_radius": unit, "labels": {}}
            for seed in ctx.p["model_seeds"]:
                cams = Q.split_train_views(int(seed), rig, int(CFG["train_views"]), unit, tuple(CFG["train_shell_range"]))
                table = []
                for cam in cams:
                    fwd, rgt, up = Q.view_frame(cam, rig, [0.0, 1.0, 0.0])
                    vl = np.column_stack([Q.to_view(lights[:, :3], cam, fwd, rgt, up), lights[:, 3]])
                    band = Q.surface_band(cam, rig, [0.0, 1.0, 0.0], rig, unit)
                    costs = Q.grid_costs(vl, unit, int(CFG["slices"]), int(CFG["tiles_x"]), int(CFG["tiles_y"]), tan_x, tan_y,
                                         band, kappa)
                    label = Q.GAMMAS[int(np.argmin(costs))]  # ties to the lower gamma
                    table.append(np.concatenate([cam, [label], costs]))
                path = folder / f"train_seed{int(seed)}.csv"
                np.savetxt(path, np.asarray(table), delimiter=",", header=header, comments="", fmt="%.9g")
                out[mesh]["labels"][str(int(seed))] = path.relative_to(ctx.root).as_posix()
            print(f"  {mesh}: unit radius {unit:.4f}, lights {len(lights)}, training views for {len(ctx.p['model_seeds'])} seeds")
        return {"data": out, "kappa": kappa}
    return Stage("data", guarded(fn), "per mesh: split_lights (scene seed, unit radius = half the nearest far shell); per model "
                                      "seed: split_train_views, the cheapest-gamma label and the 25 grid costs")


def train_stage() -> Stage:
    """Per mesh and model seed: ridge regression of log(gamma) on the 5 camera features (lambda from the config). Per mesh:
    the constant arm's gamma, the grid gamma with the least cost summed over every training view of every seed."""
    def fn(ctx: Context):
        models: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            rig = [float(v) for v in info["rig_centre"]]
            unit = unit_of(info)
            models[mesh] = {}
            summed = np.zeros(len(Q.GAMMAS))
            for seed in ctx.p["model_seeds"]:
                table = np.loadtxt(ctx.root / ctx.out["data"][mesh]["labels"][str(int(seed))], delimiter=",", skiprows=1)
                cams, gammas, costs = table[:, :3], table[:, 3], table[:, 4:]
                summed += costs.sum(axis=0)
                feats = Q.camera_features(cams, rig, unit)
                weights = Q.ridge_fit(feats, np.log(gammas), float(CFG["ridge_lambda"]))
                fit = Q.predict_gamma(weights, feats)
                models[mesh][str(int(seed))] = {"weights": weights.tolist(),
                                                "train_mean_abs_log_error": float(np.mean(np.abs(np.log(fit) - np.log(gammas))))}
            models[mesh]["const_gamma"] = Q.constant_gamma(summed)
            models[mesh]["const_summed_cost"] = summed.tolist()
        path = ctx.stage_dir / "models.json"
        path.write_text(json.dumps(models, indent=1), encoding="utf-8")
        return {"models": path.relative_to(ctx.root).as_posix()}
    return Stage("train", guarded(fn), "per mesh and model seed: ridge regression of log(gamma) on the camera features; the "
                                       "constant arm's gamma from the summed training costs")


def plan_stage() -> Stage:
    """Per mesh and gate view: near, far and each arm's gamma, one plan CSV per mesh. Guards before any timing: the baseline
    leaves enough lights in view on every gate view, and no learned arm made no choice (degenerate_gammas)."""
    def fn(ctx: Context):
        models = json.loads((ctx.root / ctx.out["models"]).read_text(encoding="utf-8"))
        seeds = [int(s) for s in ctx.p["model_seeds"]]
        min_in_view = int(CFG["min_lights_in_view"])
        plans: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            rig = [float(v) for v in info["rig_centre"]]
            unit = unit_of(info)
            tan_x, tan_y = tan_halves(info["fovy"])
            poses = read_poses(_path(info["poses"]))
            lights = np.loadtxt(ctx.root / ctx.out["data"][mesh]["lights"], delimiter=",", skiprows=1)
            views: List[int] = [int(v) for v in info["cap_far_rows"]]
            cams, nears, fars, feats = [], [], [], []
            for view in views:
                pose = pose_of(poses, view)
                cam = np.asarray(pose["camera"], np.float64)
                fwd, rgt, up = Q.view_frame(cam, pose["target"], pose["up"])
                vl = np.column_stack([Q.to_view(lights[:, :3], cam, fwd, rgt, up), lights[:, 3]])
                near, far = Q.view_range(vl, unit)
                n_in = Q.lights_in_view(vl, tan_x, tan_y)
                if n_in < min_in_view:
                    raise Incomplete(f"BLOCKED: {mesh} view {view}: only {n_in} lights in view (need {min_in_view}); the "
                                     "baseline does no real work there, so the verdict is INCOMPLETE")
                cams.append(cam)
                nears.append(near)
                fars.append(far)
                feats.append(Q.camera_features(cam[None, :], rig, unit)[0])
            feat = np.asarray(feats)
            learned: Dict[int, np.ndarray] = {}
            for seed in seeds:
                w = np.asarray(models[mesh][str(seed)]["weights"], np.float64)
                learned[seed] = Q.predict_gamma(w, feat)
                reason = Q.degenerate_gammas(learned[seed])
                if reason:
                    raise Incomplete(f"BLOCKED: degenerate network on {mesh} seed {seed}: {reason}")
            const = float(models[mesh]["const_gamma"])
            folder = ctx.stage_dir / mesh
            path = folder / "plan.csv"
            rows = [["view", "arm", "gamma", "near", "far"]]
            for i, view in enumerate(views):
                gammas = {"base": Q.BASELINE_GAMMA, "const": const, "const_b": const}
                for seed in seeds:
                    gammas[learned_arm(seed)] = float(learned[seed][i])
                for arm in arm_names(seeds):
                    rows.append([str(view), arm, f"{gammas[arm]:.9g}", f"{nears[i]:.9g}", f"{fars[i]:.9g}"])
            folder.mkdir(parents=True, exist_ok=True)
            path.write_text("\n".join(",".join(r) for r in rows) + "\n", encoding="utf-8")
            plans[mesh] = path.relative_to(ctx.root).as_posix()
            print(f"  {mesh}: {len(views)} gate views, every view has at least {min_in_view} lights in view; constant gamma {const}")
        return {"plans": plans}
    return Stage("plan", guarded(fn), "per mesh and gate view: near, far and each arm's gamma (plan CSV for the tool); guards: "
                                      "lights in view, degenerate network")


def time_mesh(ctx: Context, mesh: str, info: Dict[str, Any], folder: Path) -> Dict[str, Any]:
    """One run of the tool on one mesh, on idea 96's gate views; header and rows checked."""
    rows_file = write_rows(folder / "view_rows.txt", info["cap_far_rows"])
    prefix = folder / "run"
    args = [TOOL, "--poses", str(_path(info["poses"])), "--lights", ctx.root / ctx.out["data"][mesh]["lights"],
            "--plan", ctx.root / ctx.out["plans"][mesh], "--view-rows", rows_file, "--out", prefix,
            "--slices", str(int(CFG["slices"])), "--tiles-x", str(int(CFG["tiles_x"])),
            "--tiles-y", str(int(CFG["tiles_y"])), "--capacity", str(int(CFG["cluster_capacity"])),
            "--width", str(int(CFG95["width"])), "--height", str(int(CFG95["height"])),
            "--warmup", str(int(CFG["warmup"])),
            "--repeats", str(ctx.p["repeats"]), "--picks", str(int(CFG["picks"])),
            "--order-seed", str(int(CFG["order_seed"]))]
    if CFG["allow_battery"]:
        args.append("--allow-battery")
    proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
    if proc.returncode == 3:
        raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
    pick_path = Path(f"{prefix}_pick.csv")
    if not pick_path.is_file():
        raise fc.StepFailed(f"{mesh}: the tool wrote no {pick_path.name} (exit {proc.returncode})")
    header, rows = read_pick_csv(pick_path)
    if CFG["renderer_required"] not in header.get("renderer", ""):
        raise Incomplete(f"{mesh}: renderer {header.get('renderer')!r} is not the RTX 3080; the verdict is INCOMPLETE (BLOCKED)")
    if header.get("picks") != str(int(CFG["picks"])) or header.get("order_seed") != str(int(CFG["order_seed"])):
        raise fc.StepFailed(f"{mesh}: pick.csv header picks or order seed differ from the config")
    if header.get("order") != ORDER_RULE or header.get("adjacent_same_arm") != "0":
        raise fc.StepFailed(f"{mesh}: pick.csv order rule {header.get('order')!r}, adjacent same arm "
                            f"{header.get('adjacent_same_arm')!r} (expected {ORDER_RULE!r} and 0)")
    check_rows(rows, info["cap_far_rows"], arm_names([int(s) for s in ctx.p["model_seeds"]]))
    return {"pick": pick_path.relative_to(ctx.root).as_posix(), "header": dict(header)}


def read_pick_csv(path: Path) -> tuple:
    """PREFIX_pick.csv: '# key=value' header lines, then the columns of the tool (see the plan, section 3.5)."""
    header: Dict[str, str] = {}
    body: List[str] = []
    with open(path, encoding="utf-8", newline="") as f:
        for line in f:
            if line.startswith("#"):
                key, _, value = line[1:].strip().partition("=")
                header[key.strip()] = value.strip()
            else:
                body.append(line)
    rows = []
    for r in csv.DictReader(body):
        rows.append({"view": int(r["view"]), "arm": r["arm"], "light_tests": int(r["light_tests"]),
                     "empty_clusters": int(r["empty_clusters"]), "overfull_clusters": int(r["overfull_clusters"]),
                     "occupied_clusters": int(r["occupied_clusters"]), "active_lights": int(r["active_lights"]),
                     "median_ns": float(r["median_ns"]), "min_ns": float(r["min_ns"])})
    return header, rows


def check_rows(rows: List[Dict[str, Any]], views: List[int], arms: List[str]) -> None:
    """Every (view, arm) once, the times finite and positive."""
    want = {(int(v), a) for v in views for a in arms}
    got = [(r["view"], r["arm"]) for r in rows]
    if len(got) != len(set(got)) or set(got) != want:
        raise fc.StepFailed(f"pick rows: {len(got)} rows, expected {len(want)} (view, arm) pairs once each")
    for r in rows:
        if not (np.isfinite(r["median_ns"]) and r["median_ns"] > 0.0):
            raise fc.StepFailed(f"pick row {r['view']} {r['arm']}: median_ns {r['median_ns']} is not finite and positive")


def time_stage() -> Stage:
    def fn(ctx: Context):
        timed: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            problem = None
            if shutil.disk_usage(ctx.stage_dir).free < float(CFG["min_free_gb"]) * 1e9:
                problem = f"less than {CFG['min_free_gb']} GB free"
            if problem:
                raise Incomplete(f"{mesh}: {problem}")
            timed[mesh] = time_mesh(ctx, mesh, ctx.out["meshes"][mesh], ctx.stage_dir / mesh)
            print(f"  {mesh}: binning timed on {len(ctx.out['meshes'][mesh]['cap_far_rows'])} views")
        return {"timed": timed}
    return Stage("time", guarded(fn), "per mesh, the tool on idea 96's gate views, header and rows checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["model_seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        arms = arm_names(seeds)
        problems: List[str] = []
        per_mesh: Dict[str, Any] = {}
        ns: Dict[str, Dict[str, np.ndarray]] = {}
        tests: Dict[str, Dict[str, np.ndarray]] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            views, directions = [int(v) for v in info["cap_far_rows"]], [int(d) for d in info["direction_id"]]
            _, rows = read_pick_csv(ctx.root / ctx.out["timed"][mesh]["pick"])
            by_pair = {(r["view"], r["arm"]): r for r in rows}
            # Guard: a learned arm that changed no count against the constant made no choice beyond it.
            for seed in seeds:
                same = all((by_pair[(v, learned_arm(seed))]["light_tests"], by_pair[(v, learned_arm(seed))]["empty_clusters"],
                            by_pair[(v, learned_arm(seed))]["overfull_clusters"]) ==
                           (by_pair[(v, "const")]["light_tests"], by_pair[(v, "const")]["empty_clusters"],
                            by_pair[(v, "const")]["overfull_clusters"]) for v in views)
                if same:
                    raise Incomplete(f"BLOCKED: degenerate network on {mesh} seed {seed}: the learned slices give the same light "
                                     "tests, empty and overfull clusters as the constant gamma on every gate view")
            ns[mesh], tests[mesh] = {}, {}
            for arm in arms:
                ns[mesh][arm] = Q.direction_sums([by_pair[(v, arm)]["median_ns"] for v in views], directions, ids)
                tests[mesh][arm] = Q.direction_sums([by_pair[(v, arm)]["light_tests"] for v in views], directions, ids)
            per_mesh[mesh] = {
                "tier": info["tier"], "triangles": info["triangles"],
                "light_tests_ratio": {a: float(tests[mesh][a].sum() / max(tests[mesh]["const"].sum(), 1.0)) for a in arms},
                "lights_per_occupied": {a: float(sum(by_pair[(v, a)]["light_tests"] for v in views) /
                                                 max(sum(by_pair[(v, a)]["occupied_clusters"] for v in views), 1)) for a in arms},
                "overfull_clusters": {a: int(sum(by_pair[(v, a)]["overfull_clusters"] for v in views)) for a in arms},
                "active_lights_mean": float(np.mean([by_pair[(v, "const")]["active_lights"] for v in views]))}
            renderer = ctx.out["timed"][mesh]["header"].get("renderer", "")
            if CFG["renderer_required"] not in renderer:
                problems.append(f"{mesh}: renderer {renderer!r} is not the RTX 3080")
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL
        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            # The A/A control: the constant timed twice, the same statistic as the gate.
            control = P.pooled_control({m: ns[m]["const_b"] for m in meshes}, {m: ns[m]["const"] for m in meshes},
                                       draws, level, limit, half)
            gate = P.pooled_median_ci({m: [ns[m][learned_arm(s)] for s in seeds] for m in meshes},
                                      {m: ns[m]["const"] for m in meshes}, draws, level)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "reported": {
                "learned_vs_base": P.pooled_median_ci({m: [ns[m][learned_arm(s)] for s in seeds] for m in meshes},
                                                      {m: ns[m]["base"] for m in meshes}, draws, level),
                "const_vs_base": P.pooled_median_ci({m: [ns[m]["const"]] for m in meshes},
                                                    {m: ns[m]["base"] for m in meshes}, draws, level),
                "light_tests_vs_const": P.pooled_median_ci({m: [tests[m][learned_arm(s)] for s in seeds] for m in meshes},
                                                           {m: tests[m]["const"] for m in meshes}, draws, level)}}
            ctx.metrics[f"median_ratio_vs_const_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_const_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, learned / constant binning time {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh, "hole_shares": ctx.out["hole_shares"]}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier or another GPU says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": path.relative_to(ctx.root).as_posix()}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control of the constant, the learned pooled worst-seed median "
                                       "against the constant with its joint CI; gamma 1 and the counts reported")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh, shares = scores["units"], scores["per_mesh"], scores["hole_shares"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_const": u["gate"]["median"], "ci_upper_vs_const": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | learned / constant binning time (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Order seed {CFG['order_seed']}, "
                  f"{CFG['picks']} binnings per sample.", "", "## Per tier, reported with the gate (never gated)", "",
                  "| tier | constant / gamma 1 binning time | learned / gamma 1 binning time | light tests, learned / constant | "
                  "A/A half-width (constant) |", "|---|---:|---:|---:|---:|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {_f(r['const_vs_base']['median'])} | {_f(r['learned_vs_base']['median'])} | "
                         f"{_f(r['light_tests_vs_const']['median'])} | {100.0 * u['control']['half_width']:.3f} % |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | active lights (mean per view) | light tests ratio to the constant (per arm) | "
                  "lights per occupied cluster (per arm) | overfull clusters (per arm) | idea 89's worst hole share |",
                  "|---|---|---:|---:|---|---|---|---:|"]
        for m, s in per_mesh.items():
            ratios = ", ".join(f"{k} {_f(v)}" for k, v in s["light_tests_ratio"].items())
            per_occ = ", ".join(f"{k} {_f(v)}" for k, v in s["lights_per_occupied"].items())
            overfull = ", ".join(f"{k} {v}" for k, v in s["overfull_clusters"].items())
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {_f(s['active_lights_mean'])} | {ratios} | {per_occ} | "
                         f"{overfull} | {_f(shares.get(m))} |")
        lines += ["", "## What this does not say", "",
                  "- Only the CPU binning is timed. The shading pass that reads the clusters is not, so no frame time is "
                  "claimed; the shading proxy in the cost is a model, not a measurement.",
                  "- The lights are synthetic and seeded (split_lights); a real scene's light layout is not measured.",
                  "- Moving lights and moving objects are not modelled.",
                  "- The binning is timed hot: the view transform and the off-screen test are outside the timer, the data in "
                  "cache, one thread.",
                  "- The constant arm is one gamma per mesh chosen on the training views; gamma 1 is reported only.",
                  f"- Quick runs use idea 96's quick pair, one model seed and {CFG['quick_repeats']} timed rounds, and are "
                  "never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values())]}),
    # Full: idea 96's 9 merged meshes, all three model seeds, 20 timed rounds.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              model_seeds=list(CFG["model_seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one model seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               model_seeds=list(CFG["model_seeds"][:1]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), data_stage(), train_stage(), plan_stage(), time_stage(), score_stage(),
          summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
