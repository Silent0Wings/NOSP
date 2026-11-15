"""
Idea 106 - a learned light list per screen tile from the camera position (REDESIGNED 2026-11-13). Per size tier, on idea 96's
9 merged meshes, the CPU time per view of the tiled light list build (the lights a small network keeps per tile, tested
exactly) against the exact per-tile frustum test of every light (the usual tiled light culling pass), with idea 93's pooled
statistic and joint whole-direction CI, and a pooled A/A control of the exact baseline. Each mesh has its own synthetic
lights (in the mesh's extent around its rig centre), its own views on its own far shells, its own networks and its own tau.
Two ablations (a constant list and a distance-rule list, both calibrated the same way) are reported, never gated.
Plan: .ignore/implementation/plan_tiled_light_lists.md.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 92's gpu helpers (G: renderer and disk checks,
the far rows), idea 93's pooled_core (P: direction sums, the pooled statistic, the A/A control), idea 56's bootstrap draws
(K), idea 73's CI constants (BAR), and idea 95's size tiers (through idea 96's flow, Z). The CSV reader, the header and row
checks and the guard are this idea's own (tiled_light_lists_core.py), because the tool's columns are this idea's.

    source      the pins (idea 96's code, config, state.json and recorded outputs; each mesh's poses and OBJ), read, not re-run
    scene       per mesh: the extent of the merged mesh about its rig centre, the lights, the calibration and training views
                (on the mesh's far shells) and the held-out camera rows (idea 95's poses at idea 96's cap_far_rows)
    tool        this idea's tool at its pin, then --self-check
    labels      per mesh, the calibration and training views through the tool in --mode labels (the exact lists)
    train       per mesh and seed, one small MLP (torch, CPU); per mesh, the constant table (the label share per pair)
    calibrate   per mesh, tau for each network and for each ablation: the largest threshold dropping at most the budget
    probs       per mesh, the keep probabilities of the held-out views (float32 (views, tiles, lights)) per arm
    time        per mesh, the tool in --mode time: the exact baseline, its A/A twin, the networks and the ablations
    score       the network-must-decide guard and the baseline-share check; per tier: the pooled A/A control, the pooled
                worst-seed ratio with its joint CI (the gate) and the ablation ratios (reported)
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import importlib.util
import json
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

import tiled_light_lists_core as Q  # noqa: E402  (this idea's gate, scene, tiles, threshold rule and guards)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "tiled_light_lists.json").read_text(encoding="utf-8"))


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

W, H, TILE = int(CFG["image"]["width"]), int(CFG["image"]["height"]), int(CFG["image"]["tile"])
ABLATIONS = [str(a) for a in CFG["ablations"]]  # ["const", "dist"]: reported, never gated
# Seeds of the per-view light offsets (one per set of views; each mesh offsets its seed by its name).
OFFSET_SEEDS = {"calibrate": 20261120, "train": 20261121, "held_out": 20261122}


def _net(seed: Any) -> str:
    return f"net_seed{int(seed)}"


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _rel(ctx: Context, path: Path) -> str:
    return Path(path).relative_to(ctx.root).as_posix()


def _repo_rel(path: Any) -> str:
    return Path(path).relative_to(fc.REPO).as_posix()


def _tiles() -> int:
    across, down = Q.grid_shape(W, H, TILE)
    return across * down


def _pairs() -> int:
    return _tiles() * Q.LIGHTS


def _obj_path(info: Dict[str, Any]) -> Path:
    args = [str(a) for a in info["mesh_args"]]
    return Path(args[args.index("--mesh") + 1])


def _pin_problems(pins: Dict[str, str]) -> tuple:
    """(unpinned, broken): an empty pin is unpinned (the run waits for the main session, INCOMPLETE); a pinned file that is
    missing or has another digest is broken (StepFailed)."""
    unpinned: List[str] = []
    broken: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not want:
            unpinned.append(f"{rel} is not pinned")
        elif not path.is_file():
            broken.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            broken.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    return unpinned, broken


def _labels(ctx: Context, mesh: str, name: str) -> np.ndarray:
    info = ctx.out["labels"][mesh][name]
    raw = np.fromfile(ctx.root / info["labels"], np.uint8)
    return raw.reshape(info["views"], _tiles(), Q.LIGHTS).astype(bool)


def _mesh_geometry(ctx: Context, mesh: str) -> Dict[str, Any]:
    sc = ctx.out["scene"][mesh]
    return {"centre": ctx.out["meshes"][mesh]["rig_centre"], "radius": float(sc["region_radius"])}


def _load_csv(ctx: Context, rel: str, width: int) -> np.ndarray:
    """A CSV of this idea (one header line) as (rows, width) floats."""
    return np.loadtxt(ctx.root / rel, delimiter=",", skiprows=1).reshape(-1, width)


def _features(ctx: Context, mesh: str, cameras: np.ndarray, offsets: np.ndarray) -> np.ndarray:
    """The network inputs of each view, relative to the light ball of that view (rig centre plus the view's offset)."""
    g = _mesh_geometry(ctx, mesh)
    centres = np.asarray(g["centre"], np.float64).reshape(1, 3) + np.asarray(offsets, np.float64).reshape(-1, 3)
    return Q.tile_features(cameras, Q.tile_rects(W, H, TILE), W, H, centres, g["radius"])


def _mlp(torch: Any, inputs: int, outputs: int) -> Any:
    layers: List[Any] = []
    width = inputs
    for h in CFG["mlp_hidden"]:
        layers += [torch.nn.Linear(width, int(h)), torch.nn.ReLU()]
        width = int(h)
    layers.append(torch.nn.Linear(width, outputs))
    return torch.nn.Sequential(*layers)


def _infer(torch: Any, net: Any, feats: np.ndarray) -> np.ndarray:
    """(V, tiles, lights) float32 keep probabilities of the feature rows (V, tiles, 7)."""
    v = feats.shape[0]
    with torch.no_grad():
        p = torch.sigmoid(net(torch.from_numpy(feats.reshape(-1, feats.shape[-1])))).numpy()
    return p.reshape(v, _tiles(), Q.LIGHTS).astype(np.float32)


def _load_net(torch: Any, ctx: Context, mesh: str, seed: int) -> Any:
    net = _mlp(torch, 7, Q.LIGHTS)
    net.load_state_dict(torch.load(ctx.root / ctx.out["models"][mesh][str(seed)], map_location="cpu"))
    net.eval()
    return net


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode, read: every pinned file checked (idea 96's code and config, its state.json,
    the merged meshes, the poses and the masks), then idea 96's inputs and check outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root']}/state.json"
        run96 = F96.CFG["source_runs"][ctx.mode]
        stages = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"] if (fc.REPO / state_rel).is_file() else {}
        missing = [s for s in ("inputs", "check") if s not in stages]
        mesh_files: Dict[str, str] = {}
        if not missing:
            for name in stages["inputs"]["outputs"]["order"]:
                info = stages["inputs"]["outputs"]["meshes"][name]
                mesh_files[_repo_rel(info["poses"])] = CFG["mesh_pins"].get(_repo_rel(info["poses"]), "")
                mesh_files[_repo_rel(_obj_path(info))] = CFG["mesh_pins"].get(_repo_rel(_obj_path(info)), "")
        pins = {**CFG["pins"], state_rel: run["state_sha256"], **run["input_pins"], **F96.CFG["pins"],
                f"{run96['root']}/state.json": run96["state_sha256"], **run96["mask_pins"], **mesh_files}
        unpinned, broken = _pin_problems(pins)
        if broken:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(broken))
        if unpinned:
            raise Incomplete("pins are empty, the run is INCOMPLETE until the main session fills them: "
                             + "; ".join(unpinned[:3]) + (f" (and {len(unpinned) - 3} more)" if len(unpinned) > 3 else ""))
        if missing:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks its stages {missing}")
        out = {"meshes": stages["inputs"]["outputs"]["meshes"], "order": stages["inputs"]["outputs"]["order"],
               "direction_ids": stages["check"]["outputs"]["direction_ids"],
               "hole_shares": stages["check"]["outputs"]["hole_shares"]}
        if sorted(out["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 has {sorted(out['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        print(f"  idea 96's {ctx.mode} run: {len(out['order'])} meshes read")
        return out
    return Stage("source", guarded(fn), "the pins and idea 96's recorded inputs and check outputs, read, not re-run")


def scene_stage() -> Stage:
    """Per mesh: the region (the largest vertex distance from the rig centre, read from the merged OBJ), the lights, the
    calibration and training views on the mesh's far shells, and the held-out rows of idea 95's poses at idea 96's rows."""
    def fn(ctx: Context):
        scene: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            centre = [float(v) for v in info["rig_centre"]]
            radius = Q.mesh_extent(Q.obj_vertices(_obj_path(info)), centre)
            lights = Q.split_lights(Q.mesh_seed(CFG["scene"]["seed"], mesh), Q.LIGHTS, centre, radius,
                                    tuple(CFG["scene"]["light_radius_share"]))
            lights_csv = Q.write_lights(folder / "lights.csv", lights)
            entry: Dict[str, Any] = {"region_radius": radius, "lights": _rel(ctx, lights_csv)}
            share = float(CFG["light_offset_share"])
            for name, seed, count in (("calibrate", Q.CALIB_SEED, int(CFG["calibrate_views"])),
                                      ("train", Q.TRAIN_SEED, int(CFG["train_views"]))):
                cams = Q.split_views(Q.mesh_seed(seed, mesh), count, centre, info["distances"])
                csv_path = Q.write_cameras(folder / f"{name}_cameras.csv", cams)
                offs = Q.view_offsets(Q.mesh_seed(OFFSET_SEEDS[name], mesh), count, radius, share)
                off_path = Q.write_offsets(folder / f"{name}_offsets.csv", offs)
                entry[name] = {"cameras": _rel(ctx, csv_path), "offsets": _rel(ctx, off_path), "views": count}
            held = Q.read_poses_cameras(info["poses"], info["cap_far_rows"])
            held_csv = Q.write_cameras(folder / "held_out_cameras.csv", held)
            offs = Q.view_offsets(Q.mesh_seed(OFFSET_SEEDS["held_out"], mesh), held.shape[0], radius, share)
            off_path = Q.write_offsets(folder / "held_out_offsets.csv", offs)
            entry["held_out"] = {"cameras": _rel(ctx, held_csv), "offsets": _rel(ctx, off_path),
                                 "views": int(held.shape[0])}
            scene[mesh] = entry
            print(f"  {mesh}: extent {radius:.4f} about the rig centre, {len(info['cap_far_rows'])} held-out views")
        return {"scene": scene}
    return Stage("scene", guarded(fn), "per mesh: the region, the lights, the calibration and training views, the held-out rows")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/106_tiled_light_lists/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/tiled_light_lists.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, then its --self-check")


def labels_stage() -> Stage:
    """Per mesh, the calibration and training views labelled by the tool (exact lists, uint8)."""
    def fn(ctx: Context):
        labels: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            sc = ctx.out["scene"][mesh]
            labels[mesh] = {}
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)  # main session fix 2026-11-14: the tool and torch.save need it to exist
            for name in ("calibrate", "train"):
                count = int(sc[name]["views"])
                prefix = folder / name
                fc.run([TOOL, "--lights", ctx.root / sc["lights"], "--cameras", ctx.root / sc[name]["cameras"],
                        "--offsets", ctx.root / sc[name]["offsets"], "--out", prefix, "--mode", "labels",
                        "--width", str(W), "--height", str(H), "--tile", str(TILE)],
                       log=folder / f"{name}_labels.log")
                bin_path = Path(f"{prefix}_labels.bin")
                expected = count * _tiles() * Q.LIGHTS
                if not bin_path.is_file() or bin_path.stat().st_size != expected:
                    raise fc.StepFailed(f"{mesh} {name}: the tool wrote no {bin_path.name} of {expected} bytes")
                labels[mesh][name] = {"labels": _rel(ctx, bin_path), "views": count}
            print(f"  {mesh}: labels for {sc['calibrate']['views']} calibration and {sc['train']['views']} training views")
        return {"labels": labels}
    return Stage("labels", guarded(fn), "per mesh, the calibration and training views through the tool in --mode labels")


def train_permutation(n: int, gen):
    """The training minibatch order for one epoch (torch.randperm with the seeded generator); rule-9 lint: random draws only
    inside train_*/split_* functions."""
    import torch
    return torch.randperm(n, generator=gen)


def train_stage() -> Stage:
    """Per mesh and seed, one MLP on the mesh's training labels (BCE with a positive weight from the label balance); per
    mesh, the constant table: the share of training views in which each (tile, light) pair is exactly visible."""
    def fn(ctx: Context):
        import torch  # the training stage only

        models: Dict[str, Dict[str, str]] = {}
        tables: Dict[str, str] = {}
        for mesh in ctx.out["order"]:
            sc = ctx.out["scene"][mesh]
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)  # main session fix 2026-11-14: the tool and torch.save need it to exist
            cams = _load_csv(ctx, sc["train"]["cameras"], 7)
            feats = _features(ctx, mesh, cams, _load_csv(ctx, sc["train"]["offsets"], 3))
            labels = _labels(ctx, mesh, "train")
            x = torch.from_numpy(feats.reshape(-1, feats.shape[-1]))
            y = torch.from_numpy(labels.reshape(-1, Q.LIGHTS).astype(np.float32))
            pos = y.mean(dim=0).clamp(min=1e-6)
            pos_weight = ((1.0 - pos) / pos).clamp(max=float(CFG["max_pos_weight"]))
            models[mesh] = {}
            for seed in ctx.p["seeds"]:
                seed = int(seed)
                torch.manual_seed(seed)
                net = _mlp(torch, x.shape[1], Q.LIGHTS)
                loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=pos_weight)
                opt = torch.optim.Adam(net.parameters(), lr=float(CFG["learning_rate"]))
                gen = torch.Generator().manual_seed(seed)
                n = x.shape[0]
                loss = torch.zeros(())
                for _epoch in range(int(CFG["epochs"])):
                    perm = train_permutation(n, gen)
                    for i in range(0, n, int(CFG["batch"])):
                        idx = perm[i:i + int(CFG["batch"])]
                        opt.zero_grad()
                        loss = loss_fn(net(x[idx]), y[idx])
                        loss.backward()
                        opt.step()
                path = folder / f"net_seed{seed}.pt"
                torch.save(net.state_dict(), path)
                models[mesh][str(seed)] = _rel(ctx, path)
                print(f"  {mesh} seed {seed}: trained on {n} tile rows, last batch loss {float(loss):.4f}")
            table = folder / "const_table.bin"
            Q.const_probs(labels).tofile(table)
            tables[mesh] = _rel(ctx, table)
        return {"models": models, "const_tables": tables}
    return Stage("train", guarded(fn), "per mesh and seed, one MLP on the training labels (torch, CPU); the constant table")


def calibrate_stage() -> Stage:
    """Per mesh, tau for each network and each ablation on the mesh's calibration views: at most the budget of the visible
    pairs dropped (plan 3.3). The distance rule's dmax is fixed here, on the calibration views, and kept for the held-out views."""
    def fn(ctx: Context):
        import torch

        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            sc = ctx.out["scene"][mesh]
            cams = _load_csv(ctx, sc["calibrate"]["cameras"], 7)
            offs = _load_csv(ctx, sc["calibrate"]["offsets"], 3)
            feats = _features(ctx, mesh, cams, offs)
            visible = _labels(ctx, mesh, "calibrate")
            budget = float(CFG["budget"])
            taus: Dict[str, float] = {}
            for seed in ctx.p["seeds"]:
                net = _load_net(torch, ctx, mesh, int(seed))
                taus[_net(seed)] = Q.choose_tau(_infer(torch, net, feats), visible, budget)
            table = np.fromfile(ctx.root / ctx.out["const_tables"][mesh], np.float32).reshape(_tiles(), Q.LIGHTS)
            taus["const"] = Q.choose_tau(np.broadcast_to(table, visible.shape).astype(np.float32), visible, budget)
            lights = _load_csv(ctx, sc["lights"], 4)
            dmax = float(Q.eye_light_distances(cams, lights, offs).max()) * (1.0 + 1e-6)
            taus["dist"] = Q.choose_tau(Q.distance_probs(cams, lights, _tiles(), dmax, offs), visible, budget)
            out[mesh] = {"taus": taus, "dmax": dmax}
            print(f"  {mesh}: tau " + ", ".join(f"{k} {v:.6f}" for k, v in taus.items()))
        return {"calibration": out}
    return Stage("calibrate", guarded(fn), "per mesh, tau for each network and ablation (largest threshold within the budget)")


def probs_stage() -> Stage:
    """Per mesh, the keep probabilities of the held-out views for every arm (float32 (views, tiles, lights), camera row order)."""
    def fn(ctx: Context):
        import torch

        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            sc = ctx.out["scene"][mesh]
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)  # main session fix 2026-11-14: the tool and torch.save need it to exist
            cams = _load_csv(ctx, sc["held_out"]["cameras"], 7)
            offs = _load_csv(ctx, sc["held_out"]["offsets"], 3)
            feats = _features(ctx, mesh, cams, offs)
            files: Dict[str, str] = {}
            for seed in ctx.p["seeds"]:
                net = _load_net(torch, ctx, mesh, int(seed))
                path = folder / f"probs_{_net(seed)}.bin"
                _infer(torch, net, feats).tofile(path)
                files[_net(seed)] = _rel(ctx, path)
            table = np.fromfile(ctx.root / ctx.out["const_tables"][mesh], np.float32).reshape(_tiles(), Q.LIGHTS)
            path = folder / "probs_const.bin"
            np.ascontiguousarray(np.broadcast_to(table, (cams.shape[0], _tiles(), Q.LIGHTS)), np.float32).tofile(path)
            files["const"] = _rel(ctx, path)
            lights = _load_csv(ctx, sc["lights"], 4)
            dmax = float(ctx.out["calibration"][mesh]["dmax"])
            path = folder / "probs_dist.bin"
            np.ascontiguousarray(Q.distance_probs(cams, lights, _tiles(), dmax, offs), np.float32).tofile(path)
            files["dist"] = _rel(ctx, path)
            out[mesh] = {"cameras": sc["held_out"]["cameras"], "probs": files, "views": int(cams.shape[0])}
        return {"probs": out}
    return Stage("probs", guarded(fn), "per mesh and arm, the keep probabilities of the held-out views (offline)")


def time_stage() -> Stage:
    """Per mesh, the tool in --mode time: the exact baseline, its A/A twin, the networks and the two ablations."""
    def fn(ctx: Context):
        timed: Dict[str, Any] = {}
        learned = [_net(s) for s in ctx.p["seeds"]] + ABLATIONS
        arms = ["full", "full_b"] + learned
        for mesh in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}")
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)  # main session fix 2026-11-14: the tool and torch.save need it to exist
            prefix = folder / "run"
            info = ctx.out["probs"][mesh]
            held = ctx.out["scene"][mesh]["held_out"]
            args = [TOOL, "--lights", ctx.root / ctx.out["scene"][mesh]["lights"], "--cameras", ctx.root / info["cameras"],
                    "--offsets", ctx.root / held["offsets"], "--out", prefix, "--mode", "time", "--width", str(W), "--height", str(H), "--tile", str(TILE),
                    "--warmup", str(int(CFG["warmup"])), "--repeats", str(ctx.p["repeats"]),
                    "--inner", str(int(CFG["inner"])), "--order-seed", str(int(CFG["order_seed"]))]
            for arm in learned:
                tau = ctx.out["calibration"][mesh]["taus"][arm]
                args += ["--arm", f"{arm}=learned:{ctx.root / info['probs'][arm]}:{float(tau)!r}"]
            proc = fc.run([str(a) for a in args], log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
            lights_path = Path(f"{prefix}_lights.csv")
            if not lights_path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {lights_path.name} (exit {proc.returncode})")
            header, rows = Q.read_arm_csv(lights_path)
            problem = G.renderer_problem(header, CFG["renderer_required"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
            problems = Q.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                         repeats=ctx.p["repeats"], inner=int(CFG["inner"]),
                                         allow_battery=bool(CFG["allow_battery"]))
            problems += Q.rows_problems(rows, int(info["views"]), arms)
            if problems:
                raise fc.StepFailed(f"{mesh}: lights.csv: " + "; ".join(problems))
            timed[mesh] = {"lights": _rel(ctx, lights_path), "header": dict(header)}
            print(f"  {mesh}: {info['views']} views timed for {len(arms)} units")
        return {"timed": timed}
    return Stage("time", guarded(fn), "per mesh, the tool in --mode time (exact baseline, its A/A twin, networks, ablations)")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        nets = [_net(s) for s in seeds]
        pairs = _pairs()
        problems: List[str] = []
        blocked: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            views, directions = info["cap_far_rows"], np.asarray(info["direction_id"], np.int64)
            _, rows = Q.read_arm_csv(ctx.root / ctx.out["timed"][mesh]["lights"])
            stats = {a: Q.arm_stats(rows, a, len(views)) for a in ["full", "full_b", *nets, *ABLATIONS]}
            guard = Q.degenerate_problems({a: stats[a] for a in nets}, stats["full"], pairs)
            share = Q.kept_share_problems(stats["full"]["kept"], pairs, float(CFG["kept_share_min"]),
                                          float(CFG["kept_share_max"]))
            blocked += [f"{mesh}: {p}" for p in guard + share]
            sums[mesh] = {a: P.direction_sums(stats[a]["median"], directions, ids) for a in stats}
            kept_full = float(np.mean(stats["full"]["kept"]))
            cams = _load_csv(ctx, ctx.out["scene"][mesh]["held_out"]["cameras"], 7)
            eye_d = np.linalg.norm(cams[:, :3] - np.asarray(info["rig_centre"], np.float64), axis=1)
            shells = np.asarray(info["distances"], np.float64)
            shell_of = np.abs(eye_d[:, None] - shells[None, :]).argmin(axis=1)
            by_shell = []
            for j, dist in enumerate(shells):
                sel = shell_of == j
                by_shell.append({"shell": j, "distance": float(dist), "views": int(sel.sum()),
                                 "kept_share": float(np.mean(stats["full"]["kept"][sel])) / pairs if sel.any() else None,
                                 "lit_tiles": float(np.mean(stats["full"]["lit"][sel])) if sel.any() else None})
            per_mesh[mesh] = {
                "by_shell": by_shell,
                "tier": info["tier"], "triangles": info["triangles"], "pairs": pairs,
                "region_radius": float(ctx.out["scene"][mesh]["region_radius"]),
                "kept_full": kept_full, "kept_share_full": kept_full / pairs,
                "tested_full": float(np.mean(stats["full"]["tests"])),
                "tested_net": {a: float(np.mean(stats[a]["tests"])) for a in nets},
                "holes": {a: float(np.mean(stats[a]["holes"])) for a in nets + ABLATIONS},
                "hole_share": {a: float(np.mean(stats[a]["holes"]) / max(kept_full, 1.0)) for a in nets + ABLATIONS},
                "ratio_worst_seed": max(float(sums[mesh][a].sum() / sums[mesh]["full"].sum()) for a in nets),
                "ratio_ablation": {a: float(sums[mesh][a].sum() / sums[mesh]["full"].sum()) for a in ABLATIONS},
                "taus": ctx.out["calibration"][mesh]["taus"],
            }
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(arms: List[str], meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [sums[m][a] for a in arms] for m in meshes},
                                      {m: sums[m]["full"] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m]["full_b"] for m in meshes}, {m: sums[m]["full"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(nets, meshes)
            ablation = {a: pooled([a], meshes) for a in ABLATIONS}
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "ablation": ablation}
            ctx.metrics[f"median_ratio_vs_full_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_full_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled learned / exact build {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), constant {_f(ablation['const']['median'])}, distance {_f(ablation['dist']['median'])}, "
                  f"pooled A/A {_f(control['median'])} half-width {100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh, "hole_shares": ctx.out["hole_shares"], "blocked": blocked}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing guard, control or short tier says nothing about the learned list.
        if blocked or problems:
            parts = [f"degenerate or unfair run: {'; '.join(blocked)}" if blocked else "", "; ".join(problems)]
            raise Incomplete("BLOCKED: " + " | ".join(p for p in parts if p))
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "the network-must-decide guard, the baseline-share check, the pooled A/A control and "
                                       "the pooled worst-seed ratio with its joint CI, and the ablations (reported)")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh, shares = scores["units"], scores["per_mesh"], scores["hole_shares"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_full": u["gate"]["median"], "ci_upper_vs_full": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        unearned = []
        for unit, u in units.items():
            fastest = min(u["ablation"][a]["median"] for a in ABLATIONS)
            if u["gate"]["median"] >= fastest:
                unearned.append(f"{unit} (learned {_f(u['gate']['median'])}, fastest ablation {_f(fastest)})")
        passed_tiers = [r["unit"] for r in rows if GATE_SPEC.unit_passes(r)]
        unearned_pass = [t for t in passed_tiers if any(t.startswith(x.split(" (")[0]) for x in unearned)]
        decision = f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail})."
        if result.verdict == "PASS" and unearned_pass:
            decision = ("Decision: PASS UNEARNED, the learned list is at least as slow as a constant or distance-rule list in: "
                        + "; ".join(unearned) + ".")
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 decision, "",
                 "| tier | meshes | learned / exact build (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | constant / exact (reported) | distance / exact (reported) | gate | unearned |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c, ab = u["gate"], u["control"], u["ablation"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{_f(ab['const']['median'])} | {_f(ab['dist']['median'])} | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} | "
                         f"{'yes' if any(x.startswith(row['unit'] + ' ') for x in unearned) else 'no'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Order seed {CFG['order_seed']}, "
                  f"{CFG['inner']} builds per sample, tau per mesh in scores.json.", "",
                  "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | region radius | pairs | kept exact (share) | tested exact | tested learned "
                  "(mean, worst seed) | holes learned (mean) | hole share | worst-seed ratio | constant ratio | distance ratio "
                  "| idea 89's worst hole share |", "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['region_radius']:.4f} | {s['pairs']} | "
                         f"{s['kept_full']:.1f} ({100.0 * s['kept_share_full']:.2f} %) | {s['tested_full']:.1f} | "
                         f"{np.mean(list(s['tested_net'].values())):.1f} | {np.mean(list(s['holes'][a] for a in s['tested_net'])):.1f} | "
                         f"{100.0 * np.mean([s['hole_share'][a] for a in s['tested_net']]):.2f} % | "
                         f"{_f(s['ratio_worst_seed'])} | {_f(s['ratio_ablation']['const'])} | "
                         f"{_f(s['ratio_ablation']['dist'])} | {_f(shares.get(m))} |")
        lines += ["", "## Per shell (reported, never gated): exact kept share and lit tiles", "",
                  "| mesh | shell | distance | views | exact kept share | lit tiles (mean) |", "|---|---:|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            for sh in s["by_shell"]:
                share = "n/a" if sh["kept_share"] is None else f"{100.0 * sh['kept_share']:.3f} %"
                lit = "n/a" if sh["lit_tiles"] is None else f"{sh['lit_tiles']:.1f}"
                lines.append(f"| {m} | {sh['shell']} | {sh['distance']:.3f} | {sh['views']} | {share} | {lit} |")
        lines += ["", "## What this does not say", "",
                  "- The baseline is a CPU stand-in for GPU tiled light culling; the GPU pass is not timed.",
                  "- The frusta are built outside the timed part; shading is not timed.",
                  "- The lights are synthetic (one set per mesh, drawn in the mesh's extent); a moved light needs new labels and training.",
                  "- Holes are reported as raw data, not a caveat, and are not a gate criterion.",
                  f"- Quick runs use the quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        note = DECLARED + ("; PASS UNEARNED in " + ", ".join(unearned_pass) if unearned_pass else "")
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


def _pinned_digests() -> Dict[str, str]:
    rels = [*CFG["pins"], CFG["tool"], *CFG["mesh_pins"],
            *(f"{r['root']}/state.json" for r in CFG["source_runs"].values()),
            *(k for r in CFG["source_runs"].values() for k in r["input_pins"])]
    return {rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "") for rel in rels}


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config96=F96.CFG, pinned_sha256=_pinned_digests()),
    # Full: idea 96's 9 merged meshes, all three seeds, the configured timed rounds.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, a few timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), scene_stage(), tool_stage(), labels_stage(), train_stage(), calibrate_stage(), probs_stage(),
          time_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
