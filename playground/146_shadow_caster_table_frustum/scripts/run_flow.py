"""
Idea 146 - idea 109's fixed variant: shadow casters from a precomputed table over light poses, ALWAYS intersected with the
light frustum, with every per-frame cost counted on both sides (GPU pass + CPU decision + CPU hand-off), against plain
light-frustum culling. Per size tier, on idea 96's 9 merged meshes and idea 109's held-out light poses.
Plan: .ignore/implementation/plan_shadow_caster_table_frustum.md.

Why idea 109 failed and what is different here (its audit): its network's keep list was never intersected with the light
frustum (here: table AND frustum, by construction and checked); it had 512 training light poses (here: 8192 per seed); its
network ran in Python on the CPU and its cost was not in the gate (here: no network at all, a native table lookup, and
the gate counts the decision and the hand-off of both arms).

How the reuse works. Idea 109's recorded run is READ (state.json, each mesh's group map, boxes, held-out light poses and
held-out labels, all pinned by sha256), never re-run; its core module is loaded by path for frustum_keep_mask,
split_light_poses and the baseline guard. Idea 96's flow is loaded by path under a private name for the shared statistics
(idea 93's pooled_core P, idea 56's bootstrap draws K, idea 73's CI constants BAR, idea 95's size tiers Z, idea 87's
gpu_core G). Nothing of theirs is rebound or edited.

    source      the pins, then idea 109's recorded meshes, groups, held-out light poses and held-out labels, read
    tool        idea 146's tool at its pin, then --self-check
    room        PRE-CHECK, before the long stages: the frame cost of the exact visible groups (the oracle) against the
                light frustum's, timed with few rounds; under 2 % of room in a tier ends the run INCOMPLETE; the baseline
                guard of idea 109 (the frustum must cull) is read here too
    poses       per mesh and seed: the training light poses (idea 109's split_light_poses, many more directions)
    labels      per mesh: the tool's labels on the held-out poses (must agree with idea 109's) and on each seed's
                training poses (groups owning a shadow texel)
    table       per mesh and seed: the tool's cell of every pose, the table (per cell the union of the visible groups),
                its file, its expected held-out answer (table AND frustum), hit rate and holes; the one-cell ablation
    draw        per mesh: the tool's timed draw, arms full, full_b, frustum, oracle, table per seed, const_table; the
                groups each table arm drew must be exactly the expected answer
    score       per tier: the pooled A/A control and the pooled worst-seed table / frustum frame-cost ratio with its
                joint CI; reported figures
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import importlib.util
import json
import shutil
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import shadow_table_core as T  # noqa: E402  (this idea's gate, table, keep rule, frame cost and CSV reader)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "shadow_table.json").read_text(encoding="utf-8"))
LP: Dict[str, Any] = CFG["light_poses"]
TAB: Dict[str, Any] = CFG["table"]
DRAW: Dict[str, Any] = CFG["draw"]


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
Q109 = _load("idea109_core_for146", CFG["idea109_core"])  # frustum_keep_mask, split_light_poses, the baseline guard
guarded = F95.guarded

GATE, DECLARED, GATE_SPEC = T.GATE, T.DECLARED, T.GATE_SPEC
TOOL = fc.REPO / CFG["tool"]
GUARD_LOOSENED: Dict[str, float] = dict(CFG.get("guard_keep_max_by_shell", {}))
LIGHT_COLUMNS = ["pose", "split", "shell", "direction_id", "x", "y", "z"]
# The light-pose values that must be idea 109's (the held-out split is its recorded one).
SHARED_LIGHT_KEYS = ("shells", "directions_heldout", "heldout_seed", "fovy", "map_size", "near_factor", "far_factor")


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _us(ns: Any) -> str:
    return f"{float(ns) / 1000.0:.2f}" if isinstance(ns, (int, float)) and np.isfinite(ns) else "n/a"


def _rel(ctx: Context, path: Path) -> str:
    return Path(path).relative_to(ctx.root).as_posix()


def _pin_check(pins: Dict[str, str]) -> None:
    unpinned = sorted(rel for rel, want in pins.items() if not want)
    if unpinned:
        raise Incomplete("not pinned yet (configs/shadow_table.json): " + ", ".join(unpinned[:5]))
    problems = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} changed (is {fc.sha256_file(path)}, pinned {want})")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems[:8]))


def _write_csv(path: Path, rows: Sequence[Dict[str, Any]], columns: Sequence[str]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(columns))
        w.writeheader()
        for r in rows:
            w.writerow({c: r[c] for c in columns})


def _read_rows(path: Path) -> List[Dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _xyz(rows: Sequence[Dict[str, str]]) -> np.ndarray:
    return np.asarray([[float(r["x"]), float(r["y"]), float(r["z"])] for r in rows], np.float64).reshape(-1, 3)


def _mask_of(path: Path, rows: int, groups: int) -> np.ndarray:
    data = np.fromfile(path, np.uint8)
    if data.size != rows * groups:
        raise fc.StepFailed(f"{path.name} has {data.size} bytes, expected {rows} x {groups}")
    return data.reshape(rows, groups).astype(bool)


def _seeds(ctx: Context) -> List[int]:
    return [int(s) for s in ctx.p["seeds"]]


def _near_far(info: Dict[str, Any]) -> Tuple[float, float]:
    return float(LP["near_factor"]) * float(info["radius"]), float(LP["far_factor"]) * float(info["radius"])


def _boxes(info: Dict[str, Any]) -> Tuple[np.ndarray, np.ndarray]:
    """(lo (G, 3), hi (G, 3)): each group's box, idea 109's recorded boxes (float32, six per group)."""
    raw = np.fromfile(fc.REPO / info["boxes"], np.float32)
    if raw.size != int(info["groups"]) * 6:
        raise fc.StepFailed(f"{info['boxes']} holds {raw.size} values, expected {info['groups']} x 6")
    b = raw.reshape(-1, 6).astype(np.float64)
    return b[:, :3], b[:, 3:]


def _pass_args(info: Dict[str, Any], lights: Path) -> List[Any]:
    """The flags the tool's labels and draw modes share: the mesh, idea 109's group map, the light rows and the light's
    frustum (idea 109's values)."""
    near, far = _near_far(info)
    return [*info["mesh_args"], "--group-of", fc.REPO / info["group_of"], "--lights", lights,
            "--rig", ",".join(T.text9(v) for v in info["rig_centre"]), "--fovy", str(LP["fovy"]),
            "--map", str(LP["map_size"]), "--near", T.text9(near), "--far", T.text9(far)]


def _heldout(ctx: Context, mesh: str) -> Tuple[List[Dict[str, str]], np.ndarray, np.ndarray]:
    """(light rows, xyz (V, 3), direction ids (V,)) of idea 109's recorded held-out light poses of one mesh."""
    rows = _read_rows(fc.REPO / ctx.out["meshes"][mesh]["heldout_lights"])
    dirs = np.asarray([int(r["direction_id"]) for r in rows], np.int64)
    return rows, _xyz(rows), dirs


def _timed_draw(ctx: Context, mesh: str, folder: Path, arms: Sequence[Tuple[str, str]], repeats: int,
                warmup: int) -> Tuple[Dict[str, str], List[Dict[str, Any]], Path]:
    """One run of the tool's draw mode on the mesh's held-out light poses with the named arms. Checks the renderer, the
    header and the row count; returns (header, rows, output prefix)."""
    info = ctx.out["meshes"][mesh]
    problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
    if problem:
        raise Incomplete(f"{mesh}: {problem}")
    folder.mkdir(parents=True, exist_ok=True)
    prefix = folder / "run"
    held = fc.REPO / info["heldout_lights"]
    args = [TOOL, "--mode", "draw", *_pass_args(info, held), "--draws", str(int(DRAW["draws"])), "--warmup", str(int(warmup)),
            "--repeats", str(int(repeats)), "--order-seed", str(int(DRAW["order_seed"]))]
    for name, spec in arms:
        args += ["--arm", f"{name}={spec}"]
    args += ["--out", prefix]
    if CFG["allow_battery"]:
        args.append("--allow-battery")
    proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
    if proc.returncode == 3:
        raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
    shadow = Path(f"{prefix}_shadow.csv")
    if not shadow.is_file():
        raise fc.StepFailed(f"{mesh}: the tool wrote no {shadow.name} (exit {proc.returncode})")
    header, rows = T.read_shadow_csv(shadow)
    problem = Q109.renderer_problem(header.get("renderer", "unknown"), CFG["renderer_required"])
    if problem:
        raise Incomplete(f"BLOCKED: {mesh}: {problem}; the GPU must be the RTX 3080")
    problems = T.header_problems(header, order_seed=int(DRAW["order_seed"]), warmup=int(warmup), repeats=int(repeats),
                                 draws=int(DRAW["draws"]), allow_battery=bool(CFG["allow_battery"]))
    if problems:
        raise fc.StepFailed(f"{mesh}: shadow.csv header: " + "; ".join(problems))
    if int(header["groups"]) != int(info["groups"]) or int(header["triangles"]) != int(info["triangles"]):
        raise fc.StepFailed(f"{mesh}: the tool read {header['groups']} groups and {header['triangles']} triangles, idea 109 "
                            f"recorded {info['groups']} and {info['triangles']}")
    if len(rows) != len(arms) * int(info["heldout_poses"]):
        raise fc.StepFailed(f"{mesh}: shadow.csv has {len(rows)} rows, expected {len(arms)} arms x {info['heldout_poses']} poses")
    return header, rows, prefix


def _costs(rows: Sequence[Dict[str, Any]], arm: str, n_poses: int) -> Dict[str, np.ndarray]:
    """The three measured parts of one arm per pose (ns per frame) and their sum, the frame cost."""
    gpu = T.arm_series(rows, arm, n_poses, "gpu_ns_median")
    pick = T.arm_series(rows, arm, n_poses, "pick_ns_median")
    submit = T.arm_series(rows, arm, n_poses, "submit_ns_median")
    return {"gpu": gpu, "pick": pick, "submit": submit, "frame": T.frame_cost(gpu, pick, submit, arm)}


def _dir_sums(values: np.ndarray, dirs: np.ndarray, n_dirs: int) -> np.ndarray:
    """Per light direction, the sum over its light poses (one per shell) of a per-pose value."""
    return np.bincount(dirs, weights=values, minlength=n_dirs).astype(np.float64)


def _tiers(ctx: Context) -> Dict[str, List[str]]:
    names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
    by = {t: [m for m in ctx.out["order"] if ctx.out["meshes"][m]["tier"] == t] for t in names}
    return {t: ms for t, ms in by.items() if ms}


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 109's finished run of the same mode, read: every pinned file checked, then its recorded meshes, groups,
    held-out light poses and held-out labels taken as they are. Nothing of idea 109 is run."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root']}/state.json"
        _pin_check({**CFG["pins"], **F96.CFG["pins"], **F95.CFG["pins"], state_rel: run["state_sha256"], **run["file_pins"]})
        lp109 = json.loads((fc.REPO / CFG["idea109_config"]).read_text(encoding="utf-8"))["light_poses"]
        differ = [k for k in SHARED_LIGHT_KEYS if lp109[k] != LP[k]]
        if differ:
            raise fc.StepFailed(f"configs/shadow_table.json light_poses differ from idea 109's in {differ}")
        if int(LP["heldout_seed"]) in _seeds(ctx):
            raise fc.StepFailed("a training seed equals the held-out seed")
        st = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("source", "tree", "poses", "labels") if s not in st]
        if missing:
            raise Incomplete(f"idea 109's {ctx.mode} run lacks the stages {missing}")
        src = st["source"]["outputs"]
        order = [m for m in src["order"] if m in ctx.p["mesh_names"]]
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 109 has {sorted(src['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        root = Path(run["root"])
        meshes: Dict[str, Any] = {}
        expected_pins = set()
        for m in order:
            e, g = src["meshes"][m], st["tree"]["outputs"]["groups"][m]
            files = {"group_of": (root / g["group_of"]).as_posix(), "boxes": (root / g["boxes"]).as_posix(),
                     "heldout_lights": (root / st["poses"]["outputs"]["poses"][m]["lights"]["heldout"]).as_posix(),
                     "heldout_visible": (root / st["labels"]["outputs"]["labels"][m]["heldout"]).as_posix()}
            expected_pins |= set(files.values())
            obj = [a for a in e["mesh_args"] if str(a).lower().endswith(".obj")]
            if not obj or not Path(obj[0]).is_file():
                raise Incomplete(f"{m}: idea 109's mesh {obj[0] if obj else e['mesh_args']} is missing")
            held = int(st["poses"]["outputs"]["poses"][m]["counts"]["heldout"])
            if held != int(LP["directions_heldout"]) * len(LP["shells"]):
                raise fc.StepFailed(f"{m}: idea 109 recorded {held} held-out poses, expected "
                                    f"{LP['directions_heldout']} directions x {len(LP['shells'])} shells")
            meshes[m] = {"triangles": int(e["triangles"]), "tier": e["tier"],
                         "rig_centre": [float(v) for v in e["rig_centre"]], "mesh_args": [str(a) for a in e["mesh_args"]],
                         "groups": int(g["groups"]), "radius": float(g["radius"]), "heldout_poses": held, **files}
        if set(run["file_pins"]) != expected_pins:
            raise fc.StepFailed("configs/shadow_table.json file_pins do not name the files idea 109's state records: "
                                f"{sorted(expected_pins ^ set(run['file_pins']))[:4]}")
        print(f"  idea 109's {ctx.mode} run read: {len(order)} mesh(es), {sum(v['groups'] for v in meshes.values())} groups, "
              f"{LP['directions_heldout']} held-out directions x {len(LP['shells'])} shells each")
        return {"meshes": meshes, "order": order}
    return Stage("source", guarded(fn), "the pins, then idea 109's recorded meshes, groups, held-out poses and labels, read")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with "
                             "playground/146_shadow_caster_table_frustum/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/shadow_table.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "idea 146's tool at its pin, then its --self-check")


def room_stage() -> Stage:
    """The pre-check, before every long stage. Per mesh: the oracle (idea 109's held-out labels AND the light frustum:
    exactly the groups that own a shadow texel) and the light-frustum arm are timed with a few rounds, each with its whole
    frame cost. Per tier: room = 1 - pooled (oracle frame cost / frustum frame cost). A full run with under room_min of
    room in any tier ends INCOMPLETE here: no table can beat the frustum by more than the oracle does. The baseline guard
    of idea 109 (the frustum must cull on each shell) is read on the tool's own frustum mask; a quick run only prints
    both findings (its 29-group mesh is not a tier)."""
    def fn(ctx: Context):
        n_dirs = int(LP["directions_heldout"])
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        record: Dict[str, Any] = {}
        guard_problems: List[str] = []
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            rows_l, xyz, dirs = _heldout(ctx, mesh)
            n_poses, n_groups = len(rows_l), int(info["groups"])
            near, far = _near_far(info)
            lo, hi = _boxes(info)
            visible = _mask_of(fc.REPO / info["heldout_visible"], n_poses, n_groups)
            frustum_np = Q109.frustum_keep_mask(xyz, info["rig_centre"], float(LP["fovy"]), near, far, lo, hi).astype(bool)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            oracle_path = folder / "oracle_keep.bin"
            T.final_keep(visible, frustum_np).astype(np.uint8).tofile(oracle_path)
            _, rows, prefix = _timed_draw(ctx, mesh, folder, [("full", "full"), ("full_b", "full_b"), ("frustum", "frustum"),
                                                             ("oracle", f"mask:{oracle_path}")],
                                          int(ctx.p["room_repeats"]), int(DRAW["room_warmup"]))
            frustum_path = Path(f"{prefix}_keep_frustum.bin")
            frustum_tool = _mask_of(frustum_path, n_poses, n_groups)
            agree = float(np.mean(frustum_tool == frustum_np))
            if agree < float(CFG["frustum_agreement_min"]):
                raise fc.StepFailed(f"{mesh}: the tool's light frustum agrees with idea 109's numpy frustum on only "
                                    f"{100.0 * agree:.3f} % of the entries")
            shells = np.asarray([float(r["shell"]) for r in rows_l])
            by_shell: Dict[str, float] = {}
            for sh in sorted(set(shells.tolist())):
                sel = shells == sh
                by_shell[f"{sh:g}"] = float(frustum_tool[sel].mean())
                guard_problems += [f"{mesh}, shell {sh:g}: {r}" for r in
                                   Q109.baseline_reasons(frustum_tool[sel], max_keep=Q109.shell_keep_limit(sh, GUARD_LOOSENED))]
            cost = {a: _costs(rows, a, n_poses) for a in T.ROOM_ARMS}
            sums[mesh] = {a: _dir_sums(cost[a]["frame"], dirs, n_dirs) for a in T.ROOM_ARMS}
            record[mesh] = {"tier": info["tier"], "oracle_keep": _rel(ctx, oracle_path), "frustum_keep": _rel(ctx, frustum_path),
                            "frustum_numpy_agreement": agree, "frustum_kept_share": float(frustum_tool.mean()),
                            "frustum_kept_share_by_shell": by_shell, "oracle_kept_share": float(visible.mean()),
                            "visible_outside_frustum_share": T.hidden_share(frustum_tool, visible),
                            "mean_ns": {a: {k: float(np.mean(v)) for k, v in cost[a].items()} for a in T.ROOM_ARMS},
                            "oracle_over_frustum": float(sums[mesh]["oracle"].sum() / sums[mesh]["frustum"].sum())}
            print(f"  {mesh}: frustum keeps {100.0 * frustum_tool.mean():.1f} % of groups, the oracle "
                  f"{100.0 * visible.mean():.1f} %; frame cost frustum {_us(record[mesh]['mean_ns']['frustum']['frame'])} us "
                  f"(decision {_us(record[mesh]['mean_ns']['frustum']['pick'])} us), oracle "
                  f"{_us(record[mesh]['mean_ns']['oracle']['frame'])} us")
        draws = K.split_bootstrap_draws(n_dirs, BAR.CI_RESAMPLES, BAR.CI_SEED)
        rooms: Dict[str, float] = {}
        tiers: Dict[str, Any] = {}
        for tier, meshes in _tiers(ctx).items():
            pooled = P.pooled_median_ci({m: [sums[m]["oracle"]] for m in meshes}, {m: sums[m]["frustum"] for m in meshes},
                                        draws, BAR.CI_LEVEL)
            rooms[tier] = T.room_share(pooled["median"])
            tiers[tier] = {"meshes": meshes, "oracle_over_frustum": pooled, "room": rooms[tier]}
            ctx.metrics[f"room_{tier}"] = round(rooms[tier], 9)
            print(f"  {tier}: room {100.0 * rooms[tier]:.2f} % (oracle / frustum {_f(pooled['median'])}, CI "
                  f"{_f(pooled['ci_lower'])} to {_f(pooled['ci_upper'])})")
        problems = T.room_problems(rooms, float(CFG["room_min"]))
        out = {"tiers": tiers, "per_mesh": record, "room_min": float(CFG["room_min"]), "room_problems": problems,
               "baseline_guard_problems": guard_problems}
        path = ctx.stage_dir / "room.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        if problems or guard_problems:
            text = "; ".join(problems + guard_problems)
            if ctx.mode == "full":
                raise Incomplete("BLOCKED at the room pre-check: " + text)
            print(f"  quick run, reported only (never a verdict): {text}")
        return {"room": _rel(ctx, path), "room_meshes": record}
    return Stage("room", guarded(fn), "PRE-CHECK: oracle vs light frustum in frame cost; under 2 % of room in a tier, or a "
                                      "frustum that does not cull, ends a full run INCOMPLETE before the long stages")


def poses_stage() -> Stage:
    def fn(ctx: Context):
        poses: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            poses[mesh] = {}
            for s in _seeds(ctx):
                rows = Q109.split_light_poses(info["rig_centre"], float(info["radius"]), LP["shells"],
                                              int(ctx.p["directions_train"]), int(s), "train")
                path = folder / f"train_seed{s}_lights.csv"
                _write_csv(path, rows, LIGHT_COLUMNS)
                poses[mesh][str(s)] = {"lights": _rel(ctx, path), "count": len(rows)}
        first = poses[ctx.out["order"][0]]
        print(f"  {len(poses)} mesh(es) x {len(_seeds(ctx))} seed(s): {next(iter(first.values()))['count']} training light "
              "poses each")
        return {"train_poses": poses}
    return Stage("poses", guarded(fn), "per mesh and seed: the training light poses (idea 109's split_light_poses), as CSV")


def labels_stage() -> Stage:
    """The tool's --mode labels (idea 109's definition: a depth prepass, then one samples-passed query per group). First on
    the held-out poses, where the result must agree with idea 109's recorded labels (the proof that this tool labels as
    idea 109's did); then on each seed's training poses. Each file is checked for its size: poses x groups bytes."""
    def fn(ctx: Context):
        labels: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            n_groups = int(info["groups"])
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)

            def run_labels(lights: Path, name: str, count: int) -> Path:
                prefix = folder / name
                fc.run([TOOL, "--mode", "labels", *_pass_args(info, lights), "--out", prefix], log=folder / f"{name}.log")
                visible = Path(f"{prefix}_visible.bin")
                if not visible.is_file() or visible.stat().st_size != count * n_groups:
                    raise fc.StepFailed(f"{mesh}: {visible.name} is missing or is not {count} poses x {n_groups} groups")
                return visible

            held_n = int(info["heldout_poses"])
            mine = run_labels(fc.REPO / info["heldout_lights"], "heldout_check", held_n)
            recorded = _mask_of(fc.REPO / info["heldout_visible"], held_n, n_groups)
            agree = float(np.mean(_mask_of(mine, held_n, n_groups) == recorded))
            if agree < float(CFG["label_agreement_min"]):
                raise fc.StepFailed(f"{mesh}: this tool's held-out labels agree with idea 109's on only "
                                    f"{100.0 * agree:.3f} % of the entries; the label definition or the mesh differs")
            entry: Dict[str, Any] = {"heldout_agreement_with_109": agree, "train": {}}
            for s in _seeds(ctx):
                rec = ctx.out["train_poses"][mesh][str(s)]
                path = run_labels(ctx.root / rec["lights"], f"train_seed{s}", int(rec["count"]))
                entry["train"][str(s)] = _rel(ctx, path)
            labels[mesh] = entry
            print(f"  {mesh}: held-out labels agree with idea 109's on {100.0 * agree:.3f} % of the entries; "
                  f"{len(_seeds(ctx))} training label file(s) written")
        return {"labels": labels}
    return Stage("labels", guarded(fn), "per mesh: the tool's labels on the held-out poses (checked against idea 109's) and "
                                        "on each seed's training poses")


def table_stage() -> Stage:
    """Per mesh and seed: the cell of every training and held-out pose from the TOOL (--mode cells: the function the draw's
    lookup runs), the table (per cell with at least min_poses_per_cell training poses, the union of the groups visible
    from them), its file, and its expected answer on the held-out poses: the cell's groups AND the tool's light-frustum
    mask (a miss keeps the frustum's groups). Reported: the hit rate, the kept shares, the holes. A table that decides
    nothing ends a full run INCOMPLETE. The first seed also gets the one-cell table (the constant ablation)."""
    def fn(ctx: Context):
        edges = [float(v) for v in TAB["shell_edges"]]
        dir_bins = int(ctx.p["dir_bins"])
        n_cells = T.cell_count(edges, dir_bins)
        tables: Dict[str, Any] = {}
        provenance: List[Dict[str, Any]] = []
        blocked: List[str] = []
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            n_groups, held_n = int(info["groups"]), int(info["heldout_poses"])
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            geometry = ["--rig", ",".join(T.text9(v) for v in info["rig_centre"]), "--radius", T.text9(info["radius"]),
                        "--dir-bins", str(dir_bins), "--shell-edges", ",".join(T.text9(v) for v in edges)]

            def cells_of(lights: Path, name: str, count: int) -> np.ndarray:
                path = folder / f"{name}_cells.bin"
                fc.run([TOOL, "--mode", "cells", "--lights", lights, *geometry, "--out", path], log=folder / f"{name}_cells.log")
                cells = np.fromfile(path, np.int32)
                if cells.size != count:
                    raise fc.StepFailed(f"{mesh}: {path.name} holds {cells.size} cells, expected {count}")
                mirror = T.cell_of(_xyz(_read_rows(lights)), [T.f32_of_text(v) for v in info["rig_centre"]],
                                   T.f32_of_text(info["radius"]), edges, dir_bins)
                if np.mean(mirror != cells) > 0.001:
                    raise fc.StepFailed(f"{mesh}: the numpy cell rule differs from the tool's on "
                                        f"{int(np.count_nonzero(mirror != cells))} of {count} poses ({name})")
                return cells

            held_lights = fc.REPO / info["heldout_lights"]
            held_cells = cells_of(held_lights, "heldout", held_n)
            visible_held = _mask_of(fc.REPO / info["heldout_visible"], held_n, n_groups)
            frustum = _mask_of(ctx.root / ctx.out["room_meshes"][mesh]["frustum_keep"], held_n, n_groups)
            tables[mesh] = {"heldout_cells": _rel(ctx, folder / "heldout_cells.bin"), "seeds": {}}
            for i, s in enumerate(_seeds(ctx)):
                rec = ctx.out["train_poses"][mesh][str(s)]
                count = int(rec["count"])
                train_cells = cells_of(ctx.root / rec["lights"], f"train_seed{s}", count)
                visible = _mask_of(ctx.root / ctx.out["labels"][mesh]["train"][str(s)], count, n_groups)
                poses, offsets, indices = T.build_table(visible, train_cells, n_cells, int(TAB["min_poses_per_cell"]))
                path = folder / f"table_seed{s}.bin"
                T.write_table(path, n_groups, dir_bins, info["rig_centre"], info["radius"], edges, poses, offsets, indices)
                back = T.read_table(path)
                if back["groups"] != n_groups or not np.array_equal(back["indices"], indices):
                    raise fc.StepFailed(f"{mesh} seed {s}: the table file does not read back as written")
                answer, hit = T.table_rows(n_groups, poses, offsets, indices, held_cells)
                expected = T.final_keep(answer, frustum)
                expected_path = folder / f"expected_keep_seed{s}.bin"
                expected.astype(np.uint8).tofile(expected_path)
                reasons = T.table_reasons(expected, frustum, hit)
                blocked += [f"{mesh} seed {s}: {r}" for r in reasons]
                filled = poses > 0
                sha = fc.sha256_file(path)
                entry: Dict[str, Any] = {
                    "table": _rel(ctx, path), "sha256": sha, "bytes": int(path.stat().st_size),
                    "expected_keep": _rel(ctx, expected_path), "train_poses": count,
                    "train_poses_outside_table": int(np.count_nonzero(train_cells < 0)),
                    "cells": int(n_cells), "filled_cells": int(np.count_nonzero(filled)),
                    "poses_per_filled_cell_min": int(poses[filled].min()) if filled.any() else 0,
                    "poses_per_filled_cell_median": float(np.median(poses[filled])) if filled.any() else 0.0,
                    "groups_per_filled_cell_share": float(indices.size / max(1, int(np.count_nonzero(filled)) * n_groups)),
                    "hit_rate_heldout": T.hit_rate(hit),
                    "kept_share_heldout": float(expected.mean()), "frustum_kept_share_heldout": float(frustum.mean()),
                    "oracle_kept_share_heldout": float(visible_held.mean()),
                    "hole_share_heldout": T.hidden_share(expected, visible_held),
                    "hole_groups_per_pose": float(np.count_nonzero(visible_held & ~expected) / held_n)}
                provenance.append({"unit": f"{mesh}/seed{s}", "kind": "pose table (measured labels, no trained model)",
                                   "predictions": _rel(ctx, expected_path), "model": _rel(ctx, path), "model_sha256": sha})
                if i == 0:
                    c_poses, c_offsets, c_indices = T.one_cell_table(visible)
                    const_path = folder / "const_table.bin"
                    T.write_table(const_path, n_groups, 1, info["rig_centre"], info["radius"], [edges[0], edges[-1]],
                                  c_poses, c_offsets, c_indices)
                    c_answer, _ = T.table_rows(n_groups, c_poses, c_offsets, c_indices, np.where(held_cells >= 0, 0, -1))
                    c_keep = T.final_keep(c_answer, frustum)
                    tables[mesh]["const"] = {"table": _rel(ctx, const_path), "seed": int(s),
                                             "kept_share_heldout": float(c_keep.mean()),
                                             "hole_share_heldout": T.hidden_share(c_keep, visible_held)}
                tables[mesh]["seeds"][str(s)] = entry
                print(f"  {mesh} seed {s}: {entry['filled_cells']}/{n_cells} cells filled, held-out hit rate "
                      f"{100.0 * entry['hit_rate_heldout']:.1f} %, kept {100.0 * entry['kept_share_heldout']:.1f} % of groups "
                      f"(frustum {100.0 * entry['frustum_kept_share_heldout']:.1f} %, oracle "
                      f"{100.0 * entry['oracle_kept_share_heldout']:.1f} %), holes {100.0 * entry['hole_share_heldout']:.3f} % "
                      "(reported)")
        if blocked:
            if ctx.mode == "full":
                raise Incomplete("BLOCKED: a table decides nothing: " + "; ".join(blocked[:6]))
            print("  quick run, reported only (never a verdict): " + "; ".join(blocked[:6]))
        return {"tables": tables, "prediction_provenance": provenance}
    return Stage("table", guarded(fn), "per mesh and seed: the tool's cells, the table file, its expected held-out answer "
                                       "(table AND frustum), hit rate and holes; the one-cell ablation")


def draw_stage() -> Stage:
    """Per mesh: the timed draw of every arm on the held-out light poses. Afterwards the record of what was drawn is
    checked: the frustum arm drew the groups the room stage recorded, each table arm drew EXACTLY its expected answer
    (table AND frustum) and reported the tool's own cell and hit for every pose."""
    def fn(ctx: Context):
        drawn: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info, tab = ctx.out["meshes"][mesh], ctx.out["tables"][mesh]
            n_poses, n_groups = int(info["heldout_poses"]), int(info["groups"])
            seeds = _seeds(ctx)
            arms: List[Tuple[str, str]] = [("full", "full"), ("full_b", "full_b"), ("frustum", "frustum"),
                                           ("oracle", f"mask:{ctx.root / ctx.out['room_meshes'][mesh]['oracle_keep']}")]
            arms += [(T.table_arm(s), f"table:{ctx.root / tab['seeds'][str(s)]['table']}") for s in seeds]
            arms.append((T.CONST_ARM, f"table:{ctx.root / tab['const']['table']}"))
            if [a for a, _ in arms] != T.arm_names(seeds):
                raise fc.StepFailed("the draw arms are not shadow_table_core.arm_names")
            folder = ctx.stage_dir / mesh
            header, rows, prefix = _timed_draw(ctx, mesh, folder, arms, int(ctx.p["repeats"]), int(DRAW["warmup"]))
            frustum = _mask_of(Path(f"{prefix}_keep_frustum.bin"), n_poses, n_groups)
            if not np.array_equal(frustum, _mask_of(ctx.root / ctx.out["room_meshes"][mesh]["frustum_keep"], n_poses, n_groups)):
                raise fc.StepFailed(f"{mesh}: the frustum arm drew other groups than in the room stage")
            cells = np.fromfile(ctx.root / tab["heldout_cells"], np.int32)
            for s in seeds:
                arm = T.table_arm(s)
                kept = _mask_of(Path(f"{prefix}_keep_{arm}.bin"), n_poses, n_groups)
                expected = _mask_of(ctx.root / tab["seeds"][str(s)]["expected_keep"], n_poses, n_groups)
                if not np.array_equal(kept, expected):
                    raise fc.StepFailed(f"{mesh}: arm {arm} drew {int(np.count_nonzero(kept != expected))} group entries "
                                        "that are not (table AND frustum)")
                if (kept & ~frustum).any():
                    raise fc.StepFailed(f"{mesh}: arm {arm} drew a group outside the light frustum")
                tool_cells = T.arm_series(rows, arm, n_poses, "cell").astype(np.int64)
                tool_hit = T.arm_series(rows, arm, n_poses, "hit").astype(bool)
                if not np.array_equal(tool_cells, cells.astype(np.int64)):
                    raise fc.StepFailed(f"{mesh}: arm {arm} looked up other cells than the table stage recorded")
                if abs(float(tool_hit.mean()) - float(tab["seeds"][str(s)]["hit_rate_heldout"])) > 1e-12:
                    raise fc.StepFailed(f"{mesh}: arm {arm} hit rate {tool_hit.mean():.4f} is not the table stage's")
            drawn[mesh] = {"shadow": _rel(ctx, Path(f"{prefix}_shadow.csv")), "header": dict(header)}
            print(f"  {mesh}: {len(arms)} arms timed on {n_poses} light poses; every table arm drew exactly table AND frustum")
        return {"drawn": drawn}
    return Stage("draw", guarded(fn), "per mesh: the tool's timed draw on the held-out light poses; header, arms and the "
                                      "drawn groups checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = _seeds(ctx)
        order = list(ctx.out["order"])
        n_dirs = int(LP["directions_heldout"])
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        tabs = [T.table_arm(s) for s in seeds]
        arms = T.arm_names(seeds)
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        gpu_sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info, tab = ctx.out["meshes"][mesh], ctx.out["tables"][mesh]
            _, _, dirs = _heldout(ctx, mesh)
            n_poses = int(info["heldout_poses"])
            _, rows = T.read_shadow_csv(ctx.root / ctx.out["drawn"][mesh]["shadow"])
            cost = {a: _costs(rows, a, n_poses) for a in arms}
            sums[mesh] = {a: _dir_sums(cost[a]["frame"], dirs, n_dirs) for a in arms}
            gpu_sums[mesh] = {a: _dir_sums(cost[a]["gpu"], dirs, n_dirs) for a in arms}
            first = tab["seeds"][str(seeds[0])]
            per_mesh[mesh] = {
                "tier": info["tier"], "triangles": info["triangles"], "groups": info["groups"],
                "mean_ns": {a: {k: float(np.mean(v)) for k, v in cost[a].items()} for a in arms},
                "pick_ns_p95_mean": {a: float(np.mean(T.arm_series(rows, a, n_poses, "pick_ns_p95"))) for a in arms},
                "ranges_mean": {a: float(np.mean(T.arm_series(rows, a, n_poses, "ranges"))) for a in arms},
                "worst_seed_ratio": max(float(sums[mesh][a].sum() / sums[mesh]["frustum"].sum()) for a in tabs),
                "frustum_kept_share": first["frustum_kept_share_heldout"],
                "oracle_kept_share": first["oracle_kept_share_heldout"],
                "table_kept_share": {str(s): tab["seeds"][str(s)]["kept_share_heldout"] for s in seeds},
                "hit_rate": {str(s): tab["seeds"][str(s)]["hit_rate_heldout"] for s in seeds},
                "hole_share": {str(s): tab["seeds"][str(s)]["hole_share_heldout"] for s in seeds},
                "hole_groups_per_pose": {str(s): tab["seeds"][str(s)]["hole_groups_per_pose"] for s in seeds},
                "table_bytes": {str(s): tab["seeds"][str(s)]["bytes"] for s in seeds}}
        draws = K.split_bootstrap_draws(n_dirs, BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(source: Dict[str, Dict[str, np.ndarray]], num_arms: List[str], den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [source[m][a] for a in num_arms] for m in meshes},
                                      {m: source[m][den_arm] for m in meshes}, draws, level)

        units: Dict[str, Any] = {}
        for unit, meshes in _tiers(ctx).items():
            control = P.pooled_control({m: sums[m]["full_b"] for m in meshes}, {m: sums[m]["full"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(sums, tabs, "frustum", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate,
                           "reported": {"oracle_vs_frustum": pooled(sums, ["oracle"], "frustum", meshes),
                                        "const_vs_frustum": pooled(sums, [T.CONST_ARM], "frustum", meshes),
                                        "table_vs_full": pooled(sums, tabs, "full", meshes),
                                        "frustum_vs_full": pooled(sums, ["frustum"], "full", meshes),
                                        "table_vs_frustum_gpu_only": pooled(gpu_sums, tabs, "frustum", meshes)}}
            ctx.metrics[f"median_ratio_vs_frustum_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_frustum_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, table / frustum frame cost {_f(gate['median'])} "
                  f"({T.pct_faster(gate['median'])}, CI upper {_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} "
                  f"half-width {100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the pooled worst-seed table / frustum frame-cost "
                                       "ratio and its joint CI; reported figures")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        room = json.loads((ctx.root / ctx.out["room"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        seeds = [str(s) for s in _seeds(ctx)]
        first_arm = T.table_arm(seeds[0])
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_frustum": u["gate"]["median"],
                         "ci_upper_vs_frustum": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Seeds of this run (each draws the training light poses of one table): {', '.join(seeds)}. Training "
                 f"light poses per seed: {ctx.p['directions_train']} directions x {len(LP['shells'])} shells; table: "
                 f"{ctx.p['dir_bins']} x {ctx.p['dir_bins']} direction bins x {len(TAB['shell_edges']) - 1} shell bins, at "
                 f"least {TAB['min_poses_per_cell']} poses per filled cell; miss path: the light frustum alone.", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | table / frustum frame cost (pooled, worst seed) | in plain words | CI lower | CI upper | "
                 "A/A | A/A half-width | gate |", "|---|---:|---:|---|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | table {T.pct_faster(g['median'])} | "
                         f"{_f(g['ci_lower'])} | {_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared light direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Order seed {DRAW['order_seed']}, "
                  f"{DRAW['draws']} frames per timed slot. Frame cost = GPU pass + CPU decision + CPU hand-off, per frame.",
                  "", "## Room pre-check (timed before the long stages, reported)", "",
                  "| tier | room: oracle cheaper than the frustum by | oracle / frustum |", "|---|---:|---:|"]
        for tier, t in room["tiers"].items():
            lines.append(f"| {tier} | {100.0 * t['room']:.2f} % | {_f(t['oracle_over_frustum']['median'])} |")
        lines += ["", "## Per tier, reported with the gate (never gated)", "",
                  "| tier | oracle vs frustum | one-cell table vs frustum | table vs frustum, GPU pass only | table vs whole "
                  "mesh | frustum vs whole mesh |", "|---|---|---|---|---|---|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {T.pct_faster(r['oracle_vs_frustum']['median'])} | "
                         f"{T.pct_faster(r['const_vs_frustum']['median'])} | "
                         f"{T.pct_faster(r['table_vs_frustum_gpu_only']['median'])} | "
                         f"{T.pct_faster(r['table_vs_full']['median'])} | {T.pct_faster(r['frustum_vs_full']['median'])} |")
        lines += ["", "## Per mesh: the frame cost split, microseconds per frame (mean over the held-out poses)", "",
                  f"| mesh | groups | frustum: GPU + decision + hand-off = frame | table (seed {seeds[0]}): GPU + decision + "
                  "hand-off = frame | table decision p95 | oracle frame | worst-seed ratio |",
                  "|---|---:|---|---|---:|---:|---:|"]
        for m, s in per_mesh.items():
            fr, tb = s["mean_ns"]["frustum"], s["mean_ns"][first_arm]
            lines.append(f"| {m} | {s['groups']} | {_us(fr['gpu'])} + {_us(fr['pick'])} + {_us(fr['submit'])} = {_us(fr['frame'])} "
                         f"| {_us(tb['gpu'])} + {_us(tb['pick'])} + {_us(tb['submit'])} = {_us(tb['frame'])} | "
                         f"{_us(s['pick_ns_p95_mean'][first_arm])} | {_us(s['mean_ns']['oracle']['frame'])} | "
                         f"{_f(s['worst_seed_ratio'])} |")
        lines += ["", "## Per mesh: what the table keeps (reported, never gated; per seed)", "",
                  "| mesh | frustum keeps | oracle keeps | table keeps | held-out hit rate | holes: share of visible groups "
                  "dropped | holes: groups per pose | table bytes |", "|---|---:|---:|---|---|---|---|---|"]
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {100.0 * s['frustum_kept_share']:.1f} % | {100.0 * s['oracle_kept_share']:.1f} % | "
                         + ", ".join(f"{100.0 * s['table_kept_share'][x]:.1f} %" for x in seeds) + " | "
                         + ", ".join(f"{100.0 * s['hit_rate'][x]:.1f} %" for x in seeds) + " | "
                         + ", ".join(f"{100.0 * s['hole_share'][x]:.3f} %" for x in seeds) + " | "
                         + ", ".join(f"{s['hole_groups_per_pose'][x]:.2f}" for x in seeds) + " | "
                         + ", ".join(str(s["table_bytes"][x]) for x in seeds) + " |")
        lines += ["", "## What this does not say", "",
                  "- The light poses are synthetic (idea 109's split_light_poses) on two distance shells; the table covers "
                  "those shells only. A light elsewhere is a miss and costs what the light frustum costs.",
                  "- Holes are reported, not gated (owner): a hole is a light-visible group the table drops, so a shadow "
                  "would be missing there. Read the holes columns beside any PASS.",
                  "- The decision of both arms is a flat loop over group boxes; an engine with a box hierarchy over the "
                  "groups would make the frustum decision cheaper than measured here.",
                  "- Each timed slot repeats one light pose 64 times, hot caches; a light that jumps between cells every "
                  "frame would pay more for the lookup than measured.",
                  "- The pass is timed alone: one light, the same buffer bound, no other GL state between passes.",
                  f"- Quick runs use idea 109's quick pair, one seed and {DRAW['quick_repeats']} timed rounds, and are never "
                  "a verdict.", ""]
        unearned: List[str] = []
        for unit, u in units.items():
            const = u["reported"]["const_vs_frustum"]["median"]
            if np.isfinite(const) and const <= u["gate"]["median"]:
                unearned.append(f"{unit}: the one-cell table ({const:.4f}) is at least as fast as the pose table "
                                f"({u['gate']['median']:.4f})")
        lines += ["## Unearned check", ""]
        lines += [f"- {u}" for u in unearned] if unearned else ["- none: the one-cell table is slower than the pose table "
                                                               "in every tier"]
        lines.append("")
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:10]))
        note = DECLARED if not unearned else DECLARED + ". UNEARNED PASS, recorded with the verdict kept: " + "; ".join(unearned)
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


def _pinned_files() -> List[str]:
    out = [*CFG["pins"], CFG["tool"]]
    for run in CFG["source_runs"].values():
        out += [f"{run['root']}/state.json", *run["file_pins"]]
    return out


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                                           for rel in _pinned_files()}),
    # Full: idea 96's 9 merged meshes, three seeds (three tables per mesh), 20 timed rounds of 64 frames per slot.
    full=dict(mesh_names=Z.group_names(), expected_units=T.UNITS_EXPECTED, seeds=list(CFG["seeds"]),
              repeats=int(DRAW["repeats"]), room_repeats=int(DRAW["room_repeats"]),
              directions_train=int(LP["directions_train"]), dir_bins=int(TAB["dir_bins"])),
    # Quick: idea 109's quick pair, one seed, a small table, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), expected_units=1, seeds=list(CFG["quick_seeds"]),
               repeats=int(DRAW["quick_repeats"]), room_repeats=int(DRAW["quick_room_repeats"]),
               directions_train=int(LP["quick_directions_train"]), dir_bins=int(TAB["quick_dir_bins"])),
)

STAGES = [source_stage(), tool_stage(), room_stage(), poses_stage(), labels_stage(), table_stage(), draw_stage(),
          score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
