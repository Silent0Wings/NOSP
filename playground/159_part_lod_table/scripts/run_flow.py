"""
Idea 159 - a level of detail per mesh part, answered from a TABLE built ahead of time (a variant of idea 154, whose live
network was 7 times slower than the distance rule and is at rest). Plan: .ignore/implementation/plan_part_lod_table.md.

NO NETWORK runs in this idea. Labels are fitted by the tool's error table (exact, on the GPU); the table is merged from
the labels on the CPU; at run time the camera's row is looked up on the CPU (timed, inside the frame) and the row's levels
go to the GPU as one word offset. The distance rule (the strongest baseline, the same GPU path) and the whole mesh are the
baselines. The best case (the labels of the held-out views themselves) is measured first.

Reuse. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85, 89, 92, 93);
nothing of theirs is edited. Used: idea 87's gpu_core (G), idea 93's pooled_core (P), idea 56's bootstrap draws (K), idea
73's CI constants (BAR), idea 92's draws check (B92), idea 95's mesh_source (MS) and size_core (Z).

    source      the pins and the recorded outputs of idea 96 (inputs, check) and idea 95 (prepare, costs), read, not re-run
    tool        this idea's tool at its pin, then --self-check and --gpu-check (the select pass and the indirect draw)
    poses       per mesh and seed: label poses over the WHOLE sphere, the top cap included, never within guard_deg of a
                held-out view. The seed is the phase of the lattice (there is no network to seed)
    estimate    quick: the planned seconds of every stage, printed before anything runs. Full: the seconds of a completed
                quick run scaled to the full sizes; with no completed quick run the full run stops here with a message;
                over hours_limit it is BLOCKED (and says so loudly)
    labels      per mesh: the tool's error table on the training poses, the cap views and each seed's label poses; the margin
                labels; the distance rule fitted on idea 95's training views at the 40 dB budget (idea 154's, unchanged);
                the best-case levels of the cap views (their own margin labels, an oracle)
    table       per mesh and seed: the table of 36 directions x 3 distance bands (per row the finest level of its label
                poses, the never-drop rule, empty rows filled from the nearest filled row, counted); coverage reported
    best_case   THE FIRST MEASUREMENT: full, full_b, the distance rule and the best-case levels on the cap views. If on
                any tier it is not faster than the distance rule, or more than 10 % of its views are below 40 dB, the full
                run stops here with FAIL and that finding
    draw        per mesh: the tool with every table arm (one per seed), the distance rule and the best case; the table's
                row chosen on the GPU's lookup is checked against the numpy lookup; GPU levels checked against the numpy rule
    score       per tier: frame time per view (max(GPU, CPU without the lookup) + lookup), the 40 dB floor, the pooled A/A
                control, the pooled worst-seed medians and the joint CI; the sum of the parts, holes and PSNR reported
    summary     gate_summary.md, then the gate: DECLARED by the owner 2026-11-18 (item 138; configs/part_lod_table.json gate.declared
                true): the verdict is decided by GATE_SPEC; the whole mesh is reported only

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

import table_core as Q  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "part_lod_table.json").read_text(encoding="utf-8"))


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
DRAW_EXTRA_COLUMNS = ("psnr_db", "triangles", "level_counts", "decide_median_ns", "cpu_ns", "lookup_ns", "lookup_raw_ns",
                      "table_row")
STAGE_NAMES = ["source", "tool", "poses", "estimate", "labels", "table", "best_case", "draw", "score", "summary"]
RULE_ARM = "distance"
BEST_ARM = "best_case"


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
    """PREFIX_draw.csv of this idea's tool: idea 92's columns plus the table's: psnr_db, triangles, level_counts,
    decide_median_ns, cpu_ns, lookup_ns, lookup_raw_ns, table_row. (header, rows); the columns are checked."""
    with open(path, newline="", encoding="utf-8") as f:
        header, body = G.split_header(f.read().splitlines())
    reader = csv.DictReader(body)
    want = (*G.DRAW_COLUMNS, *DRAW_EXTRA_COLUMNS)
    if tuple(reader.fieldnames or ()) != want:
        raise fc.StepFailed(f"{path}: columns {list(reader.fieldnames or [])} are not {list(want)}")
    rows = [{"view": int(r["view"]), "entry": int(r["entry"]), "arm": r["arm"], "kept_triangles": int(r["kept_triangles"]),
             "median_ns": float(r["median_ns"]), "min_ns": float(r["min_ns"]), "psnr_db": float(r["psnr_db"]),
             "decide_median_ns": float(r["decide_median_ns"]), "cpu_ns": float(r["cpu_ns"]),
             "lookup_ns": float(r["lookup_ns"]), "lookup_raw_ns": float(r["lookup_raw_ns"]),
             "table_row": int(r["table_row"])} for r in reader]
    return header, rows


def _pin_check(pins: Dict[str, str]) -> None:
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/part_lod_table.json): " + ", ".join(sorted(unpinned)))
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


def _seed_key(s: Any) -> str:
    return str(int(s))


def _table_arm(s: Any) -> str:
    return f"table_seed{int(s)}"


def _tier_of(ctx: Context, m: str) -> str:
    return str(ctx.out["meshes"][m]["tier"])


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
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
            raise Incomplete(f"configs/part_lod_table.json tool_sha256 is empty; pin {CFG['tool']}")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        fc.run([TOOL, "--self-check"], log=ctx.stage_dir / "self_check.log")
        fc.run([TOOL, "--gpu-check"], log=ctx.stage_dir / "gpu_check.log")
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, ctx.stage_dir / "self_check.log"),
                "gpu_check_log": _rel(ctx, ctx.stage_dir / "gpu_check.log")}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, its --self-check and its --gpu-check")


def poses_stage() -> Stage:
    """Per mesh and seed: label poses over the whole sphere (the top cap included), never within guard_deg of a held-out
    view. Their CSV is the labels stage's input. The seed is the phase of the lattice."""
    def fn(ctx: Context):
        bind(ctx)
        seeds = [int(s) for s in ctx.p["seeds"]]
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
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            per_seed: Dict[str, Any] = {}
            for s in seeds:
                sphere = Q.sphere_label_poses(rig, eye[cap_rows], eye[np.concatenate([train_rows, cap_rows])],
                                              per_shell=int(ctx.p["extra_per_shell"]), guard_deg=float(CFG["cap_guard_deg"]),
                                              phase=Q.seed_phase(s))
                if sphere["positions"].shape[0] == 0:
                    raise Incomplete(f"{m} seed {s}: no label pose survives the cap guard")
                path = folder / f"label_poses_seed{s}.csv"
                path.write_text(Q.poses_csv_text(sphere["positions"], rig, float(info["fovy"]),
                                                 f"idea 159 label poses of {m}, seed {s}: "
                                                 f"{sphere['positions'].shape[0]} rows, the whole sphere"), encoding="utf-8")
                per_seed[_seed_key(s)] = {"poses": _rel(ctx, path), "count": int(sphere["positions"].shape[0]),
                                          "phase_rad": float(Q.seed_phase(s)), "shells": sphere["shells"],
                                          "kept_share": float(sphere["kept_share"]),
                                          "min_cap_angle_deg": float(sphere["min_cap_angle_deg"]),
                                          "top_cap_share": float(sphere["top_cap_share"])}
                print(f"  {m} seed {s}: {sphere['positions'].shape[0]} label poses over the sphere "
                      f"({100.0 * sphere['top_cap_share']:.1f} % in the top cap; nearest held-out direction "
                      f"{sphere['min_cap_angle_deg']:.1f} deg)")
            out[m] = {"seeds": per_seed, "train": int(train_rows.size), "cap": int(cap_rows.size),
                      "train_rows": [int(v) for v in train_rows], "cap_rows": [int(v) for v in cap_rows],
                      "direction_id": [int(v) for v in np.asarray(data.direction_id, np.int64)[cap_rows]]}
        return {"poses": out}
    return Stage("poses", guarded(fn), "per mesh and seed: label poses over the whole sphere, never near a held-out view")


def _planned(ctx: Context, work: Dict[str, float]) -> Dict[str, float]:
    """The quick run's planned seconds per stage: its sizes x the config's quick_planning rates (never measured)."""
    rates = CFG["quick_planning"]
    order = ctx.out["order"]
    triangles = sum(int(ctx.out["meshes"][m]["triangles"]) for m in order)
    per_frame = float(rates["frame_triangle_s"]) * triangles
    return {"labels": work["labels"] * float(rates["render_s"]),
            "table": work["table"] * float(rates["table_pose_s"]),
            "best_case": work["best_case"] * per_frame * int(CFG["draws"]),
            "draw": work["draw"] * per_frame * int(CFG["draws"])}


def estimate_stage() -> Stage:
    """Rule section 14 and the owner's rule of 2026-11-18: quick run: the planned seconds printed before anything runs;
    full run: the seconds of a completed quick run scaled to the full sizes, else the full run stops here. A full run
    estimated over hours_limit (3 h) is BLOCKED, and the message says so."""
    def fn(ctx: Context):
        seeds = len(ctx.p["seeds"])
        order = ctx.out["order"]
        poses = ctx.out["poses"]
        rounds = int(CFG["warmup"]) + int(ctx.p["repeats"])
        cap_views = sum(poses[m]["cap"] for m in order)
        label_poses = sum(poses[m]["train"] + poses[m]["seeds"][_seed_key(s)]["count"] + poses[m]["cap"]
                          for m in order for s in ctx.p["seeds"])
        triangles_mean = float(np.mean([ctx.out["meshes"][m]["triangles"] for m in order]))
        units_best = 4                       # full, full_b, the distance rule, the best case
        # full, full_b, the rule, the best case, one table per seed; the decision alone of the rule and of each table
        units_draw = 4 + seeds + (1 + seeds)
        work = {"labels": 6.0 * float(label_poses),
                "table": float(label_poses),
                "best_case": float(cap_views * units_best * rounds),
                "draw": float(cap_views * units_draw * rounds)}
        path = ctx.stage_dir / "estimate.json"
        if ctx.mode == "quick":
            seconds = _planned(ctx, work)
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
        estimate = {"mode": ctx.mode, "work": work, "seconds": seconds, "basis": basis, "hours_known": hours,
                    "limit_hours": float(CFG["hours_limit"]), "triangles_mean": triangles_mean,
                    "network_at_run_time": "none", "device": {"labels": "GPU (error tables)", "table": "CPU (numpy merge)",
                                                              "best_case": "GPU (compute + indirect draw)",
                                                              "draw": "GPU (compute + indirect draw); CPU lookup, timed"}}
        ctx.metrics["estimated_hours_known"] = round(hours, 3)
        print("  stage      | work | seconds (estimate) | basis")
        for name in work:
            s = seconds[name]
            print(f"  {name:10s} | {work[name]:12.0f} | {(f'{s:.0f}' if np.isfinite(s) else 'unknown'):>18s} | {basis[name]}")
        minutes = 60.0 * hours
        if ctx.mode == "quick":
            print(f"  quick sizes: {minutes:.0f} min at the planning rates (not measured). The FULL-RUN minutes are scaled from "
                  "this quick run's recorded seconds when the full run starts")
        else:
            print(f"  FULL-RUN ESTIMATE: {minutes:.0f} min ({hours:.2f} h), scaled from the completed quick run; "
                  f"limit {60.0 * float(CFG['hours_limit']):.0f} min")
        print(f"  total {hours:.2f} h" + ("; PLANNED, the quick run has not run" if ctx.mode == "quick" else "")
              + f"; limit {float(CFG['hours_limit']):g} h for a full run")
        path.write_text(json.dumps({"estimate": estimate}, indent=1, default=float), encoding="utf-8")
        if ctx.mode == "full" and np.isfinite(hours) and hours > float(CFG["hours_limit"]):
            print(f"  LOUD: the estimated full run is {minutes:.0f} min, OVER 3 HOURS: it is blocked")
            raise Incomplete(f"BLOCKED: the estimated full run is {minutes:.0f} min ({hours:.1f} h), above the "
                             f"{float(CFG['hours_limit']):g} h limit (owner rule 2026-11-18: a full run starts only at 3 h or less)")
        return {"estimate": estimate, "estimate_work": work}
    return Stage("estimate", guarded(fn), "quick: the planned seconds before the run; full: the quick run's stage seconds "
                                          "scaled to the full sizes; no completed quick run stops a full run")


def _tool_labels(ctx: Context, m: str, info: Dict[str, Any], poses_csv: Path, rows: np.ndarray, tag: str, folder: Path,
                 groups: int) -> Tuple[Path, Path]:
    """The tool's --mode labels on `rows` of `poses_csv`. Returns (sse file (float32, V x G x 3), cover file (uint32,
    V x G)); the sizes and the row list are checked."""
    rows_file = folder / f"{tag}_view_rows.txt"
    rows_file.write_text("".join(f"{int(r)}\n" for r in rows), encoding="utf-8")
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


def labels_stage() -> Stage:
    """Per mesh: the tool's tables on idea 95's training poses, the cap views and each seed's label poses; the margin labels;
    the distance rule (fitted on the training views only, at the 40 dB budget, as idea 154's); the best-case levels of the
    cap views (their own margin labels, an oracle); and per seed the label set the table is merged from."""
    def fn(ctx: Context):
        bind(ctx)
        label_budget = _budget(float(CFG["label_psnr_db"]))
        floor_budget = _budget(float(CFG["psnr_min_db"]))
        seeds = [int(s) for s in ctx.p["seeds"]]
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
            sse_t, cov_t = _tool_labels(ctx, m, info, base_poses, train_rows, "train", folder, groups)
            sse_c, cov_c = _tool_labels(ctx, m, info, base_poses, cap_rows, "cap", folder, groups)
            tab_t = np.memmap(sse_t, np.float32, "r", shape=(train_rows.size, groups, 3))
            tab_c = np.memmap(sse_c, np.float32, "r", shape=(cap_rows.size, groups, 3))
            cover_t = np.memmap(cov_t, np.uint32, "r", shape=(train_rows.size, groups))
            cover_c = np.memmap(cov_c, np.uint32, "r", shape=(cap_rows.size, groups))
            level_train = Q.labels_margin(tab_t, cover_t, triangles, label_budget, kept=CFG["level_kept"])
            best_case = Q.labels_margin(tab_c, cover_c, triangles, label_budget, kept=CFG["level_kept"])
            eye, _ = read_poses(base_poses)
            thr = Q.fit_distance_rule(Q.group_distances(eye[train_rows], centroid), tab_t, triangles, floor_budget,
                                      kept=CFG["level_kept"], grid=int(CFG["distance_grid"]))
            distance_cap = Q.distance_levels(Q.group_distances(eye[cap_rows], centroid), (thr["t1"], thr["t2"]))
            if Q.full_mesh_arm(distance_cap):
                raise Incomplete(f"BLOCKED: the distance rule on {m} is the full mesh on every cap view (no level is chosen)")
            files = {"train_levels": folder / "labels_train.bin", "best_case": folder / "best_case.bin",
                     "visible": folder / "visible_cap.bin", "distance": folder / "distance_cap.bin"}
            level_train.tofile(files["train_levels"])
            best_case.tofile(files["best_case"])
            (np.asarray(cover_c) > 0).astype(np.uint8).tofile(files["visible"])
            distance_cap.tofile(files["distance"])
            per_seed: Dict[str, Any] = {}
            for s in seeds:
                lab_path = ctx.root / pz["seeds"][_seed_key(s)]["poses"]
                lab_poses = np.arange(int(pz["seeds"][_seed_key(s)]["count"]), dtype=np.int64)
                sse_s, cov_s = _tool_labels(ctx, m, info, lab_path, lab_poses, f"seed{s}", folder, groups)
                tab_s = np.memmap(sse_s, np.float32, "r", shape=(lab_poses.size, groups, 3))
                cover_s = np.memmap(cov_s, np.uint32, "r", shape=(lab_poses.size, groups))
                level_s = Q.labels_margin(tab_s, cover_s, triangles, label_budget, kept=CFG["level_kept"])
                eye_s, _ = read_poses(lab_path)
                cams = np.concatenate([eye[train_rows], eye_s[lab_poses]])
                levels = np.concatenate([level_train, level_s]).astype(np.uint8)
                visible = (np.concatenate([np.asarray(cover_t), np.asarray(cover_s)]) > 0).any(axis=0)
                if visible.size != groups or levels.shape != (cams.shape[0], groups):
                    raise fc.StepFailed(f"{m} seed {s}: the label set does not fit ({levels.shape}, {cams.shape}, {visible.size})")
                dropped_visible = int(((levels == Q.DROPPED) & (np.concatenate([np.asarray(cover_t), np.asarray(cover_s)]) > 0)).sum())
                if dropped_visible:
                    raise fc.StepFailed(f"{m} seed {s}: the labels drop a visible group; labels_margin must never do that")
                lv_file = folder / f"label_levels_seed{s}.bin"
                cam_file = folder / f"label_cameras_seed{s}.npy"
                vis_file = folder / f"label_visible_seed{s}.npy"
                levels.tofile(lv_file)
                np.save(cam_file, cams)
                np.save(vis_file, visible)
                per_seed[_seed_key(s)] = {"levels": _rel(ctx, lv_file), "cameras": _rel(ctx, cam_file),
                                          "visible": _rel(ctx, vis_file), "label_poses": int(cams.shape[0]),
                                          "sphere_poses": int(lab_poses.size), "sse_sphere": _rel(ctx, sse_s),
                                          "cover_sphere": _rel(ctx, cov_s), "visible_groups": int(visible.sum())}
            labels[m] = {"groups": groups, "triangles": int(triangles.sum()), "views": int(cap_rows.size),
                         **{k: _rel(ctx, v) for k, v in files.items()}, "seeds": per_seed,
                         "sse_train": _rel(ctx, sse_t), "sse_cap": _rel(ctx, sse_c),
                         "cover_train": _rel(ctx, cov_t), "cover_cap": _rel(ctx, cov_c),
                         "label_budget": label_budget, "floor_budget": floor_budget,
                         "thresholds": {"t1": float(thr["t1"]), "t2": float(thr["t2"]),
                                        "removed_triangles": float(thr["removed_triangles"]),
                                        "feasible_pairs": int(thr["feasible_pairs"])},
                         "train_level_shares": Q.level_shares(level_train), "best_case_shares": Q.level_shares(best_case),
                         "distance_shares": Q.level_shares(distance_cap),
                         "visible_share_cap": float((np.asarray(cover_c) > 0).mean())}
            print(f"  {m}: {train_rows.size} training poses, {cap_rows.size} cap views, {groups} groups; "
                  f"distance rule t1 {thr['t1']:.6g}, t2 {thr['t2']:.6g}; label poses per seed "
                  + ", ".join(f"{v['label_poses']}" for v in per_seed.values()))
        return {"labels": labels}
    return Stage("labels", guarded(fn), "per mesh: the tool's tables, the margin labels (no visible group dropped), the "
                                        "distance rule, the best-case levels, the label set of each seed")


def table_stage() -> Stage:
    """Per mesh and seed: the table (36 directions x 3 distance bands, the finest level of each row's label poses, the
    never-drop rule, empty rows filled from the nearest filled row) and its index file. Held-out views are not used."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        tables: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, lab = ctx.out["meshes"][m], ctx.out["labels"][m]
            groups = int(lab["groups"])
            rig = np.asarray(info["rig_centre"], np.float64)
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            dirs = Q.fibonacci_directions()
            per_seed: Dict[str, Any] = {}
            for s in seeds:
                rec = lab["seeds"][_seed_key(s)]
                cams = np.load(ctx.root / rec["cameras"])
                visible = np.load(ctx.root / rec["visible"]).astype(bool)
                levels = np.fromfile(ctx.root / rec["levels"], np.uint8).reshape(cams.shape[0], groups)
                e1, e2 = Q.band_edges(np.linalg.norm(cams - rig, axis=1))
                res = Q.merge_table(levels, cams, rig, dirs, e1, e2, visible)
                table_path = folder / f"table_seed{s}.bin"
                res["table"].astype(np.uint8).tofile(table_path)
                index_path = folder / f"table_seed{s}.bin.index"
                index_path.write_text(Q.index_text(dirs, e1, e2, Q.TABLE_ROWS, groups), encoding="utf-8")
                ppr = res["poses_per_row"]
                top = (cams - rig)[:, 1] / np.maximum(np.linalg.norm(cams - rig, axis=1), 1e-12) > Q.TOP_CAP_Y
                top_rows = np.unique(Q.row_of_poses(cams[top], rig, dirs, e1, e2)) if top.any() else np.zeros(0, np.int64)
                per_seed[_seed_key(s)] = {"table": _rel(ctx, table_path), "index": _rel(ctx, index_path), "e1": e1, "e2": e2,
                                          "rows": int(Q.TABLE_ROWS), "groups": groups, "label_poses": int(cams.shape[0]),
                                          "filled_rows": res["filled"], "empty_rows": res["empty_rows"],
                                          "fallback_rows": res["empty_rows"],
                                          "poses_per_row_min": int(ppr[ppr > 0].min()) if res["filled"] else 0,
                                          "poses_per_row_median": float(np.median(ppr[ppr > 0])) if res["filled"] else 0.0,
                                          "poses_per_row_max": int(ppr.max()),
                                          "top_cap_poses": int(top.sum()), "top_cap_rows": int(top_rows.size),
                                          "never_drop_cells": int(res["never_drop_changed"]),
                                          "visible_groups": int(res["visible_groups"]),
                                          "level_shares": Q.level_shares(res["table"])}
                print(f"  {m} seed {s}: table {Q.TABLE_ROWS} rows x {groups} parts; {res['filled']} rows filled, "
                      f"{res['empty_rows']} empty (filled from the nearest row); never-drop changed "
                      f"{res['never_drop_changed']} cells; top-cap label poses {int(top.sum())}")
            tables[m] = {"seeds": per_seed, "directions": Q.TABLE_DIRECTIONS, "bands": Q.TABLE_BANDS}
        return {"tables": tables}
    return Stage("table", guarded(fn), "per mesh and seed: the table of 36 directions x 3 distance bands, its never-drop "
                                        "rule and coverage; no network, no held-out view used")


def _draw(ctx: Context, m: str, folder: Path, arm_args: Sequence[str], names: Sequence[str]) -> Tuple[Dict[str, str], List[Dict[str, Any]], Path]:
    """One timed run of the tool on a mesh's cap views with the given arms. Header and rows checked. Returns
    (header, rows, prefix)."""
    problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
    if problem:
        raise Incomplete(f"{m}: {problem}")
    info, pz = ctx.out["meshes"][m], ctx.out["poses"][m]
    folder.mkdir(parents=True, exist_ok=True)
    cap = pz["cap_rows"]
    rows_file = folder / "view_rows.txt"
    rows_file.write_text("".join(f"{int(r)}\n" for r in cap), encoding="utf-8")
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


def _frame_rows(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Copies of the rows whose median_ns is the frame time (winner 145's rule, the lookup included) and whose
    frame_sum_ns is the sum of the parts. The floor then charges its whole-mesh frame through psnr_floor_rows."""
    out = []
    for r in rows:
        new = dict(r)
        f = Q.frame_ns(np.array([r["median_ns"]]), np.array([r["cpu_ns"]]), np.array([r["lookup_raw_ns"]]),
                       np.array([r["lookup_ns"]]))[0]
        new["frame_sum_ns"] = float(Q.sum_ns(np.array([r["median_ns"]]), np.array([r["cpu_ns"]]),
                                             np.array([r["lookup_raw_ns"]]), np.array([r["lookup_ns"]]))[0])
        new["median_ns"] = float(f)
        out.append(new)
    return out


def _table_row_check(ctx: Context, m: str, rows: Sequence[Dict[str, Any]], seeds: Sequence[int]) -> int:
    """The tool's table row for each view against the numpy lookup (the same arithmetic). Returns the number of
    disagreements; any is a StepFailed by the caller."""
    info, pz, tab = ctx.out["meshes"][m], ctx.out["poses"][m], ctx.out["tables"][m]
    eye, _ = read_poses(MS.measured_dir(m) / "poses.csv")
    rig = np.asarray(info["rig_centre"], np.float64)
    dirs = Q.fibonacci_directions()
    cap = np.asarray(pz["cap_rows"], np.int64)
    bad = 0
    for s in seeds:
        rec = tab["seeds"][_seed_key(s)]
        want = Q.row_of_poses(eye[cap], rig, dirs, rec["e1"], rec["e2"])
        got = {int(r["view"]): int(r["table_row"]) for r in rows if r["arm"] == _table_arm(s)}
        bad += sum(1 for v, w in zip(cap.tolist(), want.tolist()) if got.get(int(v)) != int(w))
    return bad


def best_case_stage() -> Stage:
    """The first measurement of the flow (owner, 2026-11-18 item 121, as idea 154): the margin labels themselves, drawn on
    the held-out views by the same GPU path, against the distance rule and the whole mesh. If the best case has no room,
    no table can (the table can only be as good as its labels)."""
    def fn(ctx: Context):
        bind(ctx)
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        names = [RULE_ARM, BEST_ARM]
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            lab, pz = ctx.out["labels"][m], ctx.out["poses"][m]
            thr = lab["thresholds"]
            folder = ctx.stage_dir / m
            header, rows, prefix = _draw(ctx, m, folder, ["--rule-arm", f"{RULE_ARM}={_num32(thr['t1'])}:{_num32(thr['t2'])}",
                                                         "--levels-arm", f"{BEST_ARM}={ctx.root / lab['best_case']}"], names)
            views, groups = int(lab["views"]), int(lab["groups"])
            given = np.fromfile(ctx.root / lab["best_case"], np.uint8).reshape(views, groups)
            if not np.array_equal(_gpu_levels(prefix, BEST_ARM, views, groups), given):
                raise fc.StepFailed(f"{m}: the best-case levels the GPU drew are not the levels given")
            rule_cpu = np.fromfile(ctx.root / lab["distance"], np.uint8).reshape(views, groups)
            rule_miss = Q.mismatch_share(_gpu_levels(prefix, RULE_ARM, views, groups), rule_cpu)
            if rule_miss > float(CFG["gpu_levels_mismatch_max"]):
                raise fc.StepFailed(f"{m}: the distance rule on the GPU differs from the numpy rule on "
                                    f"{100.0 * rule_miss:.3f} % of group-views")
            current = _frame_rows(rows)
            floored: Dict[str, int] = {}
            for a in names:
                current, floored[a] = Q.psnr_floor_rows(current, [a], "full", float(CFG["psnr_min_db"]))
            directions = np.asarray(pz["direction_id"], np.int64)
            sums[m] = {a: P.direction_sums(G.series(current, a, pz["cap_rows"]), directions, ids) for a in [*FULL_ARMS, *names]}
            psnr = {a: [float(r["psnr_db"]) for r in rows if r["arm"] == a] for a in names}
            per_mesh[m] = {"draw": _rel(ctx, Path(f"{prefix}_draw.csv")), "views": views, "floored": floored,
                           "floored_share": {a: floored[a] / views for a in names},
                           "psnr_db_min": {a: float(np.min(psnr[a])) for a in names},
                           "rule_gpu_mismatch_share": rule_miss,
                           "ratio_vs_distance": float(sums[m][BEST_ARM].sum() / sums[m][RULE_ARM].sum()),
                           "ratio_vs_full": float(sums[m][BEST_ARM].sum() / sums[m]["full"].sum())}
            print(f"  {m}: best case / distance {_f(per_mesh[m]['ratio_vs_distance'])}, / full "
                  f"{_f(per_mesh[m]['ratio_vs_full'])}; {floored[BEST_ARM]} of {views} best-case views under the floor")
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        tiers: Dict[str, Any] = {}
        problems: List[str] = []
        for tier, meshes in _tiers(ctx).items():
            control = P.pooled_control({m: sums[m]["full_b"] for m in meshes}, {m: sums[m]["full"] for m in meshes}, draws,
                                       BAR.CI_LEVEL, float(CFG["aa_ratio_max"]), float(CFG["aa_half_width_max"]))
            views = sum(per_mesh[m]["views"] for m in meshes)
            tiers[tier] = {"meshes": meshes, "control": control,
                           "best_case_vs_distance": _pooled(sums, [BEST_ARM], RULE_ARM, meshes, draws),
                           "best_case_vs_full": _pooled(sums, [BEST_ARM], "full", meshes, draws),
                           "distance_vs_full": _pooled(sums, [RULE_ARM], "full", meshes, draws),
                           "floored_share": sum(per_mesh[m]["floored"][BEST_ARM] for m in meshes) / views}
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


def draw_stage() -> Stage:
    """Per mesh: the tool with every table arm (one per seed), the distance rule and the best case on the cap views. The
    table row the GPU's lookup chose must equal the numpy lookup on every view; the levels the GPU drew must equal the
    table's row (checked in the tool) and the numpy distance rule (checked here)."""
    def fn(ctx: Context):
        bind(ctx)
        seeds = [int(s) for s in ctx.p["seeds"]]
        names = [RULE_ARM, *[_table_arm(s) for s in seeds], BEST_ARM]
        drawn: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            lab, tab = ctx.out["labels"][m], ctx.out["tables"][m]
            thr = lab["thresholds"]
            views, groups = int(lab["views"]), int(lab["groups"])
            arms: List[str] = ["--rule-arm", f"{RULE_ARM}={_num32(thr['t1'])}:{_num32(thr['t2'])}"]
            for s in seeds:
                arms += ["--table-arm", f"{_table_arm(s)}={ctx.root / tab['seeds'][_seed_key(s)]['table']}"]
            arms += ["--levels-arm", f"{BEST_ARM}={ctx.root / lab['best_case']}"]
            header, rows, prefix = _draw(ctx, m, ctx.stage_dir / m, arms, names)
            rule_cpu = np.fromfile(ctx.root / lab["distance"], np.uint8).reshape(views, groups)
            rule_miss = Q.mismatch_share(_gpu_levels(prefix, RULE_ARM, views, groups), rule_cpu)
            if rule_miss > float(CFG["gpu_levels_mismatch_max"]):
                raise fc.StepFailed(f"{m}: the distance rule on the GPU differs from the numpy rule on {100.0 * rule_miss:.3f} %")
            bad = _table_row_check(ctx, m, rows, seeds)
            if bad:
                raise fc.StepFailed(f"{m}: the table row the tool chose differs from the numpy lookup on {bad} view-seeds")
            drawn[m] = {"dir": _rel(ctx, ctx.stage_dir / m), "draw": _rel(ctx, Path(f"{prefix}_draw.csv")),
                        "prefix": _rel(ctx, prefix), "header": dict(header), "views": views,
                        "rule_gpu_mismatch_share": rule_miss, "table_row_mismatch": bad}
            print(f"  {m}: drawn on the GPU, {views} views, {len(seeds)} table arm(s); the table rows match the numpy "
                  f"lookup on every view; the distance rule differs on {100.0 * rule_miss:.4f} % of group-views")
        return {"drawn": drawn}
    return Stage("draw", guarded(fn), "per mesh: the tool with the table arms, the distance rule and the best case; the "
                                      "chosen rows and levels checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        tables = [_table_arm(s) for s in seeds]
        names = [RULE_ARM, *tables, BEST_ARM]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        arms = [*FULL_ARMS, *names]
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        lookups: Dict[str, Dict[str, List[float]]] = {}
        for mesh in order:
            info, drawn, lab, pz = ctx.out["meshes"][mesh], ctx.out["drawn"][mesh], ctx.out["labels"][mesh], ctx.out["poses"][mesh]
            _, rows = read_draw(ctx.root / drawn["draw"])
            views, groups = int(lab["views"]), int(lab["groups"])
            cap_rows, directions = pz["cap_rows"], np.asarray(pz["direction_id"], np.int64)
            current = _frame_rows(rows)
            floored: Dict[str, int] = {}
            for a in names:
                current, floored[a] = Q.psnr_floor_rows(current, [a], "full", float(CFG["psnr_min_db"]))
            sums[mesh] = {a: P.direction_sums(G.series(current, a, cap_rows), directions, ids) for a in arms}
            psnr = {a: [float(r["psnr_db"]) for r in rows if r["arm"] == a] for a in names}
            visible = np.fromfile(ctx.root / lab["visible"], np.uint8).reshape(views, groups).astype(bool)
            prefix = ctx.root / drawn["prefix"]
            chosen = {a: _gpu_levels(prefix, a, views, groups) for a in [RULE_ARM, BEST_ARM, *tables]}
            full_arms = [a for a in [RULE_ARM, *tables] if Q.full_mesh_arm(chosen[a])]
            if full_arms:
                problems.append(f"{mesh}: {', '.join(full_arms)} is the full mesh on every view (no level is chosen)")
            lookups[mesh] = {a: [float(r["lookup_ns"]) for r in rows if r["arm"] == a] for a in tables}
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"], "views": views,
                              "psnr_db_mean": {a: float(np.mean(psnr[a])) for a in names},
                              "psnr_db_min": {a: float(np.min(psnr[a])) for a in names},
                              "floored": floored, "floored_share": {a: floored[a] / views for a in names},
                              "holes": {a: Q.hole_shares(visible, chosen[a]) for a in [RULE_ARM, BEST_ARM, *tables]},
                              "level_shares": {a: Q.level_shares(chosen[a]) for a in [RULE_ARM, BEST_ARM, *tables]},
                              "frame_sum_ns": {a: float(np.sum([float(r["frame_sum_ns"]) for r in current if r["arm"] == a]))
                                               for a in names},
                              "worst_seed_ratio": max(float(sums[mesh][a].sum() / sums[mesh][RULE_ARM].sum()) for a in tables),
                              "table": ctx.out["tables"][mesh]["seeds"]}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        units: Dict[str, Any] = {}
        for unit, meshes in _tiers(ctx).items():
            control = P.pooled_control({m: sums[m]["full_b"] for m in meshes}, {m: sums[m]["full"] for m in meshes}, draws,
                                       BAR.CI_LEVEL, float(CFG["aa_ratio_max"]), float(CFG["aa_half_width_max"]))
            gate = _pooled(sums, tables, RULE_ARM, meshes, draws)
            vs_full = _pooled(sums, tables, "full", meshes, draws)
            # the 40 dB floor as a hard condition: the share of the tier's table views under 40 dB, worst seed
            # (the floored views are already charged the whole mesh's time in the frame sums above)
            floor_by_arm = {a: sum(per_mesh[m]["floored"][a] for m in meshes) / sum(per_mesh[m]["views"] for m in meshes)
                            for a in tables}
            floor_share = max(floor_by_arm.values())
            floor_min = min(per_mesh[m]["psnr_db_min"][a] for m in meshes for a in tables)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "vs_full": vs_full,
                           "floor_share": floor_share, "floor_share_by_seed": floor_by_arm, "floor_min_psnr_db": floor_min,
                           "reported": {a: _pooled(sums, [a], "full", meshes, draws) for a in [RULE_ARM, BEST_ARM, *tables]},
                           "table_over_best": _pooled(sums, tables, BEST_ARM, meshes, draws),
                           "lookup_ns": Q.percentiles([v for m in meshes for a in tables for v in lookups[m][a]])}
            ctx.metrics[f"median_ratio_vs_distance_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_distance_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"floor_share_{unit}"] = round(float(floor_share), 9)
            ctx.metrics[f"floor_min_psnr_db_{unit}"] = round(float(floor_min), 6)
            ctx.metrics[f"median_ratio_vs_full_{unit}"] = round(float(vs_full["median"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            print(f"  {unit}: table / distance {_f(gate['median'])} (CI upper {_f(gate['ci_upper'])}), views under 40 dB "
                  f"{100.0 * floor_share:.1f} % (lowest {floor_min:.2f} dB), table / full (reported) {_f(vs_full['median'])}, "
                  f"A/A {_f(control['median'])}")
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
    return Stage("score", guarded(fn), "per tier: the frame time with the floor, the A/A control, the pooled worst-seed "
                                       "medians and the joint CI; the sum of the parts, lookup, holes and PSNR reported")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        tables = [_table_arm(s) for s in seeds]
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        best = json.loads((ctx.root / ctx.out["best_case"]["file"]).read_text(encoding="utf-8"))
        rows = []
        for unit, u in units.items():
            values = (u["gate"]["median"], u["gate"]["ci_upper"], u["floor_share"], u["floor_min_psnr_db"], u["vs_full"]["median"])
            if not all(np.isfinite(v) for v in values):
                raise fc.StepFailed(f"{unit}: a pooled statistic is not finite; no verdict is read from it")
            rows.append(Q.tier_row(unit, values[0], values[1], values[2], values[3], values[4]))
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        title = "DECLARED" if CFG["gate"]["declared"] else "NOT DECLARED"
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run) - {title}", "", f"gate: {GATE}", "", f"{DECLARED}.",
                 "", f"Result against the gate: {result.verdict}, {result.passed}/{result.total} tiers pass "
                 f"({result.detail}).", "",
                 "| tier | meshes | table / distance (pooled, worst seed) | CI upper | views under 40 dB (worst seed) | "
                 "lowest PSNR | gate | reported: table / full | A/A | A/A half-width |",
                 "|---|---:|---:|---:|---:|---:|---|---:|---:|---:|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_upper'])} | "
                         f"{100.0 * u['floor_share']:.2f} % | {u['floor_min_psnr_db']:.2f} dB | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} | {_f(u['vs_full']['median'])} | "
                         f"{_f(c['median'])} | {100.0 * c['half_width']:.3f} % |")
        lines += ["", "## The lookup and the parts of the frame (reported)", "",
                  "| tier | lookup p50 (ns) | p95 | p99 (per view median of the per-frame lookup) | table / best case |",
                  "|---|---:|---:|---:|---:|"]
        for unit, u in units.items():
            lk = u["lookup_ns"]
            lines.append(f"| {unit} | {lk['p50']:.1f} | {lk['p95']:.1f} | {lk['p99']:.1f} | {_f(u['table_over_best']['median'])} |")
        lines += ["", "## Per tier, every arm against the whole mesh (reported)", "",
                  "| tier | " + " | ".join(f"{a} / full" for a in [RULE_ARM, BEST_ARM, *tables]) + " |",
                  "|---|" + "---:|" * (2 + len(tables))]
        for unit, u in units.items():
            lines.append(f"| {unit} | " + " | ".join(_f(u["reported"][a]["median"]) for a in [RULE_ARM, BEST_ARM, *tables]) + " |")
        lines += ["", "## Best case, measured first (the margin labels drawn on the same views; reported)", "",
                  "| tier | best case / distance | best case / full | distance / full | best-case views under 40 dB |",
                  "|---|---:|---:|---:|---:|"]
        for tier, t in best["tiers"].items():
            lines.append(f"| {tier} | {_f(t['best_case_vs_distance']['median'])} | {_f(t['best_case_vs_full']['median'])} | "
                         f"{_f(t['distance_vs_full']['median'])} | {100.0 * t['floored_share']:.1f} % |")
        lines += ["", "## Per mesh (reported, never gated; holes are counted, never pass / fail)", "",
                  "| mesh | tier | cap views | PSNR mean, distance | PSNR mean, table | PSNR min, table | views floored, table | "
                  "holes, table (pooled / worst view) | table coverage: filled rows, empty, top-cap rows (seed) | worst-seed ratio |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---|---:|"]
        for m, s in per_mesh.items():
            floor_share = sum(s["floored"][a] for a in tables) / (len(tables) * s["views"])
            h = max((s["holes"][a] for a in tables), key=lambda x: x["pooled"])
            cov = "; ".join(f"seed {k}: {v['filled_rows']}, {v['empty_rows']}, {v['top_cap_rows']}"
                            for k, v in s["table"].items())
            lines.append(f"| {m} | {s['tier']} | {s['views']} | {s['psnr_db_mean'][RULE_ARM]:.2f} | "
                         f"{np.mean([s['psnr_db_mean'][a] for a in tables]):.2f} | "
                         f"{min(s['psnr_db_min'][a] for a in tables):.2f} | {100.0 * floor_share:.1f} % | "
                         f"{h['pooled']:.4f} / {h['worst_view']:.4f} | {cov} | {_f(s['worst_seed_ratio'])} |")
        est = ctx.out["estimate"]
        head = ["", "## Headline (reported, never gated)", ""]
        for unit, u in units.items():
            head.append(f"- {unit}: table / distance rule {_f(u['gate']['median'])} (CI upper {_f(u['gate']['ci_upper'])}); "
                        f"lookup p50 {u['lookup_ns']['p50']:.1f} ns, p95 {u['lookup_ns']['p95']:.1f} ns")
        for tier, t in best["tiers"].items():
            head.append(f"- {tier}: best-case views under the 40 dB floor {100.0 * t['floored_share']:.1f} % (limit "
                        f"{100.0 * float(CFG['best_case_floored_max']):.0f} %)")
        lines += head + [""]
        lines += ["", "## What this does not say", "",
                  "- No network runs at run time. The labels and the table come from the tool's error tables and the CPU merge.",
                  "- One view is timed 512 frames back to back; one draw per frame per mesh; one laptop's GPU (RTX 3080 Laptop).",
                  "- The best-case arm and the levels arm upload their levels before the timing: they are not methods.",
                  "- The table's 'seed' is the phase of the label poses' sphere lattice (there is no network to seed).",
                  f"- Estimated time before the run: {est['hours_known']:.2f} h of the stages with a reference "
                  f"(limit {est['limit_hours']:g} h).",
                  f"- Quick runs time one real tier mesh ({CFG['quick_mesh']}), one seed and {CFG['quick_repeats']} timed "
                  "rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        if not CFG["gate"]["declared"]:
            raise Incomplete("gate not declared: the report is written (" + report.relative_to(ctx.root).as_posix() +
                             "); the gate is not declared in configs/part_lod_table.json (gate.declared false)")
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md, then the gate: INCOMPLETE \"gate not declared\" until the owner declares it")


PARAMS = Params(
    common=dict(config=CFG,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in _pinned_paths()}),
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=[int(s) for s in CFG["seeds"]], repeats=int(CFG["repeats"]),
              extra_per_shell=int(CFG["extra_per_shell"])),
    quick=dict(mesh_names=[CFG["quick_mesh"]], units=[CFG["quick_mesh"]], expected_units=1,
               seeds=[int(s) for s in CFG["quick_seeds"]], repeats=int(CFG["quick_repeats"]),
               extra_per_shell=int(CFG["quick_extra_per_shell"])),
)

STAGES = [source_stage(), tool_stage(), poses_stage(), estimate_stage(), labels_stage(), table_stage(), best_case_stage(),
          draw_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)


def main() -> None:
    PIPE.main()


if __name__ == "__main__":
    main()
