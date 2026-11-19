"""
Idea 154 - a level of detail per mesh part, with margin labels and the level network on the GPU. The fix-and-re-run variant
of idea 124 (FAIL 1/3: its levels fell under the 40 dB floor on 50-78 % of views of the larger meshes, and its 0.79 ms of
CPU inference per view was outside the gate). Plan: .ignore/implementation/plan_part_lod_margin_gpu.md.

Where a network runs. Training: GPU (playground/_shared/gpu_train.py). Build-time inference (calibration poses, the
predicted levels of the held-out views): GPU, large batches, checked against the numpy path on a sample. Run time, the
timed path: the tool's compute shaders on the GPU; the camera position goes up as one uniform, the levels stay on the GPU
as indirect draw commands, nothing is read back. The distance rule is evaluated the same way. No ONNX Runtime.

Reuse. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85, 89, 92, 93);
nothing of theirs is edited. Used: idea 87's gpu_core (G), idea 93's pooled_core (P), idea 56's bootstrap draws (K), idea
73's CI constants (BAR), idea 92's draws check (B92), idea 95's mesh_source (MS) and size_core (Z), idea 95's draw geometry.

    source      the pins and the recorded outputs of idea 96 (inputs, check) and idea 95 (prepare, costs), read, not re-run
    tool        this idea's tool at its pin, then --self-check and --gpu-check (the shaders against the CPU reference)
    poses       per mesh: more training camera positions (a lattice on every shell, never near a held-out direction)
    estimate    quick: the planned seconds of this quick run, printed before anything runs (planning rates in the config).
                full: the seconds of a completed quick run scaled to the full sizes; with no completed quick run no number
                is printed and the full run stops here with a message
    labels      per mesh: the tool's labels mode on the training poses, the extra poses and the cap views; the margin labels
                (a visible group is never dropped); the distance rule fitted on idea 95's training views; the best-case
                levels of the cap views (their own margin labels)
    best_case   THE FIRST MEASUREMENT: per mesh the tool draws full, full_b, the distance rule and the best-case levels on
                the cap views. If on any tier the best case is not faster than the distance rule, or more than 10 % of its
                views are below 40 dB, the full run stops here with FAIL and that finding.
    train       per mesh and seed: the level network, trained on the GPU; the tool's weight file
    calibrate   per mesh and seed: tau_drop and tau fitted on held-out calibration poses (GPU inference); the predicted
                levels of the cap views (GPU, checked against numpy on a sample); the network-must-decide guard
    draw        per mesh: the tool with the network arm per seed (GPU inference inside the query), the distance rule and
                the constant map; the levels the GPU chose are compared with the build-time prediction
    score       per tier: the 40 dB floor, the pooled A/A control, the pooled worst-seed medians and the joint CI; the
                time per decision p50 / p95 / p99, holes and PSNR reported
    summary     the gate (GateSpec, one row per tier), the unearned mark and gate_summary.md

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

import margin_core as Q  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
from cpu_network_rule import cpu_network_guard, network_device, refuse_cpu_training_env  # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "part_lod_margin_gpu.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name. A pin mismatch is not an import error (--list and
    --describe-gate still work): the source stage, which runs first, ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


F96 = _load("idea96_flow", CFG["idea96_flow"])
F95, F93, F92 = F96.F95, F96.F93, F96.F92
G, Z = F96.G, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR
B92 = F92.B
MS = F95.MS
CFG95 = F95.CFG

GATE, DECLARED, GATE_SPEC = Q.GATE, Q.DECLARED, Q.GATE_SPEC
TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded
FULL_ARMS = ["full", "full_b"]
DRAW_EXTRA_COLUMNS = ("psnr_db", "triangles", "level_counts", "decide_median_ns", "cpu_ns")
STAGE_NAMES = ["source", "tool", "poses", "estimate", "labels", "best_case", "train", "calibrate", "draw", "score",
               "summary"]


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _num(v: Any) -> str:
    return f"{float(v):.9g}"


def _num32(v: Any) -> str:
    """A number as the float32 the tool will hold, printed so that it reads back exactly."""
    return f"{float(np.float32(v)):.9g}"


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def source95_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"]["full"]["idea95_root"]


def bind(ctx: Context) -> None:
    """Points idea 95's mesh source at idea 95's output root of this mode. Run first in every stage that loads a mesh."""
    MS.bind(source95_root(ctx), ctx.out.get("recorded", {}))


def write_rows(path: Path, rows: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{int(r)}\n" for r in rows), encoding="utf-8")
    return path


def read_int_list(path: Path) -> np.ndarray:
    return np.asarray([int(v) for v in path.read_text(encoding="utf-8").split()], np.int64)


def read_poses(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """((rows, 3) camera positions, (rows, 3) targets) of a poses.csv, indexed by its `index` column."""
    with open(path, encoding="utf-8", newline="") as f:
        lines = [line for line in f if not line.startswith("#")]
    rows = list(csv.DictReader(lines))
    if not rows:
        raise fc.StepFailed(f"{path} has no pose rows")
    index = np.asarray([int(r["index"]) for r in rows], np.int64)
    eye = np.zeros((int(index.max()) + 1, 3), np.float64)
    target = np.zeros_like(eye)
    eye[index] = [[float(r["px"]), float(r["py"]), float(r["pz"])] for r in rows]
    target[index] = [[float(r["tx"]), float(r["ty"]), float(r["tz"])] for r in rows]
    return eye, target


def read_groups(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """(centroid (G, 3), triangles (G,)) of idea 79's groups.csv; the group column must count 0..G-1 in order."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows or [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise fc.StepFailed(f"{path}: no groups, or the group column is not 0..G-1 in order")
    centroid = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
    return centroid, np.asarray([int(r["triangles"]) for r in rows], np.int64)


def read_draw(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_draw.csv of this idea's tool: idea 92's columns plus psnr_db, triangles, level_counts, decide_median_ns and
    cpu_ns. (header, rows); the columns are checked."""
    with open(path, newline="", encoding="utf-8") as f:
        header, body = G.split_header(f.read().splitlines())
    reader = csv.DictReader(body)
    want = (*G.DRAW_COLUMNS, *DRAW_EXTRA_COLUMNS)
    if tuple(reader.fieldnames or ()) != want:
        raise fc.StepFailed(f"{path}: columns {list(reader.fieldnames or [])} are not {list(want)}")
    rows = [{"view": int(r["view"]), "entry": int(r["entry"]), "arm": r["arm"], "kept_triangles": int(r["kept_triangles"]),
             "median_ns": float(r["median_ns"]), "min_ns": float(r["min_ns"]), "psnr_db": float(r["psnr_db"]),
             "decide_median_ns": float(r["decide_median_ns"]), "cpu_ns": float(r["cpu_ns"])} for r in reader]
    return header, rows


def _pin_check(pins: Dict[str, str]) -> None:
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/part_lod_margin_gpu.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


def _budget(psnr_db: float) -> float:
    return Q.image_budget(float(psnr_db), int(CFG95["width"]), int(CFG95["height"]))


def _pinned_paths() -> List[str]:
    paths = [*CFG["pins"], CFG["tool"]]
    for run in CFG["source_runs"].values():
        paths += [f"{run['root']}/state.json", f"{run['idea95_root']}/state.json", *run["group_pins"]]
    return paths


def _mesh_args(info: Dict[str, Any]) -> List[str]:
    return [str(a) for a in info["mesh_args"]]


def _view_args(info: Dict[str, Any]) -> List[str]:
    return ["--max-group", str(int(CFG95["max_group"])), "--width", str(int(CFG95["width"])),
            "--height", str(int(CFG95["height"])), "--fovy", _num(info["fovy"])]


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        problem = Q.margin_problem(float(CFG["label_psnr_db"]), float(CFG["calib_psnr_db"]))
        if problem:
            raise fc.StepFailed(problem)
        run = CFG["source_runs"]["full"]  # both modes read the full run; quick uses only quick_mesh of it
        state96, state95 = f"{run['root']}/state.json", f"{run['idea95_root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG["pins"], **F95.CFG["pins"], state96: run["state_sha256"],
                state95: run["idea95_state_sha256"], **run["group_pins"]}
        _pin_check(pins)
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "check") if s not in st96] + [s for s in ("prepare", "costs") if s not in st95]
        if missing:
            raise Incomplete(f"idea 96's or idea 95's {ctx.mode} run lacks the stages {missing}")
        order = [m for m in st96["inputs"]["outputs"]["order"] if m in ctx.p["mesh_names"]]
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 drew {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        inputs96 = st96["inputs"]["outputs"]["meshes"]
        prep95 = st95["prepare"]["outputs"]["meshes"]
        expected = {(source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix() for m in order}
        if not expected <= set(run["group_pins"]) or (ctx.mode == "full" and set(run["group_pins"]) != expected):
            raise fc.StepFailed(f"the config's group_pins do not name idea 95's groups.csv files: expected {sorted(expected)}")
        meshes: Dict[str, Any] = {}
        for m in order:
            e = inputs96[m]
            meshes[m] = {"triangles": int(e["triangles"]), "fovy": float(e["fovy"]), "tier": e["tier"],
                         "rig_centre": [float(v) for v in e["rig_centre"]], "mesh_args": [str(a) for a in e["mesh_args"]],
                         "unit_radius": float(prep95[m]["unit_radius"]),
                         "groups": (source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()}
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 95's groups.csv pinned for each")
        return {"meshes": meshes, "order": order, "direction_ids": [int(v) for v in st96["check"]["outputs"]["direction_ids"]],
                "recorded": st95["costs"]["outputs"]["recorded"]}
    return Stage("source", guarded(fn), "the pins and idea 96's and idea 95's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/{IDEA.name}/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/part_lod_margin_gpu.json tool_sha256 is empty; pin {CFG['tool']}")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        fc.run([TOOL, "--self-check"], log=ctx.stage_dir / "self_check.log")
        fc.run([TOOL, "--gpu-check"], log=ctx.stage_dir / "gpu_check.log")
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, ctx.stage_dir / "self_check.log"),
                "gpu_check_log": _rel(ctx, ctx.stage_dir / "gpu_check.log")}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, its --self-check and its --gpu-check")


def poses_stage() -> Stage:
    """Per mesh: more training camera positions (fix 1). A lattice of directions on every shell; a direction near a
    held-out (cap) direction is left out, so the held-out views stay unseen."""
    def fn(ctx: Context):
        bind(ctx)
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            data = MS.load_mesh(m)
            train_rows = np.asarray(data.train_rows, np.int64).reshape(-1)
            cap_rows = np.asarray(data.cap_rows, np.int64).reshape(-1)
            if train_rows.size == 0 or cap_rows.size == 0:
                raise Incomplete(f"{m}: no training pose or no held-out cap view")
            eye, target = read_poses(MS.measured_dir(m) / "poses.csv")
            rig = np.asarray(info["rig_centre"], np.float64)
            if np.abs(target[np.concatenate([train_rows, cap_rows])] - rig).max() > 1e-4 * max(1.0, float(np.abs(rig).max())):
                raise fc.StepFailed(f"{m}: the poses do not look at the rig centre of idea 96's inputs")
            extra = Q.extra_poses(eye, rig, train_rows, cap_rows, per_shell=int(ctx.p["extra_per_shell"]),
                                  guard_deg=float(CFG["cap_guard_deg"]))
            if extra["positions"].shape[0] == 0:
                raise Incomplete(f"{m}: no extra training pose survives the cap guard")
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "extra_poses.csv"
            path.write_text(Q.poses_csv_text(extra["positions"], rig, float(info["fovy"]),
                                             f"idea 154 extra training poses of {m}: {extra['positions'].shape[0]} rows"),
                            encoding="utf-8")
            out[m] = {"extra_poses": _rel(ctx, path), "extra": int(extra["positions"].shape[0]),
                      "train": int(train_rows.size), "cap": int(cap_rows.size), "shells": extra["shells"],
                      "kept_share": float(extra["kept_share"]), "min_cap_angle_deg": float(extra["min_cap_angle_deg"]),
                      "train_rows": [int(v) for v in train_rows], "cap_rows": [int(v) for v in cap_rows],
                      "cap_shell": [int(v) for v in np.asarray(data.shell_id, np.int64)[cap_rows]],
                      "direction_id": [int(v) for v in np.asarray(data.direction_id, np.int64)[cap_rows]]}
            print(f"  {m}: {train_rows.size} training poses of idea 95 + {out[m]['extra']} extra ({len(extra['shells'])} "
                  f"shells, nearest cap direction {out[m]['min_cap_angle_deg']:.1f} deg away); {cap_rows.size} cap views")
        return {"poses": out}
    return Stage("poses", guarded(fn), "per mesh: more training camera positions, never near a held-out direction")


def _group_count(rel: str) -> int:
    return int(len(read_groups(fc.REPO / rel)[1]))


def _planned(ctx: Context, work: Dict[str, float], rows: Dict[str, int]) -> Dict[str, float]:
    """The quick run's planned seconds per stage: its sizes x the config's quick_planning rates (never measured).
    A frame costs frame_triangle_s per triangle; a timed query draws CFG draws frames; the work of best_case and draw
    counts views x timed units x rounds."""
    rates = CFG["quick_planning"]
    order = ctx.out["order"]
    seeds = len(ctx.p["seeds"])
    triangles = sum(int(ctx.out["meshes"][m]["triangles"]) for m in order)
    groups = sum(_group_count(ctx.out["meshes"][m]["groups"]) for m in order)
    per_unit = float(rates["frame_triangle_s"]) * triangles * int(CFG["draws"])
    return {"labels": work["labels"] * groups * float(rates["query_s"]),
            "best_case": work["best_case"] * per_unit,
            "train": float(len(order) * seeds * int(ctx.p["max_steps"]) * float(rates["model_step_s"])),
            "calibrate": float(rows["calibrate"]) * float(rates["row_s"]),
            "draw": work["draw"] * per_unit}


def estimate_stage() -> Stage:
    """Rule 14. Quick run: the planned seconds of every stage (the quick sizes x quick_planning), printed before anything
    runs. Full run: the seconds of a completed quick run's stages scaled to the full sizes; with no completed quick run no
    number is printed and the run stops here. Above the limits (30 min for a network stage, 6 h in all) a full run is
    BLOCKED here."""
    def fn(ctx: Context):
        seeds = len(ctx.p["seeds"])
        order = ctx.out["order"]
        poses = ctx.out["poses"]
        rounds = int(CFG["warmup"]) + int(ctx.p["repeats"])
        train_poses = sum(poses[m]["train"] + poses[m]["extra"] for m in order)
        cap_views = sum(poses[m]["cap"] for m in order)
        cal = float(CFG["cal_fraction"])
        val = float(CFG["val_fraction"])
        rows = Q.network_rows(fit_poses=int(round(train_poses * (1.0 - cal - val))), steps=int(ctx.p["max_steps"]),
                              calib_poses=int(round(train_poses * cal)), cap_views=cap_views, meshes=len(order), seeds=seeds,
                              draws=int(CFG["draws"]), rounds=rounds)
        units_best = 5                # full, full_b, distance, best_case, the distance rule's decision alone
        units_draw = 4 + 2 * seeds + 1  # full, full_b, distance, constant, per seed the arm and its decision, the rule's
        work = {"labels": float(train_poses + cap_views), "best_case": float(cap_views * units_best * rounds),
                "train": float(rows["train"]), "calibrate": float(rows["calibrate"]),
                "draw": float(cap_views * units_draw * rounds)}
        path = ctx.stage_dir / "estimate.json"
        if ctx.mode == "quick":
            seconds = _planned(ctx, work, rows)
            basis = {n: "planned from the quick sizes (planning rates; not measured yet)" for n in work}
        else:
            quick_state = ctx.root.parent / "quick" / "state.json"
            if not quick_state.is_file():
                raise Incomplete(Q.NO_QUICK_RUN)
            try:
                quick_work, quick_seconds = Q.quick_basis(json.loads(quick_state.read_text(encoding="utf-8"))["stages"],
                                                          list(work))
            except ValueError as exc:
                raise Incomplete(f"{Q.NO_QUICK_RUN} ({exc})")
            seconds = {n: Q.scale_seconds(quick_seconds[n], quick_work[n]["work"], work[n]) for n in work}
            basis = {n: f"this quick run's recorded {quick_seconds[n]:.1f} s, scaled to the full sizes" for n in work}
        known = [s for s in seconds.values() if np.isfinite(s)]
        hours = float(sum(known)) / 3600.0
        estimate = {"mode": ctx.mode, "work": work, "network_rows": rows, "seconds": seconds, "basis": basis,
                    "hours_known": hours, "limit_hours": float(CFG["hours_limit"]),
                    "device": {"train": "GPU (CUDA)", "calibrate": "GPU (CUDA)", "draw": "GPU (compute shaders)"}}
        ctx.metrics["estimated_hours_known"] = round(hours, 3)
        print("  stage      | network rows | seconds (estimate) | basis")
        for name in work:
            nr = rows.get(name, 0)
            s = seconds[name]
            print(f"  {name:10s} | {nr:12d} | {(f'{s:.0f}' if np.isfinite(s) else 'unknown'):>18s} | {basis[name]}")
        print(f"  total {hours:.2f} h" + ("; PLANNED, the quick run has not run" if ctx.mode == "quick" else "")
              + f"; limit {float(CFG['hours_limit']):g} h for a full run")
        path.write_text(json.dumps({"estimate": estimate}, indent=1, default=float), encoding="utf-8")
        if ctx.mode == "full":
            over = [n for n, s in seconds.items() if np.isfinite(s) and s > float(CFG["stage_minutes_limit"]) * 60.0
                    and n in ("train", "calibrate")]
            if over:
                raise Incomplete(f"BLOCKED: the network stage(s) {over} are estimated above {float(CFG['stage_minutes_limit']):g} "
                                 "min each; fix them before the run (rule section 14)")
            if hours > float(CFG["hours_limit"]):
                raise Incomplete(f"BLOCKED: the estimated time {hours:.1f} h is above the {float(CFG['hours_limit']):g} h limit")
        return {"estimate": estimate, "estimate_work": work}
    return Stage("estimate", guarded(fn), "quick: the planned seconds before the run; full: the quick run's stage seconds "
                                          "scaled to the full sizes; no completed quick run stops a full run")


def _tool_labels(ctx: Context, m: str, info: Dict[str, Any], poses_csv: Path, rows: np.ndarray, tag: str, folder: Path,
                 groups: int) -> Tuple[Path, Path]:
    """The tool's --mode labels on `rows` of `poses_csv`. Returns (sse file (float32, V x G x 3), cover file (uint32,
    V x G)); the sizes and the row list are checked."""
    rows_file = write_rows(folder / f"{tag}_view_rows.txt", rows)
    prefix = folder / f"labels_{tag}"
    fc.run([TOOL, *_mesh_args(info), "--mode", "labels", *_view_args(info), "--poses", str(poses_csv),
            "--view-rows", str(rows_file), "--out", str(prefix)], log=folder / f"labels_{tag}.log")
    sse_path, cover_path, rows_out = Path(f"{prefix}_sse.bin"), Path(f"{prefix}_cover.bin"), Path(f"{prefix}_rows.txt")
    if not (sse_path.is_file() and cover_path.is_file() and rows_out.is_file()):
        raise fc.StepFailed(f"{m}: the labels mode ({tag}) did not write its three files")
    views = int(rows.size)
    if sse_path.stat().st_size != views * groups * 3 * 4 or cover_path.stat().st_size != views * groups * 4:
        raise fc.StepFailed(f"{m}: the labels files of {tag} do not hold {views} views x {groups} groups")
    if [int(x) for x in rows_out.read_text(encoding="utf-8").split()] != [int(v) for v in rows]:
        raise fc.StepFailed(f"{m}: {rows_out.name} does not list the {tag} rows in order")
    return sse_path, cover_path


def _table(ctx: Context, rel: str, views: int, groups: int) -> np.ndarray:
    return np.memmap(ctx.root / rel, np.float32, "r", shape=(views, groups, 3))


def _cover(ctx: Context, rel: str, views: int, groups: int) -> np.ndarray:
    return np.memmap(ctx.root / rel, np.uint32, "r", shape=(views, groups))


def labels_stage() -> Stage:
    """Per mesh: the tool's tables on idea 95's training poses, on the extra poses and on the cap views; the margin labels
    of the training poses; the distance rule fitted on idea 95's training views at the 40 dB budget (idea 124's baseline,
    unchanged); the best-case levels of the cap views (their own margin labels, an oracle)."""
    def fn(ctx: Context):
        bind(ctx)
        label_budget = _budget(float(CFG["label_psnr_db"]))
        floor_budget = _budget(float(CFG["psnr_min_db"]))
        labels: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{m}: {problem}")
            info, pz = ctx.out["meshes"][m], ctx.out["poses"][m]
            centroid, triangles = read_groups(fc.REPO / info["groups"])
            groups = int(centroid.shape[0])
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            base_poses = MS.measured_dir(m) / "poses.csv"
            train_rows = np.asarray(pz["train_rows"], np.int64)
            cap_rows = np.asarray(pz["cap_rows"], np.int64)
            extra_rows = np.arange(int(pz["extra"]), dtype=np.int64)
            sse_t, cov_t = _tool_labels(ctx, m, info, base_poses, train_rows, "train", folder, groups)
            sse_x, cov_x = _tool_labels(ctx, m, info, ctx.root / pz["extra_poses"], extra_rows, "extra", folder, groups)
            sse_c, cov_c = _tool_labels(ctx, m, info, base_poses, cap_rows, "cap", folder, groups)
            tab_t = np.memmap(sse_t, np.float32, "r", shape=(train_rows.size, groups, 3))
            tab_x = np.memmap(sse_x, np.float32, "r", shape=(extra_rows.size, groups, 3))
            tab_c = np.memmap(sse_c, np.float32, "r", shape=(cap_rows.size, groups, 3))
            cover_t = np.memmap(cov_t, np.uint32, "r", shape=(train_rows.size, groups))
            cover_x = np.memmap(cov_x, np.uint32, "r", shape=(extra_rows.size, groups))
            cover_c = np.memmap(cov_c, np.uint32, "r", shape=(cap_rows.size, groups))
            level_train = np.concatenate([Q.labels_margin(tab_t, cover_t, triangles, label_budget, kept=CFG["level_kept"]),
                                          Q.labels_margin(tab_x, cover_x, triangles, label_budget, kept=CFG["level_kept"])])
            best_case = Q.labels_margin(tab_c, cover_c, triangles, label_budget, kept=CFG["level_kept"])
            eye, _ = read_poses(base_poses)
            thr = Q.fit_distance_rule(Q.group_distances(eye[train_rows], centroid), tab_t, triangles, floor_budget,
                                      kept=CFG["level_kept"], grid=int(CFG["distance_grid"]))
            distance_cap = Q.distance_levels(Q.group_distances(eye[cap_rows], centroid), (thr["t1"], thr["t2"]))
            if Q.full_mesh_arm(distance_cap):
                raise Incomplete(f"BLOCKED: the distance rule on {m} is the full mesh on every cap view (no level is chosen)")
            files = {"levels": folder / "labels_train.bin", "best_case": folder / "best_case.bin",
                     "visible": folder / "visible_cap.bin", "distance": folder / "distance_cap.bin"}
            level_train.tofile(files["levels"])
            best_case.tofile(files["best_case"])
            (np.asarray(cover_c) > 0).astype(np.uint8).tofile(files["visible"])
            distance_cap.tofile(files["distance"])
            visible_train = np.concatenate([np.asarray(cover_t) > 0, np.asarray(cover_x) > 0])
            labels[m] = {"groups": groups, "triangles": int(triangles.sum()), "poses": int(level_train.shape[0]),
                         "views": int(cap_rows.size), **{k: _rel(ctx, v) for k, v in files.items()},
                         "sse_train": _rel(ctx, sse_t), "sse_extra": _rel(ctx, sse_x), "sse_cap": _rel(ctx, sse_c),
                         "cover_train": _rel(ctx, cov_t), "cover_extra": _rel(ctx, cov_x),
                         "label_budget": label_budget, "floor_budget": floor_budget,
                         "thresholds": {"t1": float(thr["t1"]), "t2": float(thr["t2"]),
                                        "removed_triangles": float(thr["removed_triangles"]),
                                        "feasible_pairs": int(thr["feasible_pairs"])},
                         "level_shares": Q.level_shares(level_train), "best_case_shares": Q.level_shares(best_case),
                         "distance_shares": Q.level_shares(distance_cap),
                         "visible_dropped_in_labels": int(((level_train == Q.DROPPED) & visible_train).sum()),
                         "visible_share_cap": float((np.asarray(cover_c) > 0).mean())}
            if labels[m]["visible_dropped_in_labels"]:
                raise fc.StepFailed(f"{m}: the labels drop a visible group; labels_margin must never do that")
            print(f"  {m}: {level_train.shape[0]} labelled poses, {groups} groups; label shares "
                  f"{[round(x, 3) for x in labels[m]['level_shares']]}; distance rule t1 {thr['t1']:.6g}, t2 {thr['t2']:.6g}")
        return {"labels": labels}
    return Stage("labels", guarded(fn), "per mesh: the tool's tables, the margin labels (no visible group dropped), the "
                                        "distance rule, the best-case levels of the cap views")


def _draw(ctx: Context, m: str, folder: Path, arm_args: Sequence[str], names: Sequence[str]) -> Tuple[Dict[str, str], List[Dict[str, Any]], Path]:
    """One timed run of the tool on a mesh's cap views with the given arms. Header and rows checked. Returns
    (header, rows, prefix)."""
    problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
    if problem:
        raise Incomplete(f"{m}: {problem}")
    info, pz = ctx.out["meshes"][m], ctx.out["poses"][m]
    folder.mkdir(parents=True, exist_ok=True)
    cap = pz["cap_rows"]
    rows_file = write_rows(folder / "view_rows.txt", cap)
    prefix = folder / "run"
    rig = info["rig_centre"]
    args = [TOOL, *_mesh_args(info), "--mode", "draw", *_view_args(info), "--poses", str(MS.measured_dir(m) / "poses.csv"),
            "--view-rows", str(rows_file), "--out", str(prefix), "--warmup", str(int(CFG["warmup"])),
            "--repeats", str(int(ctx.p["repeats"])), "--draws", str(int(CFG["draws"])),
            "--order-seed", str(int(CFG["order_seed"])), "--rig-centre", ",".join(_num32(v) for v in rig),
            "--unit-radius", _num32(info["unit_radius"]), *arm_args]
    proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
    if proc.returncode == 3:
        raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
    draw_path = Path(f"{prefix}_draw.csv")
    if not draw_path.is_file():
        raise fc.StepFailed(f"{m}: the tool wrote no {draw_path.name}")
    header, rows = read_draw(draw_path)
    problem = G.renderer_problem(header, CFG["renderer_required"])
    if problem:
        raise Incomplete(f"{m}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
    problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                 repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
    draws = B92.draws_problem(header, int(CFG["draws"]))
    if draws:
        problems.append(draws)
    if problems:
        raise fc.StepFailed(f"{m}: draw.csv header: " + "; ".join(problems))
    G.check_rows(rows, cap, [*FULL_ARMS, *names])
    return header, rows, prefix


def _gpu_levels(prefix: Path, name: str, views: int, groups: int) -> np.ndarray:
    """The levels the GPU chose for an arm in every view, as the tool read them back after each view's timing."""
    path = Path(f"{prefix}_levels_{name}.bin")
    if not path.is_file() or path.stat().st_size != views * groups:
        raise fc.StepFailed(f"{path.name} is missing or does not hold {views} views x {groups} groups")
    return np.fromfile(path, np.uint8).reshape(views, groups)


def _tiers(ctx: Context) -> Dict[str, List[str]]:
    names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
    by = {t: [m for m in ctx.out["order"] if ctx.out["meshes"][m]["tier"] == t] for t in names}
    return {t: ms for t, ms in by.items() if ms}


def _pooled(sums: Dict[str, Dict[str, np.ndarray]], num_arms: Sequence[str], den_arm: str, meshes: Sequence[str],
            draws: np.ndarray) -> Dict[str, Any]:
    return P.pooled_median_ci({m: [sums[m][a] for a in num_arms] for m in meshes}, {m: sums[m][den_arm] for m in meshes},
                              draws, BAR.CI_LEVEL)


def best_case_stage() -> Stage:
    """The first measurement of the flow (owner, item 121): the margin labels themselves, drawn on the held-out views by
    the same GPU path, against the distance rule and the whole mesh. If the best case has no room, nothing learned can."""
    def fn(ctx: Context):
        bind(ctx)
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        names = ["distance", "best_case"]
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            lab, pz = ctx.out["labels"][m], ctx.out["poses"][m]
            thr = lab["thresholds"]
            folder = ctx.stage_dir / m
            header, rows, prefix = _draw(ctx, m, folder, ["--rule-arm", f"distance={_num32(thr['t1'])}:{_num32(thr['t2'])}",
                                                         "--levels-arm", f"best_case={ctx.root / lab['best_case']}"], names)
            views, groups = int(lab["views"]), int(lab["groups"])
            given = np.fromfile(ctx.root / lab["best_case"], np.uint8).reshape(views, groups)
            if not np.array_equal(_gpu_levels(prefix, "best_case", views, groups), given):
                raise fc.StepFailed(f"{m}: the best-case levels the GPU drew are not the levels given")
            rule_cpu = np.fromfile(ctx.root / lab["distance"], np.uint8).reshape(views, groups)
            rule_miss = Q.mismatch_share(_gpu_levels(prefix, "distance", views, groups), rule_cpu)
            if rule_miss > float(CFG["gpu_levels_mismatch_max"]):
                raise fc.StepFailed(f"{m}: the distance rule on the GPU differs from the numpy rule on "
                                    f"{100.0 * rule_miss:.3f} % of group-views")
            floored: Dict[str, int] = {}
            current = rows
            for a in names:
                current, floored[a] = Q.psnr_floor_rows(current, [a], "full", float(CFG["psnr_min_db"]))
            directions = np.asarray(pz["direction_id"], np.int64)
            sums[m] = {a: P.direction_sums(G.series(current, a, pz["cap_rows"]), directions, ids) for a in [*FULL_ARMS, *names]}
            psnr = {a: [float(r["psnr_db"]) for r in rows if r["arm"] == a] for a in names}
            per_mesh[m] = {"draw": _rel(ctx, Path(f"{prefix}_draw.csv")), "header": dict(header), "views": views,
                           "floored": floored, "floored_share": {a: floored[a] / views for a in names},
                           "psnr_db_min": {a: float(np.min(psnr[a])) for a in names},
                           "psnr_db_mean": {a: float(np.mean(psnr[a])) for a in names},
                           "rule_gpu_mismatch_share": rule_miss,
                           "ratio_vs_distance": float(sums[m]["best_case"].sum() / sums[m]["distance"].sum()),
                           "ratio_vs_full": float(sums[m]["best_case"].sum() / sums[m]["full"].sum())}
            print(f"  {m}: best case / distance {_f(per_mesh[m]['ratio_vs_distance'])}, / full "
                  f"{_f(per_mesh[m]['ratio_vs_full'])}; {floored['best_case']} of {views} best-case views under the floor")
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        tiers: Dict[str, Any] = {}
        problems: List[str] = []
        for tier, meshes in _tiers(ctx).items():
            control = P.pooled_control({m: sums[m]["full_b"] for m in meshes}, {m: sums[m]["full"] for m in meshes}, draws,
                                       BAR.CI_LEVEL, float(CFG["aa_ratio_max"]), float(CFG["aa_half_width_max"]))
            views = sum(per_mesh[m]["views"] for m in meshes)
            tiers[tier] = {"meshes": meshes, "control": control,
                           "best_case_vs_distance": _pooled(sums, ["best_case"], "distance", meshes, draws),
                           "best_case_vs_full": _pooled(sums, ["best_case"], "full", meshes, draws),
                           "distance_vs_full": _pooled(sums, ["distance"], "full", meshes, draws),
                           "floored_share": sum(per_mesh[m]["floored"]["best_case"] for m in meshes) / views}
            ctx.metrics[f"best_case_vs_distance_{tier}"] = round(float(tiers[tier]["best_case_vs_distance"]["median"]), 9)
            ctx.metrics[f"best_case_floored_share_{tier}"] = round(float(tiers[tier]["floored_share"]), 9)
            if control["fails"]:
                problems.append(f"{tier}: pooled A/A control failed (median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} %)")
        findings = Q.best_case_findings({t: v["best_case_vs_distance"]["median"] for t, v in tiers.items()},
                                        {t: v["floored_share"] for t, v in tiers.items()},
                                        float(CFG["best_case_floored_max"]))
        path = ctx.stage_dir / "best_case.json"
        path.write_text(json.dumps({"tiers": tiers, "per_mesh": per_mesh, "findings": findings}, indent=1, default=float),
                        encoding="utf-8")
        for tier, t in tiers.items():
            print(f"  HEADLINE {tier}: best-case views under the 40 dB floor {100.0 * t['floored_share']:.1f} % "
                  f"(limit {100.0 * float(CFG['best_case_floored_max']):.0f} %; above it a full run stops with FAIL here)")
        for line in findings:
            print(f"  FINDING: {line}")
        if ctx.mode == "full":
            if problems:
                raise Incomplete("BLOCKED: " + "; ".join(problems))
            if findings:
                raise GateFailed("the best case (the margin labels drawn on the held-out views) leaves no room: "
                                 + "; ".join(findings), {k: v for k, v in ctx.metrics.items() if k.startswith("best_case")})
        return {"best_case": {"file": _rel(ctx, path), "findings": findings}}
    return Stage("best_case", guarded(fn), "the first measurement: the margin labels drawn on the cap views against the "
                                           "distance rule; no room there ends the full run with FAIL")


def _training_set(ctx: Context, m: str) -> Tuple[np.ndarray, np.ndarray]:
    """(features (P, 5), camera positions (P, 3)) of a mesh's labelled poses: idea 95's training rows, then the extra poses."""
    info, pz = ctx.out["meshes"][m], ctx.out["poses"][m]
    eye, _ = read_poses(MS.measured_dir(m) / "poses.csv")
    extra, _ = read_poses(ctx.root / pz["extra_poses"])
    cams = np.concatenate([eye[np.asarray(pz["train_rows"], np.int64)], extra])
    return Q.camera_features(cams, info["rig_centre"], info["unit_radius"]), cams


def train_stage() -> Stage:
    def fn(ctx: Context):
        bind(ctx)
        network_device("train")  # CUDA only (owner rule 2026-11-18)
        cfg = {"hidden": [int(w) for w in CFG["hidden"]], "learning_rate": float(CFG["learning_rate"]),
               "max_steps": int(ctx.p["max_steps"]), "patience": int(CFG["patience"]), "eval_every": int(CFG["eval_every"])}
        trained: Dict[str, Any] = {}
        total_rows = 0
        for m in ctx.out["order"]:
            lab = ctx.out["labels"][m]
            groups, poses = int(lab["groups"]), int(lab["poses"])
            feats, _ = _training_set(ctx, m)
            if feats.shape[0] != poses:
                raise fc.StepFailed(f"{m}: {feats.shape[0]} feature rows, {poses} labelled poses")
            levels = np.fromfile(ctx.root / lab["levels"], np.uint8).reshape(poses, groups)
            per_seed: Dict[str, Any] = {}
            for seed in ctx.p["seeds"]:
                fit, held, cal = Q.split_poses(poses, int(seed), float(CFG["val_fraction"]), float(CFG["cal_fraction"]))
                res = Q.train_level_net(feats, levels, fit, held, seed=int(seed), cfg=cfg)
                problems = Q.training_problems([{"seed": seed, **res}], int(CFG["min_steps"]))
                if problems:
                    raise fc.StepFailed(f"{m}: " + "; ".join(problems))
                total_rows += int(res["network_rows"])
                path = ctx.stage_dir / m / f"seed{int(seed)}" / "level_net.bin"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(Q.pack_weights(res["layers"]))
                per_seed[str(seed)] = {"weights": _rel(ctx, path), "weights_sha256": fc.sha256_file(path),
                                       **{k: res[k] for k in ("first_loss", "final_loss", "val_loss", "best_step",
                                                              "steps_run", "parameters", "fit_rows", "held_rows", "seconds",
                                                              "device", "device_name", "torch_build", "cpu_fallback",
                                                              "class_weights", "network_rows")},
                                       "calibration_rows": int(cal.size)}
                print(f"  {m} seed {seed}: loss {res['first_loss']:.4f} -> {res['final_loss']:.4f} (held-out best "
                      f"{res['val_loss']:.4f} at step {res['best_step']} of {res['steps_run']}), {res['seconds']:.1f} s on "
                      f"{res['device_name']}")
            trained[m] = per_seed
        return {"trained": trained, "train_network_rows": total_rows}
    return Stage("train", guarded(fn), "per mesh and seed: the level network trained on the GPU; the tool's weight file")


def calibrate_stage() -> Stage:
    """Per mesh and seed: the thresholds of the level rule from held-out calibration poses, the predicted levels of the cap
    views (GPU, checked against numpy on a sample), the network-must-decide guard, the constant map."""
    def fn(ctx: Context):
        bind(ctx)
        network_device("calibrate")  # CUDA only (owner rule 2026-11-18)
        cal_budget = _budget(float(CFG["calib_psnr_db"]))
        calibrated: Dict[str, Any] = {}
        provenance: List[Dict[str, Any]] = []
        for m in ctx.out["order"]:
            info, lab, pz = ctx.out["meshes"][m], ctx.out["labels"][m], ctx.out["poses"][m]
            groups, poses, views = int(lab["groups"]), int(lab["poses"]), int(lab["views"])
            n_train = int(pz["train"])
            feats, _ = _training_set(ctx, m)
            tab = [_table(ctx, lab["sse_train"], n_train, groups), _table(ctx, lab["sse_extra"], poses - n_train, groups)]
            cov = [_cover(ctx, lab["cover_train"], n_train, groups), _cover(ctx, lab["cover_extra"], poses - n_train, groups)]
            eye, _ = read_poses(MS.measured_dir(m) / "poses.csv")
            cap_feats = Q.camera_features(eye[np.asarray(pz["cap_rows"], np.int64)], info["rig_centre"], info["unit_radius"])
            distance = np.fromfile(ctx.root / lab["distance"], np.uint8).reshape(views, groups)
            labels_train = np.fromfile(ctx.root / lab["levels"], np.uint8).reshape(poses, groups)
            constant = Q.constant_levels(labels_train, views)
            constant_path = ctx.stage_dir / m / "arm_constant.bin"
            constant_path.parent.mkdir(parents=True, exist_ok=True)
            constant.tofile(constant_path)
            per_seed: Dict[str, Any] = {}
            for seed in ctx.p["seeds"]:
                rec = ctx.out["trained"][m][str(seed)]
                weights = ctx.root / rec["weights"]
                if fc.sha256_file(weights) != rec["weights_sha256"]:
                    raise fc.StepFailed(f"{m} seed {seed}: the weight file changed since training")
                layers = Q.unpack_weights(weights.read_bytes())
                _, _, cal = Q.split_poses(poses, int(seed), float(CFG["val_fraction"]), float(CFG["cal_fraction"]))
                first, second = cal[cal < n_train], cal[cal >= n_train] - n_train
                cal_sse = np.concatenate([np.asarray(tab[0][first]), np.asarray(tab[1][second])])
                cal_cover = np.concatenate([np.asarray(cov[0][first]), np.asarray(cov[1][second])])
                cal_rows = np.concatenate([first, second + n_train])
                pred = Q.predict_logits(layers, feats[cal_rows], batch=int(CFG["inference_batch"]))
                fitted = Q.calibrate(pred["logits"], cal_sse, cal_cover, cal_budget, taus=CFG["taus"],
                                     tau_drops=CFG["tau_drops"], floored_target=float(CFG["floored_share_target"]),
                                     visible_drop_target=float(CFG["visible_drop_share_target"]))
                cap = Q.predict_logits(layers, cap_feats, batch=int(CFG["inference_batch"]))
                levels = Q.level_rule(cap["logits"], fitted["tau"], fitted["tau_drop"])
                sample = np.linspace(0, views - 1, min(views, int(CFG["cpu_check_views"]))).astype(np.int64)
                cpu_levels = Q.level_rule(Q.predict_logits_cpu(layers, cap_feats[sample]), fitted["tau"], fitted["tau_drop"])
                cpu_miss = Q.mismatch_share(levels[sample], cpu_levels)
                if cpu_miss > float(CFG["gpu_levels_mismatch_max"]):
                    raise fc.StepFailed(f"{m} seed {seed}: the GPU build-time levels differ from the numpy path on "
                                        f"{100.0 * cpu_miss:.3f} % of the sampled group-views")
                problems = Q.network_problems(levels, distance)
                if problems:
                    raise Incomplete(f"BLOCKED: degenerate network on {m}, seed {seed} (the network decides nothing): "
                                     + "; ".join(problems))
                path = ctx.stage_dir / m / f"predicted_seed{int(seed)}.bin"
                levels.tofile(path)
                per_seed[str(seed)] = {"tau": float(fitted["tau"]), "tau_drop": float(fitted["tau_drop"]),
                                       "met_target": bool(fitted["met_target"]),
                                       "calibration_floored_share": float(fitted["floored_share"]),
                                       "calibration_visible_drop_share": float(fitted["visible_drop_share"]),
                                       "curve": fitted["curve"], "predicted": _rel(ctx, path),
                                       "level_shares": Q.level_shares(levels), "cpu_check_views": int(sample.size),
                                       "cpu_mismatch_share": cpu_miss, "inference_device": cap["device_name"],
                                       "inference_seconds": float(pred["seconds"] + cap["seconds"]),
                                       "network_rows": int(pred["network_rows"] + cap["network_rows"]),
                                       "tie_share_vs_distance": float((levels == distance).mean())}
                provenance.append({"mesh": m, "model": f"level_net_seed{int(seed)}", "file": _rel(ctx, path),
                                   "model_sha256": rec["weights_sha256"]})
                print(f"  {m} seed {seed}: tau {fitted['tau']:g}, tau_drop {fitted['tau_drop']:g} (calibration views over "
                      f"the budget {100.0 * fitted['floored_share']:.1f} %, target met: {fitted['met_target']}); level "
                      f"shares {[round(x, 3) for x in per_seed[str(seed)]['level_shares']]}")
            calibrated[m] = {"seeds": per_seed, "constant": _rel(ctx, constant_path),
                             "constant_shares": Q.level_shares(constant), "calibration_budget": cal_budget}
        return {"calibrated": calibrated, "prediction_provenance": provenance}
    return Stage("calibrate", guarded(fn), "per mesh and seed: tau and tau_drop from held-out poses, the predicted levels of "
                                           "the cap views (GPU, checked), the guard, the constant map")


def draw_stage() -> Stage:
    """Per mesh: the tool with the network arm per seed (its inference on the GPU, inside the timer query), the distance
    rule (on the GPU) and the constant map. The levels the GPU chose must match the build-time prediction."""
    def fn(ctx: Context):
        bind(ctx)
        seeds = [int(s) for s in ctx.p["seeds"]]
        names = Q.arm_names(seeds)
        drawn: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            lab, cal = ctx.out["labels"][m], ctx.out["calibrated"][m]
            thr = lab["thresholds"]
            views, groups = int(lab["views"]), int(lab["groups"])
            arms: List[str] = ["--rule-arm", f"distance={_num32(thr['t1'])}:{_num32(thr['t2'])}"]
            for s in seeds:
                rec, fit = ctx.out["trained"][m][str(s)], cal["seeds"][str(s)]
                arms += ["--net-arm", f"learned_seed{s}={ctx.root / rec['weights']}:{_num32(fit['tau'])}:{_num32(fit['tau_drop'])}"]
            arms += ["--levels-arm", f"constant={ctx.root / cal['constant']}"]
            header, rows, prefix = _draw(ctx, m, ctx.stage_dir / m, arms, names)
            mismatch: Dict[str, float] = {}
            for s in seeds:
                predicted = np.fromfile(ctx.root / cal["seeds"][str(s)]["predicted"], np.uint8).reshape(views, groups)
                mismatch[str(s)] = Q.mismatch_share(_gpu_levels(prefix, f"learned_seed{s}", views, groups), predicted)
                if mismatch[str(s)] > float(CFG["gpu_levels_mismatch_max"]):
                    raise Incomplete(f"BLOCKED: {m} seed {s}: the levels chosen on the GPU at run time differ from the "
                                     f"build-time evaluation on {100.0 * mismatch[str(s)]:.3f} % of group-views (limit "
                                     f"{100.0 * float(CFG['gpu_levels_mismatch_max']):.1f} %)")
            drawn[m] = {"dir": _rel(ctx, ctx.stage_dir / m), "draw": _rel(ctx, Path(f"{prefix}_draw.csv")),
                        "prefix": _rel(ctx, prefix), "header": dict(header), "views": views, "gpu_mismatch_share": mismatch}
            print(f"  {m}: drawn on the discrete GPU, {views} views; run-time against build-time levels differ on "
                  f"{[f'{100.0 * v:.4f} %' for v in mismatch.values()]}")
        return {"drawn": drawn}
    return Stage("draw", guarded(fn), "per mesh: the tool with the network on the GPU inside the query, the distance rule "
                                      "and the constant map; run-time levels checked against build-time levels")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        names = Q.arm_names(seeds)
        learned = [f"learned_seed{s}" for s in seeds]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        arms = [*FULL_ARMS, *names]
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        decide: Dict[str, Dict[str, List[float]]] = {}
        for mesh in order:
            info, drawn, lab, pz = ctx.out["meshes"][mesh], ctx.out["drawn"][mesh], ctx.out["labels"][mesh], ctx.out["poses"][mesh]
            _, rows = read_draw(ctx.root / drawn["draw"])
            views, groups = int(lab["views"]), int(lab["groups"])
            cap_rows, directions = pz["cap_rows"], np.asarray(pz["direction_id"], np.int64)
            psnr = {a: [float(r["psnr_db"]) for r in rows if r["arm"] == a] for a in names}
            floored: Dict[str, int] = {}
            current = rows
            for a in names:
                current, floored[a] = Q.psnr_floor_rows(current, [a], "full", float(CFG["psnr_min_db"]))
            sums[mesh] = {a: P.direction_sums(G.series(current, a, cap_rows), directions, ids) for a in arms}
            visible = np.fromfile(ctx.root / lab["visible"], np.uint8).reshape(views, groups).astype(bool)
            prefix = ctx.root / drawn["prefix"]
            chosen = {a: _gpu_levels(prefix, a, views, groups) for a in names}
            full_arms = [a for a in ["distance", *learned] if Q.full_mesh_arm(chosen[a])]
            if full_arms:
                problems.append(f"{mesh}: {', '.join(full_arms)} is the full mesh on every view (no level is chosen)")
            decide[mesh] = {a: [float(r["decide_median_ns"]) for r in rows if r["arm"] == a] for a in ["distance", *learned]}
            full_ns = [float(r["median_ns"]) for r in rows if r["arm"] == "full"]
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"], "views": views,
                              "psnr_db_mean": {a: float(np.mean(psnr[a])) for a in names},
                              "psnr_db_min": {a: float(np.min(psnr[a])) for a in names},
                              "floored": floored, "floored_share": {a: floored[a] / views for a in names},
                              "holes": {a: Q.hole_shares(visible, chosen[a]) for a in names},
                              "level_shares": {a: Q.level_shares(chosen[a]) for a in names},
                              "decide_ns": {a: Q.percentiles(v) for a, v in decide[mesh].items()},
                              "full_ns_median": float(np.median(full_ns)), "full_mesh_arms": full_arms,
                              "worst_seed_ratio": max(float(sums[mesh][a].sum() / sums[mesh]["distance"].sum()) for a in learned)}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        units: Dict[str, Any] = {}
        for unit, meshes in _tiers(ctx).items():
            control = P.pooled_control({m: sums[m]["full_b"] for m in meshes}, {m: sums[m]["full"] for m in meshes}, draws,
                                       BAR.CI_LEVEL, float(CFG["aa_ratio_max"]), float(CFG["aa_half_width_max"]))
            gate = _pooled(sums, learned, "distance", meshes, draws)
            vs_full = _pooled(sums, learned, "full", meshes, draws)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "vs_full": vs_full,
                           "reported": {a: _pooled(sums, [a], "full", meshes, draws) for a in names},
                           "learned_over_constant": _pooled(sums, learned, "constant", meshes, draws),
                           "decide_ns": {"learned": Q.percentiles([v for m in meshes for a in learned for v in decide[m][a]]),
                                         "distance": Q.percentiles([v for m in meshes for v in decide[m]["distance"]])}}
            ctx.metrics[f"median_ratio_vs_distance_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_distance_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"median_ratio_vs_full_{unit}"] = round(float(vs_full["median"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"decide_ns_p50_{unit}"] = round(float(units[unit]["decide_ns"]["learned"]["p50"]), 3)
            print(f"  {unit}: network / distance {_f(gate['median'])} (CI upper {_f(gate['ci_upper'])}), network / full "
                  f"{_f(vs_full['median'])}, A/A {_f(control['median'])}")
            print(f"  HEADLINE {unit}: decision p50 network {units[unit]['decide_ns']['learned']['p50'] / 1000.0:.1f} us "
                  f"(p95 {units[unit]['decide_ns']['learned']['p95'] / 1000.0:.1f}) against the distance rule "
                  f"{units[unit]['decide_ns']['distance']['p50'] / 1000.0:.2f} us (p50)")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} %")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps({"units": units, "per_mesh": per_mesh}, indent=1, default=float), encoding="utf-8")
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the 40 dB floor, the pooled A/A control, the pooled worst-seed medians and "
                                       "the joint CI; time per decision, holes and PSNR reported")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        learned = [f"learned_seed{s}" for s in seeds]
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        best = json.loads((ctx.root / ctx.out["best_case"]["file"]).read_text(encoding="utf-8"))
        rows = []
        for unit, u in units.items():
            values = (u["gate"]["median"], u["gate"]["ci_upper"], u["vs_full"]["median"])
            if not all(np.isfinite(v) for v in values):
                raise fc.StepFailed(f"{unit}: a pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_distance": values[0], "ci_upper_vs_distance": values[1],
                         "median_ratio_vs_full": values[2]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        flagged = [f"{unit}: network / constant map {u['learned_over_constant']['median']:.4f}" for unit, u in units.items()
                   if Q.unearned(u["learned_over_constant"]["median"])]
        mark = ""
        if result.verdict == "PASS" and flagged:
            mark = "; PASS marked unearned, the constant map is at least as fast as the network (" + "; ".join(flagged) + ")"
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}){mark}.", "",
                 "| tier | meshes | network / distance (pooled, worst seed) | CI lower | CI upper | network / full | A/A | "
                 "A/A half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(u['vs_full']['median'])} | {_f(c['median'])} | "
                         f"{100.0 * c['half_width']:.3f} % | {'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", "Every frame time holds the whole method: the network evaluated on the GPU (compute passes), the level "
                  "select, the indirect draw commands and the multi-draw. Nothing is read back to the CPU in a timed frame.",
                  "", "## Time per decision (GPU compute passes alone, per frame; reported)", "",
                  "| tier | network p50 (us) | p95 | p99 | distance rule p50 (us) | p95 | p99 |", "|---|---:|---:|---:|---:|---:|---:|"]
        for unit, u in units.items():
            a, b = u["decide_ns"]["learned"], u["decide_ns"]["distance"]
            lines.append(f"| {unit} | " + " | ".join(f"{v / 1000.0:.2f}" for v in (a["p50"], a["p95"], a["p99"], b["p50"],
                                                                                 b["p95"], b["p99"])) + " |")
        lines += ["", "## The best case, measured first (the margin labels drawn on the same views; reported)", "",
                  "| tier | best case / distance | best case / full | distance / full | best-case views under 40 dB |",
                  "|---|---:|---:|---:|---:|"]
        for tier, t in best["tiers"].items():
            lines.append(f"| {tier} | {_f(t['best_case_vs_distance']['median'])} | {_f(t['best_case_vs_full']['median'])} | "
                         f"{_f(t['distance_vs_full']['median'])} | {100.0 * t['floored_share']:.1f} % |")
        arm_cols = list(next(iter(units.values()), {"reported": {}})["reported"])
        lines += ["", "## Per tier, every arm against the whole mesh (reported)", "",
                  "| tier | " + " | ".join(f"{a} / full" for a in arm_cols) + " | network / constant |",
                  "|---|" + "---:|" * (len(arm_cols) + 1)]
        for unit, u in units.items():
            lines.append(f"| {unit} | " + " | ".join(_f(u["reported"][a]["median"]) for a in arm_cols)
                         + f" | {_f(u['learned_over_constant']['median'])} |")
        lines += ["", "## Per mesh (reported, never gated; holes are counted, never pass / fail)", "",
                  "| mesh | tier | cap views | PSNR mean, distance | PSNR mean, network | PSNR min, network | views floored, "
                  "network | holes, network (pooled / worst view) | worst-seed ratio | tau / tau_drop per seed |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---|"]
        for m, s in per_mesh.items():
            floor_share = sum(s["floored"][a] for a in learned) / (len(learned) * s["views"])
            h = max((s["holes"][a] for a in learned), key=lambda x: x["pooled"])
            fits = ctx.out["calibrated"][m]["seeds"]
            lines.append(f"| {m} | {s['tier']} | {s['views']} | {s['psnr_db_mean']['distance']:.2f} | "
                         f"{np.mean([s['psnr_db_mean'][a] for a in learned]):.2f} | "
                         f"{min(s['psnr_db_min'][a] for a in learned):.2f} | {100.0 * floor_share:.1f} % | "
                         f"{h['pooled']:.4f} / {h['worst_view']:.4f} | {_f(s['worst_seed_ratio'])} | "
                         + ", ".join(f"{fits[str(x)]['tau']:g} / {fits[str(x)]['tau_drop']:g}" for x in seeds) + " |")
        est = ctx.out["estimate"]
        head = ["", "## Headline (reported, never gated; the figures the owner asked for)", ""]
        for unit, u in units.items():
            net, dist = u["decide_ns"]["learned"]["p50"], u["decide_ns"]["distance"]["p50"]
            head.append(f"- {unit}: decision p50 network {net / 1000.0:.1f} us, distance rule {dist / 1000.0:.2f} us "
                        f"(p95 network {u['decide_ns']['learned']['p95'] / 1000.0:.1f} us)")
        for tier, t in best["tiers"].items():
            head.append(f"- {tier}: best-case views under the 40 dB floor {100.0 * t['floored_share']:.1f} % (limit "
                        f"{100.0 * float(CFG['best_case_floored_max']):.0f} %; above the limit the full run stops with FAIL "
                        "at the best_case stage)")
        lines += head + [""]
        lines += ["", "## What this does not say", "",
                  "- One view is timed 512 frames back to back; one draw per frame per mesh; one laptop's GPU (RTX 3080 Laptop).",
                  "- The best-case arm and the constant map upload their levels before the timing: they are not methods.",
                  "- Levels 1 and 2 are idea 124's vertex clustering; the distance rule's box is the group's centre.",
                  f"- Estimated time before the run: {est['hours_known']:.2f} h of the stages with a reference "
                  f"(limit {est['limit_hours']:g} h).",
                  f"- Quick runs time one real tier mesh ({CFG['quick_mesh']}), one seed and {CFG['quick_repeats']} timed "
                  "rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED + mark)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    common=dict(config=CFG,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in _pinned_paths()}),
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=[int(s) for s in CFG["seeds"]], repeats=int(CFG["repeats"]), max_steps=int(CFG["max_steps"]),
              extra_per_shell=int(CFG["extra_per_shell"])),
    quick=dict(mesh_names=[CFG["quick_mesh"]], units=[CFG["quick_mesh"]], expected_units=1,
               seeds=[int(s) for s in CFG["quick_seeds"]], repeats=int(CFG["quick_repeats"]),
               max_steps=int(CFG["quick_max_steps"]), extra_per_shell=int(CFG["quick_extra_per_shell"])),
)

STAGES = [source_stage(), tool_stage(), poses_stage(), estimate_stage(), labels_stage(), best_case_stage(), train_stage(),
          calibrate_stage(), draw_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

def main() -> None:
    refuse_cpu_training_env()  # owner rule 2026-11-18: refused before any stage
    PIPE.main()


if __name__ == "__main__":
    main()
