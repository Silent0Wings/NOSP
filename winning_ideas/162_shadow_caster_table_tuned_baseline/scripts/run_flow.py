"""
Idea 162 - idea 146's pose table against a TUNED flat light-frustum test (structure-of-arrays, plane-outer, AVX2) and the
whole-mesh draw. Per size tier, on idea 96's 9 merged meshes and idea 109's held-out light poses, the same as idea 146.
Plan: .ignore/implementation/plan_shadow_caster_table_tuned_baseline.md.

Why this variant (audit 2026-11-18, .ignore/audit/audit_146_baseline_2026-11-18.md): idea 146's flat loop is scalar,
branchy and array-of-structures, about 5.4 ns per box; a tuned loop looked 2 to 3 times faster in an indicative test. The
table arm here uses the SAME tuned test on its listed groups, so both sides get the tuned code.

How the reuse works. Idea 109's recorded run is READ (state.json, each mesh's group map, boxes, held-out light poses and
held-out labels, all pinned by sha256), never re-run. Idea 146's training labels and training poses are READ (read only,
pinned by sha256, checked against this flow's poses); the held-out labels are re-made by this tool. Idea 96's flow is
loaded by path for the shared statistics (pooled_core, the bootstrap draws, the CI constants, the size tiers, the GPU core).

    source      the pins, then idea 109's recorded meshes, groups, held-out light poses and held-out labels, read
    tool        this idea's tool at its pin, then --self-check (the tuned AVX2 kernel against its scalar twin), then the box
                tree against the flat loop on every held-out pose (--mode trees, untimed)
    room        PRE-CHECK, before the long stages: idea 109's baseline guard with the margins printed; then the frame cost
                of the exact visible groups (the oracle) against the tuned flat frustum; under 2 % of room in a tier ends INCOMPLETE
    estimate    full run: the draw time scaled from the quick run's timed loops (the labels are reused, 0 min here)
    poses       per mesh and seed: the training light poses (idea 109's split_light_poses), checked against idea 146's
    labels      per mesh: the held-out check of this tool against idea 109's labels; the training labels read from idea 146
    table       per mesh and seed: the tool's cell of every pose, the table, its expected held-out answer (the cell's groups
                AND the tuned frustum), hit rate and holes
    draw        per mesh: the tool's timed draw of the arms full, frustum_tuned, frustum_tuned_b (the A/A pair), frustum (idea
                146's scalar loop), frustum_tree, oracle, and the table arms; the drawn groups are checked
    score       per tier: the pooled A/A control, the pooled worst-seed table / tuned flat and table / whole-mesh ratios
    summary     the gate (GateSpec, one row per tier, four criteria) and gate_summary.md
"""
from __future__ import annotations

import csv
import importlib.util
import json
import re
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
Q109 = _load("idea109_core_for162", CFG["idea109_core"])  # frustum_keep_mask, split_light_poses, the baseline guard
guarded = F95.guarded

GATE, DECLARED, GATE_SPEC = T.GATE, T.DECLARED, T.GATE_SPEC
TREE_ARM = T.TREE_ARM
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


def _repo_path(path: Path) -> str:
    """The path relative to the repository when it lies inside it, else absolute (fc.REPO / x works for both)."""
    try:
        return Path(path).relative_to(fc.REPO).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _quick_subset(ctx: Context, mesh: str, info: Dict[str, Any]) -> Dict[str, Any]:
    """Quick mode: the first heldout_dirs directions of each shell of idea 109's held-out poses, with their visible labels.
    Idea 109 writes its poses shell by shell, so the rows are chosen by direction id; the kept rows keep their text and get
    new pose ids 0, 1, ... The subset is written into this stage's folder; the full run's files are only read."""
    keep = int(ctx.p["heldout_dirs"])
    lines = (fc.REPO / info["heldout_lights"]).read_text(encoding="utf-8").splitlines()
    header, body = lines[0], lines[1:]
    chosen = [i for i, text in enumerate(body) if int(text.split(",")[3]) < keep]
    if len(chosen) != keep * len(LP["shells"]):
        raise fc.StepFailed(f"{mesh}: {len(chosen)} held-out poses below direction {keep}, expected {keep} x "
                            f"{len(LP['shells'])} shells")
    visible = _mask_of(fc.REPO / info["heldout_visible"], len(body), int(info["groups"]))
    folder = ctx.stage_dir / mesh
    folder.mkdir(parents=True, exist_ok=True)
    lights = folder / "heldout_lights_quick.csv"
    kept = [header] + [str(new) + body[i][body[i].index(",") :] for new, i in enumerate(chosen)]
    lights.write_text("\n".join(kept) + "\n", encoding="utf-8")
    seen = folder / "heldout_visible_quick.bin"
    seen.write_bytes(visible[chosen].astype(np.uint8).tobytes())
    # repo-relative, like the full run's paths (every consumer joins them with fc.REPO); absolute only outside the repo
    return {**info, "heldout_lights": _repo_path(lights), "heldout_visible": _repo_path(seen), "heldout_poses": len(chosen),
            "heldout_lights_full": info["heldout_lights"], "heldout_visible_full": info["heldout_visible"]}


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


def _loop_fields(stdout: str, mode: str) -> Dict[str, float]:
    """The tool's timed-loop line `<mode> loop_seconds=S key=value ...` (printed by its labels and draw modes)."""
    m = re.search(rf"{mode} loop_seconds=(\S+)(.*)", stdout)
    if not m:
        raise fc.StepFailed(f"the tool printed no {mode} loop_seconds line")
    fields = {"loop_seconds": float(m.group(1))}
    fields.update({k: float(v) for k, v in re.findall(r"(\w+)=(\S+)", m.group(2))})
    return fields


def _tree_agreement(stdout: str) -> Tuple[int, int]:
    """(poses where the box tree kept the flat loop's ranges, poses where it did not), from the tool's trees or draw output."""
    m = re.search(r"equals the flat loop on (\d+) poses, differs on (\d+)", stdout)
    if not m:
        raise fc.StepFailed("the tool printed no box-tree agreement line")
    return int(m.group(1)), int(m.group(2))


def _run_tool(cmd: Sequence[Any], **kw: Any) -> Any:
    """fc.run for this idea's tool. A failing command raises with the last lines of its own output (stderr included), so the
    verdict's detail names the tool's error instead of only its exit code."""
    log = kw.get("log")
    try:
        return fc.run(cmd, **kw)
    except fc.StepFailed as exc:
        tail = ""
        if log is not None and Path(log).is_file():
            lines = Path(log).read_text(encoding="utf-8", errors="replace").strip().splitlines()
            tail = "\n".join(lines[-12:])
        raise fc.StepFailed(str(exc) + "\ntool output (last lines):\n" + tail) from exc


def _timed_draw(ctx: Context, mesh: str, folder: Path, arms: Sequence[Tuple[str, str]], repeats: int,
                warmup: int) -> Tuple[Dict[str, str], List[Dict[str, Any]], Path, Dict[str, float]]:
    """One run of the tool's draw mode on the mesh's held-out light poses with the named arms. Checks the renderer, the
    header, the row count and the box tree's agreement with the flat loop on every pose; returns (header, rows, output
    prefix, timing: the tool's timed loop in seconds and the number of timed slots it ran)."""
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
    proc = _run_tool(args, log=folder / "tool.log", ok_codes=(0, 3))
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
    agreed, differ = _tree_agreement(proc.stdout)
    if differ or agreed != int(info["heldout_poses"]):
        raise fc.StepFailed(f"{mesh}: the box tree kept other ranges than the flat loop on {differ} pose(s)")
    timing = _loop_fields(proc.stdout, "draw")
    timing["slots"] = float(int(info["heldout_poses"]) * len(arms) * (int(warmup) + int(repeats)))
    return header, rows, prefix, timing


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
        # both modes read idea 109's full run; quick mode keeps only quick_mesh of it and a subset of its held-out poses
        run = CFG["source_runs"]["full"]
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
        if ctx.mode == "full" and set(run["file_pins"]) != expected_pins:
            raise fc.StepFailed("configs/shadow_table.json file_pins do not name the files idea 109's state records: "
                                f"{sorted(expected_pins ^ set(run['file_pins']))[:4]}")
        if not expected_pins <= set(run["file_pins"]):
            raise fc.StepFailed("configs/shadow_table.json file_pins miss a file of idea 109's run that this run reads")
        if ctx.mode == "quick":
            meshes = {m: _quick_subset(ctx, m, meshes[m]) for m in order}
        print(f"  idea 109's {ctx.mode} run read: {len(order)} mesh(es) {order}, "
              f"{sum(v['groups'] for v in meshes.values())} groups, {int(ctx.p['heldout_dirs'])} held-out directions x "
              f"{len(LP['shells'])} shells, {sum(v['heldout_poses'] for v in meshes.values())} held-out poses in all")
        return {"meshes": meshes, "order": order}
    return Stage("source", guarded(fn), "the pins, then idea 109's recorded meshes, groups, held-out poses and labels, read")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with "
                             "playground/162_shadow_caster_table_tuned_baseline/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/shadow_table.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        _run_tool([TOOL, "--self-check"], log=log)
        trees: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            proc = _run_tool([TOOL, "--mode", "trees", *_pass_args(info, fc.REPO / info["heldout_lights"]), "--out", folder / "trees"],
                          log=folder / "trees.log")
            agreed, differ = _tree_agreement(proc.stdout)
            if differ or agreed != int(info["heldout_poses"]):
                raise fc.StepFailed(f"{mesh}: the box tree keeps other ranges than the flat loop on {differ} held-out pose(s)")
            trees[mesh] = {"poses": agreed, "differ": differ}
            print(f"  {mesh}: the box tree keeps the flat loop's ranges on all {agreed} held-out poses")
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log), "tree_checks": trees}
    return Stage("tool", guarded(fn), "idea 162's tool at its pin, then its --self-check, then the box tree against the flat "
                                      "loop on every held-out pose (untimed)")


def room_stage() -> Stage:
    """The pre-check, before every long stage. First the baseline guard of idea 109 (the frustum must cull on each shell) is
    printed for every mesh with its margin, so a block is no surprise. Per mesh: the oracle (idea 109's held-out labels AND the
    light frustum: exactly the groups that own a shadow texel), the light-frustum arm and the box-tree arm are timed with a
    few rounds, each with its whole frame cost. Per tier: room = 1 - pooled (oracle frame cost / frustum frame cost); the box
    tree's room is reported too. A full run with under room_min of room in any tier ends INCOMPLETE here, and so does a
    frustum that does not cull (idea 109's guard)."""
    def fn(ctx: Context):
        n_dirs = int(ctx.p["heldout_dirs"])
        print("  baseline guard (idea 109's; numpy light frustum, the tool's own mask is checked after the draw):")
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            rows_g, xyz_g, _ = _heldout(ctx, mesh)
            near_g, far_g = _near_far(info)
            lo_g, hi_g = _boxes(info)
            keep_np = Q109.frustum_keep_mask(xyz_g, info["rig_centre"], float(LP["fovy"]), near_g, far_g, lo_g, hi_g).astype(bool)
            shells_g = np.asarray([float(r["shell"]) for r in rows_g])
            for sh in sorted(set(shells_g.tolist())):
                sel = shells_g == sh
                limit = Q109.shell_keep_limit(sh, GUARD_LOOSENED)
                keep = float(keep_np[sel].mean())
                blocked = Q109.baseline_reasons(keep_np[sel], max_keep=limit)
                print(f"    {mesh} shell {sh:g}: the light frustum keeps {100.0 * keep:.2f} % of the groups; the guard "
                      f"blocks above {100.0 * limit:.0f} %; margin {100.0 * (limit - keep):+.2f} points"
                      + ("  -- BLOCKS" if blocked else ""))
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
            _, rows, prefix, _ = _timed_draw(ctx, mesh, folder, [("full", "full"), ("frustum_tuned", "frustum_tuned"),
                                                                ("frustum_tuned_b", "frustum_tuned_b"), ("frustum", "frustum"),
                                                                ("frustum_tree", "frustum_tree"), ("oracle", f"mask:{oracle_path}")],
                                             int(ctx.p["room_repeats"]), int(DRAW["room_warmup"]))
            frustum_path = Path(f"{prefix}_keep_frustum.bin")
            frustum_tool = _mask_of(frustum_path, n_poses, n_groups)
            tuned_path = Path(f"{prefix}_keep_frustum_tuned.bin")
            tuned_mask = _mask_of(tuned_path, n_poses, n_groups)
            tuned_vs_scalar = int(np.count_nonzero(tuned_mask != frustum_tool))
            agree = float(np.mean(frustum_tool == frustum_np))
            if agree < float(CFG["frustum_agreement_min"]):
                raise fc.StepFailed(f"{mesh}: the tool's light frustum agrees with idea 109's numpy frustum on only "
                                    f"{100.0 * agree:.3f} % of the entries")
            if not np.array_equal(_mask_of(Path(f"{prefix}_keep_frustum_tree.bin"), n_poses, n_groups), frustum_tool):
                raise fc.StepFailed(f"{mesh}: the box tree drew other groups than the flat frustum")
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
                            "frustum_tuned_keep": _rel(ctx, tuned_path), "frustum_tuned_kept_share": float(tuned_mask.mean()),
                            "tuned_vs_146_scalar_groups": tuned_vs_scalar,
                            "frustum_kept_share_by_shell": by_shell, "oracle_kept_share": float(visible.mean()),
                            "visible_outside_frustum_share": T.hidden_share(frustum_tool, visible),
                            "mean_ns": {a: {k: float(np.mean(v)) for k, v in cost[a].items()} for a in T.ROOM_ARMS},
                            "oracle_over_frustum": float(sums[mesh]["oracle"].sum() / sums[mesh]["frustum_tuned"].sum())}
            print(f"  {mesh}: frustum keeps {100.0 * frustum_tool.mean():.1f} % of groups, the oracle "
                  f"{100.0 * visible.mean():.1f} %; frame cost frustum {_us(record[mesh]['mean_ns']['frustum']['frame'])} us, "
                  f"box tree {_us(record[mesh]['mean_ns']['frustum_tree']['frame'])} us, oracle "
                  f"{_us(record[mesh]['mean_ns']['oracle']['frame'])} us")
        draws = K.split_bootstrap_draws(n_dirs, BAR.CI_RESAMPLES, BAR.CI_SEED)
        rooms: Dict[str, float] = {}
        tiers: Dict[str, Any] = {}
        for tier, meshes in _tiers(ctx).items():
            pooled = P.pooled_median_ci({m: [sums[m]["oracle"]] for m in meshes}, {m: sums[m]["frustum_tuned"] for m in meshes},
                                        draws, BAR.CI_LEVEL)
            tree = P.pooled_median_ci({m: [sums[m]["frustum_tree"]] for m in meshes}, {m: sums[m]["frustum_tuned"] for m in meshes},
                                      draws, BAR.CI_LEVEL)
            scalar = P.pooled_median_ci({m: [sums[m]["frustum"]] for m in meshes}, {m: sums[m]["frustum_tuned"] for m in meshes},
                                        draws, BAR.CI_LEVEL)
            oracle_tree = P.pooled_median_ci({m: [sums[m]["oracle"]] for m in meshes}, {m: sums[m]["frustum_tree"] for m in meshes},
                                             draws, BAR.CI_LEVEL)
            rooms[tier] = T.room_share(pooled["median"])
            tiers[tier] = {"meshes": meshes, "oracle_over_frustum": pooled, "room": rooms[tier], "scalar_over_tuned": scalar,
                           "tree_over_frustum": tree, "oracle_over_tree": oracle_tree,
                           "room_vs_tree_reported": T.room_share(oracle_tree["median"])}
            ctx.metrics[f"room_{tier}"] = round(rooms[tier], 9)
            print(f"  {tier}: room {100.0 * rooms[tier]:.2f} % (oracle / frustum {_f(pooled['median'])}, CI "
                  f"{_f(pooled['ci_lower'])} to {_f(pooled['ci_upper'])}); box tree / frustum {_f(tree['median'])} "
                  f"(reported; room against the box tree {100.0 * tiers[tier]['room_vs_tree_reported']:.2f} %)")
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
    return Stage("room", guarded(fn), "PRE-CHECK: the baseline guard with each mesh's margin, then oracle vs light frustum in "
                                      "frame cost; under 2 % of room in a tier, or a frustum that does not cull, ends a full "
                                      "run INCOMPLETE before the long stages")


def _quick_plan(ctx: Context) -> Dict[str, Any]:
    """Quick mode: the planned seconds of the labels, table, room and draw stages, from the quick sizes and CFG
    quick_planning. Planning rates only: the quick run's own stage seconds are what it measured."""
    rate = CFG["quick_planning"]
    seeds = _seeds(ctx)
    order = list(ctx.out["order"])
    draws, warm = int(DRAW["draws"]), int(DRAW["warmup"])
    train = int(ctx.p["directions_train"]) * len(LP["shells"])            # training poses per seed
    arms = len(T.arm_names(seeds))
    room_arms = len(T.ROOM_ARMS)
    stages: Dict[str, Dict[str, float]] = {"labels": {"work": 0.0, "s": 0.0}, "table": {"work": 0.0, "s": 0.0},
                                           "room": {"work": 0.0, "s": 0.0}, "draw": {"work": 0.0, "s": 0.0}}
    for m in order:
        info = ctx.out["meshes"][m]
        held, groups, tris = int(info["heldout_poses"]), int(info["groups"]), int(info["triangles"])
        units = held * (groups + 1)  # the training labels are reused from idea 146: only the held-out check runs
        stages["labels"]["work"] += units
        stages["labels"]["s"] += units * float(rate["label_unit_s"])
        stages["table"]["work"] += train * len(seeds)
        stages["table"]["s"] += train * len(seeds) * float(rate["table_pose_s"])
        frames = draws * held * arms * (warm + int(ctx.p["repeats"]))
        stages["draw"]["work"] += frames
        stages["draw"]["s"] += frames * tris * float(rate["draw_frame_triangle_s"])
        room = draws * held * room_arms * (int(DRAW["room_warmup"]) + int(ctx.p["room_repeats"]))
        stages["room"]["work"] += room
        stages["room"]["s"] += room * tris * float(rate["draw_frame_triangle_s"])
    total = sum(v["s"] for v in stages.values())
    lines = [f"{name}: {v['work']:,.0f} {'units' if name == 'labels' else 'frames'}, {v['s']:.1f} s planned"
             for name, v in stages.items()]
    lines.append(f"total: {total:.1f} s planned ({total / 60.0:.1f} min); {len(order)} mesh(es), {sum(int(ctx.out['meshes'][m]['heldout_poses']) for m in order)} "
                 f"held-out poses, {len(seeds)} seed(s), {arms} draw arms, {int(ctx.p['repeats'])} timed rounds after {warm} warm-up")
    return {"mode": ctx.mode, "estimated": False, "planned": True, "stages": stages, "total_s": total, "lines": lines,
            "why": "quick run: the planned seconds (planning rates); the full estimate comes only from a finished quick run"}


def estimate_stage() -> Stage:
    """Full run only: the labels and draw time, scaled from the quick run's own timed loops (the tool prints loop_seconds for
    its labels and draw modes; the quick run's state keeps them). Labels: seconds per unit, a unit being one light pose x
    (group + 1), that is one depth prepass plus one query and one draw call per group. Draw: seconds per timed slot, scaled
    by the slots; a LOWER bound, because the scale does not know the mesh's triangle count. A full run with no finished quick
    run that carries these timings stops here and says so."""
    def fn(ctx: Context):
        seeds = _seeds(ctx)
        order = list(ctx.out["order"])
        path = ctx.stage_dir / "estimate.json"
        if ctx.mode != "full":
            # quick: the PLANNED seconds per stage, printed before anything runs (planning rates, not measurements)
            plan = _quick_plan(ctx)
            path.write_text(json.dumps(plan, indent=1, default=float), encoding="utf-8")
            print("  quick plan (PLANNED seconds; the run measures its own stage seconds):")
            for line in plan["lines"]:
                print("  " + line)
            if plan["total_s"] > float(CFG["quick_max_min"]) * 60.0:
                print(f"  WARNING: the planned quick run is {plan['total_s'] / 60.0:.1f} min, over {CFG['quick_max_min']:g} min")
            return {"estimate": _rel(ctx, path), "quick_planned_min": round(plan["total_s"] / 60.0, 3)}
        per_seed = int(ctx.p["directions_train"]) * len(LP["shells"])
        held = {m: int(ctx.out["meshes"][m]["heldout_poses"]) for m in order}
        poses = [held[m] + len(seeds) * per_seed for m in order]
        groups = [int(ctx.out["meshes"][m]["groups"]) for m in order]
        units_full = T.estimate_labels_units(poses, groups)
        arms = len(T.arm_names(seeds))
        slots_full = sum(held.values()) * arms * (int(DRAW["warmup"]) + int(ctx.p["repeats"]))
        qpath = fc.output_root(IDEA, "quick") / "state.json"
        q_labels = q_draw = None
        if qpath.is_file():
            q_stages = json.loads(qpath.read_text(encoding="utf-8")).get("stages", {})
            q_labels = (q_stages.get("labels") or {}).get("outputs", {}).get("timing")
            q_draw = (q_stages.get("draw") or {}).get("outputs", {}).get("timing")
        if not q_draw:
            raise Incomplete("no finished quick run carries the timed loops of this tool: run_all.bat --quick first (the full "
                             "run is not estimated, so it does not start)")
        labels_s = 0.0  # the training labels are read from idea 146 (pinned, read only): no labels loop runs here
        draw_s = float(q_draw["loop_seconds"]) / float(q_draw["slots"]) * float(slots_full)
        total_s = labels_s + draw_s
        lines = [f"labels: reused from idea 146's full run (read only, pinned): {sum(poses):,} light poses, "
                 f"0 min here (the held-out check of this tool only)",
                 f"draw: {slots_full:,} timed slots of {int(DRAW['draws'])} frames, estimated {draw_s / 60.0:.1f} min "
                 f"(a lower bound: the scale ignores the mesh's triangle count)",
                 f"total of the two stages: {total_s / 60.0:.1f} min; room, tables and scores add a few minutes"]
        if labels_s / 60.0 > T.ESTIMATE_LABELS_MAX_MIN:
            lines.append(f"labels are over {T.ESTIMATE_LABELS_MAX_MIN:.0f} min because every light pose costs one depth prepass, "
                         "one query and one draw call per group: the GPU does the work, but the CPU issues one call per group "
                         "and drains the GPU once per pose; batching the readbacks or a single id-buffer pass would change the "
                         "labels, which must agree with idea 109's (checked), so that is not done here")
        if total_s / 3600.0 > T.ESTIMATE_TOTAL_LOUD_H:
            lines.append(f"WARNING: estimated {total_s / 3600.0:.1f} h, over {T.ESTIMATE_TOTAL_LOUD_H:.0f} h")
        out = {"mode": ctx.mode, "estimated": True, "labels_seconds": labels_s, "draw_seconds": draw_s, "total_seconds": total_s,
               "units_full": units_full, "slots_full": slots_full, "poses_per_mesh": dict(zip(order, poses)),
               "quick_labels": q_labels, "quick_draw": q_draw, "lines": lines}
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        for line in lines:
            print("  " + line)
        return {"estimate": _rel(ctx, path), "estimate_total_min": round(total_s / 60.0, 3)}
    return Stage("estimate", guarded(fn), "full run: the labels and draw time scaled from the quick run's timed loops; stops "
                                           "the full run when no finished quick run carries them")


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
    """The training labels are REUSED, read only, from idea 146's full run (06_labels, made by the same labels definition
    of idea 109 with the same tool code path): each file is checked for its size (poses x groups bytes), its sha256 against
    the pin in the config, and the training poses it was labelled from (05_poses) against this flow's own poses. The held-out
    labels are re-made by this tool and compared with idea 109's recorded labels: the proof that this tool still labels as
    idea 109's did. Nothing here runs the GPU labels loop again (about 42 minutes in idea 146)."""
    def fn(ctx: Context):
        reuse = CFG["labels_reuse"]
        src_root = fc.REPO / reuse["labels_dir"]
        pose_root = fc.REPO / reuse["poses_dir"]
        labels: Dict[str, Any] = {}
        runs: List[Dict[str, float]] = []
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            n_groups = int(info["groups"])
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            held_n = int(info["heldout_poses"])
            prefix = folder / "heldout_check"
            proc = _run_tool([TOOL, "--mode", "labels", *_pass_args(info, fc.REPO / info["heldout_lights"]), "--out", prefix],
                          log=folder / "heldout_check.log")
            runs.append(_loop_fields(proc.stdout, "labels"))
            mine = Path(f"{prefix}_visible.bin")
            if not mine.is_file() or mine.stat().st_size != held_n * n_groups:
                raise fc.StepFailed(f"{mesh}: {mine.name} is missing or is not {held_n} poses x {n_groups} groups")
            recorded = _mask_of(fc.REPO / info["heldout_visible"], held_n, n_groups)
            agree = float(np.mean(_mask_of(mine, held_n, n_groups) == recorded))
            if agree < float(CFG["label_agreement_min"]):
                raise fc.StepFailed(f"{mesh}: this tool's held-out labels agree with idea 109's on only "
                                    f"{100.0 * agree:.3f} % of the entries; the label definition or the mesh differs")
            entry: Dict[str, Any] = {"heldout_agreement_with_109": agree, "train": {}, "train_source": "idea 146 (read only)"}
            for s in _seeds(ctx):
                rec = ctx.out["train_poses"][mesh][str(s)]
                count = int(rec["count"])
                key = f"{mesh}/train_seed{s}"
                ours = ctx.root / rec["lights"]  # this flow's own poses (05_poses)
                theirs = pose_root / mesh / f"train_seed{s}_lights.csv"
                if not theirs.is_file() or fc.sha256_file(theirs) != reuse["poses_file_pins"].get(f"{reuse['poses_dir']}/{mesh}/train_seed{s}_lights.csv") or \
                        fc.sha256_file(ours) != fc.sha256_file(theirs):
                    raise fc.StepFailed(f"{key}: the training poses differ from the ones idea 146's labels were made from")
                path = src_root / mesh / f"train_seed{s}_visible.bin"
                if not path.is_file() or path.stat().st_size != count * n_groups:
                    raise fc.StepFailed(f"{key}: {path} is missing or is not {count} poses x {n_groups} groups")
                if fc.sha256_file(path) != reuse["labels_file_pins"].get(_repo_path(path)):
                    raise fc.StepFailed(f"{key}: the labels file is not the one pinned in the config")
                entry["train"][str(s)] = _repo_path(path)
            labels[mesh] = entry
            print(f"  {mesh}: held-out labels agree with idea 109's on {100.0 * agree:.3f} % of the entries; training labels "
                  f"read from idea 146 ({len(_seeds(ctx))} file(s), pinned)")
        timing = {"loop_seconds": sum(r["loop_seconds"] for r in runs), "poses": sum(r["poses"] for r in runs),
                  "pairs": sum(r["pairs"] for r in runs), "runs": len(runs)}
        print(f"  labels: the held-out check only, {timing['poses']:.0f} light poses, the timed loops {timing['loop_seconds']:.1f} s; "
              "training labels reused")
        return {"labels": labels, "timing": timing}
    return Stage("labels", guarded(fn), "per mesh: the held-out check of this tool against idea 109's labels; the training labels "
                                        "read (pinned, read only) from idea 146's full run, with their poses checked")


def table_stage() -> Stage:
    """Per mesh and seed: the cell of every training and held-out pose from the TOOL (--mode cells: the function the draw's
    lookup runs), the table (per cell with at least min_poses_per_cell training poses, the union of the groups visible
    from them), its file, and its expected answer on the held-out poses: the cell's groups AND the tool's light-frustum
    mask (a miss keeps the frustum's groups). Reported: the hit rate, the kept shares, the holes. A table that decides
    nothing ends a full run INCOMPLETE. The expected answer uses the tuned light frustum of the room stage."""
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
                _run_tool([TOOL, "--mode", "cells", "--lights", lights, *geometry, "--out", path], log=folder / f"{name}_cells.log")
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
            frustum = _mask_of(ctx.root / ctx.out["room_meshes"][mesh]["frustum_tuned_keep"], held_n, n_groups)
            tables[mesh] = {"heldout_cells": _rel(ctx, folder / "heldout_cells.bin"), "seeds": {}}
            for s in _seeds(ctx):
                rec = ctx.out["train_poses"][mesh][str(s)]
                count = int(rec["count"])
                train_cells = cells_of(ctx.root / rec["lights"], f"train_seed{s}", count)
                visible = _mask_of(fc.REPO / ctx.out["labels"][mesh]["train"][str(s)], count, n_groups)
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
    checked: the frustum and box-tree arms drew the groups the room stage recorded, each table arm drew EXACTLY its expected
    answer (table AND frustum) and reported the tool's own cell and hit for every pose."""
    def fn(ctx: Context):
        drawn: Dict[str, Any] = {}
        timing = {"loop_seconds": 0.0, "slots": 0.0}
        for mesh in ctx.out["order"]:
            info, tab = ctx.out["meshes"][mesh], ctx.out["tables"][mesh]
            n_poses, n_groups = int(info["heldout_poses"]), int(info["groups"])
            seeds = _seeds(ctx)
            arms: List[Tuple[str, str]] = [("full", "full"), ("frustum_tuned", "frustum_tuned"),
                                           ("frustum_tuned_b", "frustum_tuned_b"), ("frustum", "frustum"),
                                           ("frustum_tree", "frustum_tree"),
                                           ("oracle", f"mask:{ctx.root / ctx.out['room_meshes'][mesh]['oracle_keep']}")]
            arms += [(T.table_arm(s), f"table:{ctx.root / tab['seeds'][str(s)]['table']}") for s in seeds]
            if [a for a, _ in arms] != T.arm_names(seeds):
                raise fc.StepFailed("the draw arms are not shadow_table_core.arm_names")
            folder = ctx.stage_dir / mesh
            header, rows, prefix, mesh_timing = _timed_draw(ctx, mesh, folder, arms, int(ctx.p["repeats"]), int(DRAW["warmup"]))
            timing["loop_seconds"] += mesh_timing["loop_seconds"]
            timing["slots"] += mesh_timing["slots"]
            frustum = _mask_of(Path(f"{prefix}_keep_frustum.bin"), n_poses, n_groups)
            if not np.array_equal(frustum, _mask_of(ctx.root / ctx.out["room_meshes"][mesh]["frustum_keep"], n_poses, n_groups)):
                raise fc.StepFailed(f"{mesh}: the frustum arm drew other groups than in the room stage")
            if not np.array_equal(_mask_of(Path(f"{prefix}_keep_frustum_tree.bin"), n_poses, n_groups), frustum):
                raise fc.StepFailed(f"{mesh}: the box-tree arm drew other groups than the flat frustum arm")
            tuned = _mask_of(Path(f"{prefix}_keep_frustum_tuned.bin"), n_poses, n_groups)
            if not np.array_equal(tuned, _mask_of(ctx.root / ctx.out["room_meshes"][mesh]["frustum_tuned_keep"], n_poses, n_groups)):
                raise fc.StepFailed(f"{mesh}: the tuned frustum arm drew other groups than in the room stage")
            cells = np.fromfile(ctx.root / tab["heldout_cells"], np.int32)
            for s in seeds:
                arm = T.table_arm(s)
                kept = _mask_of(Path(f"{prefix}_keep_{arm}.bin"), n_poses, n_groups)
                expected = _mask_of(ctx.root / tab["seeds"][str(s)]["expected_keep"], n_poses, n_groups)
                if not np.array_equal(kept, expected):
                    raise fc.StepFailed(f"{mesh}: arm {arm} drew {int(np.count_nonzero(kept != expected))} group entries "
                                        "that are not (table AND frustum)")
                if (kept & ~tuned).any():
                    raise fc.StepFailed(f"{mesh}: arm {arm} drew a group outside the tuned light frustum")
                tool_cells = T.arm_series(rows, arm, n_poses, "cell").astype(np.int64)
                tool_hit = T.arm_series(rows, arm, n_poses, "hit").astype(bool)
                if not np.array_equal(tool_cells, cells.astype(np.int64)):
                    raise fc.StepFailed(f"{mesh}: arm {arm} looked up other cells than the table stage recorded")
                if abs(float(tool_hit.mean()) - float(tab["seeds"][str(s)]["hit_rate_heldout"])) > 1e-12:
                    raise fc.StepFailed(f"{mesh}: arm {arm} hit rate {tool_hit.mean():.4f} is not the table stage's")
            drawn[mesh] = {"shadow": _rel(ctx, Path(f"{prefix}_shadow.csv")), "header": dict(header), "timing": mesh_timing}
            print(f"  {mesh}: {len(arms)} arms timed on {n_poses} light poses; the box tree drew the flat frustum's groups; "
                  f"every table arm drew exactly table AND frustum")
        return {"drawn": drawn, "timing": timing}
    return Stage("draw", guarded(fn), "per mesh: the tool's timed draw on the held-out light poses; header, arms, the box tree's "
                                      "and the table arms' drawn groups checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = _seeds(ctx)
        order = list(ctx.out["order"])
        n_dirs = int(ctx.p["heldout_dirs"])
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        tabs = [T.table_arm(s) for s in seeds]
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        gpu_sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info, tab = ctx.out["meshes"][mesh], ctx.out["tables"][mesh]
            _, _, dirs = _heldout(ctx, mesh)
            n_poses = int(info["heldout_poses"])
            _, rows = T.read_shadow_csv(ctx.root / ctx.out["drawn"][mesh]["shadow"])
            arms = T.arm_names(seeds)
            cost = {a: _costs(rows, a, n_poses) for a in arms}
            sums[mesh] = {a: _dir_sums(cost[a]["frame"], dirs, n_dirs) for a in arms}
            gpu_sums[mesh] = {a: _dir_sums(cost[a]["gpu"], dirs, n_dirs) for a in arms}
            first = tab["seeds"][str(seeds[0])]
            per_mesh[mesh] = {
                "tier": info["tier"], "triangles": info["triangles"], "groups": info["groups"],
                "mean_ns": {a: {k: float(np.mean(v)) for k, v in cost[a].items()} for a in arms},
                "pick_ns_p95_mean": {a: float(np.mean(T.arm_series(rows, a, n_poses, "pick_ns_p95"))) for a in arms},
                "ranges_mean": {a: float(np.mean(T.arm_series(rows, a, n_poses, "ranges"))) for a in arms},
                "worst_seed_ratio": max(float(sums[mesh][a].sum() / sums[mesh][T.TUNED_ARM].sum()) for a in tabs),
                "worst_seed_ratio_full": max(float(sums[mesh][a].sum() / sums[mesh][T.FULL_ARM].sum()) for a in tabs),
                "tuned_over_full": float(sums[mesh][T.TUNED_ARM].sum() / sums[mesh][T.FULL_ARM].sum()),
                "scalar_over_tuned": float(sums[mesh][T.SCALAR_ARM].sum() / sums[mesh][T.TUNED_ARM].sum()),
                "tree_over_tuned": float(sums[mesh][T.TREE_ARM].sum() / sums[mesh][T.TUNED_ARM].sum()),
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
            control = P.pooled_control({m: sums[m][T.TUNED_B_ARM] for m in meshes}, {m: sums[m][T.TUNED_ARM] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(sums, tabs, T.TUNED_ARM, meshes)
            gate_full = pooled(sums, tabs, T.FULL_ARM, meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "gate_full": gate_full,
                           "reported": {"tuned_vs_full": pooled(sums, [T.TUNED_ARM], T.FULL_ARM, meshes),
                                        "scalar_vs_tuned": pooled(sums, [T.SCALAR_ARM], T.TUNED_ARM, meshes),
                                        "tree_vs_tuned": pooled(sums, [T.TREE_ARM], T.TUNED_ARM, meshes),
                                        "oracle_vs_tuned": pooled(sums, [T.ORACLE_ARM], T.TUNED_ARM, meshes),
                                        "table_vs_scalar": pooled(sums, tabs, T.SCALAR_ARM, meshes),
                                        "table_vs_full_gpu_only": pooled(gpu_sums, tabs, T.FULL_ARM, meshes),
                                        "table_vs_tuned_gpu_only": pooled(gpu_sums, tabs, T.TUNED_ARM, meshes)}}
            ctx.metrics[f"median_ratio_vs_frustum_tuned_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_frustum_tuned_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"median_ratio_vs_full_{unit}"] = round(float(gate_full["median"]), 9)
            ctx.metrics[f"ci_upper_vs_full_{unit}"] = round(float(gate_full["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes; table / tuned flat {_f(gate['median'])} ({T.pct_faster(gate['median'])}, CI "
                  f"upper {_f(gate['ci_upper'])}); table / whole mesh {_f(gate_full['median'])} "
                  f"({T.pct_faster(gate_full['median'])}, CI upper {_f(gate_full['ci_upper'])}); pooled A/A "
                  f"{_f(control['median'])} half-width {100.0 * control['half_width']:.3f} %")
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
    return Stage("score", guarded(fn), "per tier: the pooled A/A control (tuned flat twice), the pooled worst-seed table / tuned "
                                       "flat and table / whole-mesh frame-cost ratios with their joint CIs, and the reported ratios")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        room = json.loads((ctx.root / ctx.out["room"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        seeds = [str(s) for s in _seeds(ctx)]
        first_arm = T.table_arm(seeds[0])
        rows = []
        for unit, u in units.items():
            values = [u["gate"]["median"], u["gate"]["ci_upper"], u["gate_full"]["median"], u["gate_full"]["ci_upper"]]
            if not all(np.isfinite(v) for v in values):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_frustum_tuned": u["gate"]["median"],
                         "ci_upper_vs_frustum_tuned": u["gate"]["ci_upper"],
                         "median_ratio_vs_full": u["gate_full"]["median"],
                         "ci_upper_vs_full": u["gate_full"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED, "",
                 f"Seeds of this run (each draws the training light poses of one table): {', '.join(seeds)}. Training "
                 f"light poses per seed: {ctx.p['directions_train']} directions x {len(LP['shells'])} shells; table: "
                 f"{ctx.p['dir_bins']} x {ctx.p['dir_bins']} direction bins x {len(TAB['shell_edges']) - 1} shell bins, at "
                 f"least {TAB['min_poses_per_cell']} poses per filled cell; miss path: the tuned light-frustum test alone.", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | table / tuned flat | table / whole mesh | CI upper: table / tuned flat | "
                 "CI upper: table / whole mesh | A/A | A/A half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, gf, c = u["gate"], u["gate_full"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(gf['median'])} | {_f(g['ci_upper'])} | "
                         f"{_f(gf['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", "In plain words, per tier:", ""]
        for row in rows:
            u = units[row["unit"]]
            lines.append(f"- {row['unit']}: the table is {T.pct_faster(u['gate']['median'])} than the tuned flat frustum and "
                         f"{T.pct_faster(u['gate_full']['median'])} than the whole-mesh draw.")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared light direction ids resampled jointly across the tier's meshes "
                  f"({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Order seed {DRAW['order_seed']}, "
                  f"{DRAW['draws']} frames per timed slot. Frame cost = GPU pass + CPU decision + CPU hand-off, per frame.",
                  "", "## Room pre-check (timed before the long stages, reported)", "",
                  "| tier | room: oracle cheaper than the tuned flat frustum by | oracle / tuned flat | idea 146's scalar flat / "
                  "tuned flat (reported) |", "|---|---:|---:|---:|"]
        for tier, t in room["tiers"].items():
            lines.append(f"| {tier} | {100.0 * t['room']:.2f} % | {_f(t['oracle_over_frustum']['median'])} | "
                         f"{_f(t['scalar_over_tuned']['median'])} |")
        lines += ["", "## Per tier, reported with the gate (never gated)", "",
                  "| tier | oracle vs tuned flat | tuned flat vs whole mesh | idea 146 scalar flat vs tuned flat | idea 146 box tree "
                  "vs tuned flat | table vs idea 146 scalar flat | table vs tuned flat, GPU pass only | table vs whole mesh, GPU pass only |",
                  "|---|---|---|---|---|---|---|---|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {T.pct_faster(r['oracle_vs_tuned']['median'])} | {T.pct_faster(r['tuned_vs_full']['median'])} | "
                         f"{T.pct_faster(r['scalar_vs_tuned']['median'])} | {T.pct_faster(r['tree_vs_tuned']['median'])} | "
                         f"{T.pct_faster(r['table_vs_scalar']['median'])} | {T.pct_faster(r['table_vs_tuned_gpu_only']['median'])} | "
                         f"{T.pct_faster(r['table_vs_full_gpu_only']['median'])} |")
        lines += ["", "## Per mesh: the frame cost split, microseconds per frame (mean over the held-out poses)", "",
                  f"| mesh | groups | tuned flat: GPU + decision + hand-off = frame | whole mesh: frame | table (seed {seeds[0]}): "
                  "GPU + decision + hand-off = frame | table decision p95 | oracle frame | worst-seed table / tuned | "
                  "worst-seed table / whole mesh |",
                  "|---|---:|---|---:|---|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            tu, tb = s["mean_ns"][T.TUNED_ARM], s["mean_ns"][first_arm]
            lines.append(f"| {m} | {s['groups']} | {_us(tu['gpu'])} + {_us(tu['pick'])} + {_us(tu['submit'])} = {_us(tu['frame'])} "
                         f"| {_us(s['mean_ns'][T.FULL_ARM]['frame'])} "
                         f"| {_us(tb['gpu'])} + {_us(tb['pick'])} + {_us(tb['submit'])} = {_us(tb['frame'])} | "
                         f"{_us(s['pick_ns_p95_mean'][first_arm])} | {_us(s['mean_ns'][T.ORACLE_ARM]['frame'])} | "
                         f"{_f(s['worst_seed_ratio'])} | {_f(s['worst_seed_ratio_full'])} |")
        lines += ["", "## Per mesh: what the table keeps (reported, never gated; per seed)", "",
                  "| mesh | tuned flat keeps | oracle keeps | table keeps | held-out hit rate | holes: share of visible groups "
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
                  "those shells only. A light elsewhere is a miss and costs what the tuned light frustum costs.",
                  "- Holes are reported, not gated (owner): a hole is a light-visible group the table drops, so a shadow "
                  "would be missing there. Read the holes columns beside any PASS.",
                  "- The tuned flat test has no data-dependent setting: it was written once, checked against its scalar "
                  "twin, and not tuned on any held-out pose.",
                  "- The training labels were read from idea 146's full run (pinned, read only); the held-out labels were "
                  "re-made by this tool and agree with idea 109's.",
                  "- Each timed slot repeats one light pose 64 times, hot caches; a light that jumps between cells every "
                  "frame would pay more for the lookup than measured.",
                  f"- Quick runs time one real tier mesh ({CFG['quick_mesh']}, idea 109's full run), "
                  f"{int(CFG['quick_directions_heldout']) * len(LP['shells'])} held-out poses, one seed and "
                  f"{DRAW['quick_repeats']} timed rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:10]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier, four criteria)")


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
              directions_train=int(LP["directions_train"]), dir_bins=int(TAB["dir_bins"]),
              heldout_dirs=int(LP["directions_heldout"])),
    # Quick: ONE real tier mesh (T100k_1 of idea 109's full run), a subset of its held-out poses, one seed, a small table,
    # fewer timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=[CFG["quick_mesh"]], expected_units=1, seeds=list(CFG["quick_seeds"]),
               repeats=int(DRAW["quick_repeats"]), room_repeats=int(DRAW["quick_room_repeats"]),
               directions_train=int(LP["quick_directions_train"]), dir_bins=int(TAB["quick_dir_bins"]),
               heldout_dirs=int(CFG["quick_directions_heldout"])),
)

STAGES = [source_stage(), tool_stage(), room_stage(), estimate_stage(), poses_stage(), labels_stage(), table_stage(),
          draw_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
