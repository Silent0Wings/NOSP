"""
Idea 110 - learned batching of tree nodes per camera region (third redesign, 2026-11-13): the frame cost of the draws of a
learned cut against the best fixed depth's draws, on idea 96's 9 merged meshes, on idea 89's held-out far cap views of the
distance shells where a cut beats the root. A draw is one tree node (or leaf) and one material; it draws every group under the
node with that material, hidden ones included. Plan: .ignore/implementation/plan_learned_node_batching.md.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85, 89,
92 and 93); idea 100's node_core (build_tree, camera_features) and train_nodes (the MLP, ONNX export, predict_keep) are loaded
by path. Used from them: idea 87's gpu_core (G), idea 93's pooled_core (P), idea 56's bootstrap draws (K, through idea 92),
idea 73's CI constants (BAR), idea 95's configs/size_tiers.json (CFG95).

    source      the pins (idea 96's, idea 95's prepare, idea 100's label files and state.json), read, not re-run
    tool        idea 110's tool at its pin, then --self-check
    tree        per mesh, idea 100's build_tree over idea 95's groups.csv
    calibrate   per mesh: the pass time of the cuts of a grid of depths on a few training views; fit time = a draws + b triangles
    train       per mesh: the fitted cost, the best fixed depth d (fitted, training views), the qualifying shells (decided here,
                before any training), then idea 100's MLP per seed on the cost-optimal cut labels
    near        per mesh: the measured frame cost of d-1, d, d+1 on the calibration views; the baseline is the measured best
    batches     per mesh, on the qualifying shells' cap views: the baseline's, the depth-0 and the learned draw files (the guard)
    timing      per mesh: the tool with arms fixed, fixed_b (A/A), depth0 and learned_seedS, on the gate views
    score       per tier: the pooled A/A control, the pooled worst-seed median of learned / baseline (frame cost, max of CPU
                and GPU per pass), the ablations and the unearned check
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import importlib.util
import json
import shutil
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

import learned_node_batching_core as C  # noqa: E402  (this idea's gate, cost model, shells and rules)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "learned_node_batching.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name. A pin mismatch is not an import error (--list and --describe-gate
    still work): the source stage, which runs first, ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


F96 = _load("idea96_flow", CFG["idea96_flow"])
N100 = _load("idea100_nodes", CFG["idea100_nodes"])
T100 = _load("idea100_train", CFG["idea100_train"])
F95, F93, F92, G, Z = F96.F95, F96.F93, F96.F92, F96.G, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json, as idea 96 drew with it

ROOT_ARM = C.ROOT_ARM
LEAF_ARM = C.LEAF_ARM
FIXED_ARM = C.FIXED_ARM
FIXED_B_ARM = C.FIXED_B_ARM
GATE = C.GATE
DECLARED = C.DECLARED
GATE_SPEC = C.GATE_SPEC
FAR_SHELLS = [int(s) for s in CFG95["far_shell_indices"]]

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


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


def _pinned_digest(rel: str) -> str:
    path = fc.REPO / rel
    return fc.sha256_file(path) if path.is_file() else ""


def read_groups(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """(centroid (G, 3), triangles (G,)) of idea 79's groups.csv. The group column must count 0..G-1 in order."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise fc.StepFailed(f"{path} has no groups")
    if [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise fc.StepFailed(f"{path}: the group column is not 0..G-1 in order")
    centroid = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
    triangles = np.asarray([int(r["triangles"]) for r in rows], np.int64)
    return centroid, triangles


def read_positions(path: Path) -> np.ndarray:
    """(rows, 3) camera positions (px, py, pz) of a poses.csv, indexed by its `index` column (comment lines skipped)."""
    with open(path, encoding="utf-8", newline="") as f:
        lines = [line for line in f if not line.startswith("#")]
    rows = list(csv.DictReader(lines))
    if not rows:
        raise fc.StepFailed(f"{path} has no pose rows")
    index = np.asarray([int(r["index"]) for r in rows], np.int64)
    eye = np.asarray([[float(r["px"]), float(r["py"]), float(r["pz"])] for r in rows], np.float64)
    out = np.zeros((int(index.max()) + 1, 3), np.float64)
    out[index] = eye
    return out


def read_rows(path: Path) -> np.ndarray:
    """The pose row numbers of a rows file (one per line, or whitespace separated)."""
    return np.asarray([int(x) for x in Path(path).read_text(encoding="utf-8").split()], np.int64)


def write_rows(path: Path, rows: Any) -> Path:
    """The tool's --view-rows file: one pose row number per line, no header."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{int(r)}\n" for r in rows), encoding="utf-8")
    return path


def read_visible(path: Path, views: int, groups: int) -> np.ndarray:
    """(views, groups) bool: idea 100's visible-group labels (uint8, rows x G), size checked."""
    want = int(views) * int(groups)
    if Path(path).stat().st_size != want:
        raise fc.StepFailed(f"{path.name} is {Path(path).stat().st_size} bytes, expected {views} x {groups}")
    return np.fromfile(path, np.uint8).reshape(int(views), int(groups)).astype(bool)


def read_tool_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_draw.csv: (header, rows) with the columns of C.DRAW_COLUMNS, exactly. idea 87's split_header reads the '#' lines."""
    with open(path, newline="", encoding="utf-8") as f:
        header, body = G.split_header(f.read().splitlines())
    reader = csv.DictReader(body)
    if tuple(reader.fieldnames or ()) != C.DRAW_COLUMNS:
        raise fc.StepFailed(f"{path.name}: columns {list(reader.fieldnames or [])} are not {list(C.DRAW_COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    for r in reader:
        rows.append({"view": int(r["view"]), "arm": r["arm"], "kept_triangles": int(r["kept_triangles"]),
                     "draw_calls": int(r["draw_calls"]), "median_ns": float(r["median_ns"]),
                     "min_ns": float(r["min_ns"]), "cpu_ns_median": float(r["cpu_ns_median"])})
    return header, rows


def pass_time(rows: List[Dict[str, Any]], arm: str, views: List[int]) -> np.ndarray:
    """Per view, the pass time of one arm: the larger of the GPU median and the CPU submission median (not their sum)."""
    return np.maximum(G.series(rows, arm, views, "median_ns"), G.series(rows, arm, views, "cpu_ns_median"))


def _tree(ctx: Context, m: str) -> C.Tree:
    """The mesh's tree with its material split and group triangles (idea 100's build_tree over idea 95's groups)."""
    info = ctx.out["meshes"][m]
    _, tris = read_groups(fc.REPO / info["groups"])
    with np.load(ctx.root / ctx.out["trees"][m]["file"]) as z:
        left, right, group = np.asarray(z["left"]), np.asarray(z["right"]), np.asarray(z["group"])
    groups = int(ctx.out["trees"][m]["groups"])
    material = C.split_materials(groups, int(CFG["materials"]), int(CFG["materials_seed"]))
    return C.Tree(left, right, group, material, tris)


def _write_stream(path: Path, stream: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.ascontiguousarray(stream, np.int32).tofile(path)


def _label_rows(ctx: Context, m: str, name: str) -> np.ndarray:
    return read_rows(fc.REPO / ctx.out["labels"][m][f"rows_{name}"])


def _label_visible(ctx: Context, m: str, name: str, rows: np.ndarray, groups: int) -> np.ndarray:
    return read_visible(fc.REPO / ctx.out["labels"][m][f"visible_{name}"], rows.size, groups)


def run_tool(ctx: Context, mesh: str, info: Dict[str, Any], view_rows: List[int], arms: List[Tuple[str, Path]], folder: Path,
             tag: str, warmup: int, repeats: int) -> Dict[str, Any]:
    """One run of the tool on one mesh over the given pose rows, with the given draw-stream arms. The header and every
    (view, arm) row are checked, and the view column must be exactly the given rows."""
    folder.mkdir(parents=True, exist_ok=True)
    rows_list = [int(v) for v in view_rows]
    rows_file = write_rows(folder / f"{tag}_view_rows.txt", rows_list)
    prefix = folder / tag
    names = [n for n, _ in arms]
    tokens: List[str] = []
    for n, p in arms:
        tokens += ["--arm", f"{n}=batches:{p}"]
    groups = int(ctx.out["trees"][mesh]["groups"])
    args = [TOOL, *info["mesh_args"],
            *G.tool_arguments(rig_centre=info["rig_centre"], distances=info["distances"],
                              directions=CFG95["directions"], max_group=CFG95["max_group"], margin=CFG95["margin"],
                              poses=fc.REPO / info["poses"], view_rows=rows_file, out=prefix, width=CFG95["width"],
                              height=CFG95["height"], fovy=info["fovy"], warmup=int(warmup), repeats=int(repeats),
                              order_seed=int(CFG["order_seed"]), arms=tokens),
            "--views", str(len(rows_list)), "--groups", str(groups), "--draws", str(int(CFG["draws"]))]
    proc = fc.run(args, log=folder / f"{tag}_tool.log", ok_codes=(0, 3))
    if proc.returncode == 3:
        raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
    draw_path = Path(f"{prefix}_draw.csv")
    if not draw_path.is_file():
        raise fc.StepFailed(f"{mesh}: the tool wrote no {draw_path.name} (exit {proc.returncode})")
    header, rows = read_tool_csv(draw_path)
    problem = G.renderer_problem(header, CFG["renderer_required"])
    if problem:
        raise Incomplete(f"{mesh}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
    problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(warmup), repeats=int(repeats),
                                 allow_battery=bool(CFG["allow_battery"]))
    if str(header.get("draws")) != str(int(CFG["draws"])):
        problems.append(f"draws {header.get('draws')!r}, expected {int(CFG['draws'])}")
    if problems:
        raise fc.StepFailed(f"{mesh}: draw.csv header: " + "; ".join(problems))
    bad = C.rows_complete(((int(r["view"]), r["arm"]) for r in rows), rows_list, names)
    extra = sorted({int(r["view"]) for r in rows} - set(rows_list))
    if extra:
        bad.append(f"views {extra[:4]} are not the given rows")
    if bad:
        raise fc.StepFailed(f"{mesh}: draw.csv rows: " + "; ".join(bad))
    return {"dir": _rel(ctx, folder), "draw": _rel(ctx, draw_path), "header": dict(header), "rows": rows}


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run (inputs and check), idea 95's prepare stage (groups.csv, unit radius) and idea 100's label files
    and records: every pinned file checked, then their recorded outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        state100 = f"{run['idea100_root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG["pins"], state96: run["state_sha256"], state95: run["idea95_state_sha256"],
                state100: run["idea100_state_sha256"], **run["input_pins"], **run["group_pins"]}
        problems = _pin_problems(pins)
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        st100 = json.loads((fc.REPO / state100).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "check") if s not in st96] + [s for s in ("prepare",) if s not in st95] + \
                  [s for s in ("labels",) if s not in st100]
        if missing:
            raise Incomplete(f"idea 96's, idea 95's or idea 100's {ctx.mode} run lacks the stages {missing}")
        order = sorted(st96["inputs"]["outputs"]["order"])
        if order != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 has {order}, expected {sorted(ctx.p['mesh_names'])}")
        inputs96 = st96["inputs"]["outputs"]["meshes"]
        prep95 = st95["prepare"]["outputs"]["meshes"]
        labels100 = st100["labels"]["outputs"]["labels"]
        expected_groups = {(fc.REPO / run["idea95_root"] / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()
                           for m in order}
        if set(run["group_pins"]) != expected_groups:
            raise fc.StepFailed("the group_pins of configs/learned_node_batching.json do not name the groups.csv files of "
                                f"idea 95's prepare stage: expected {sorted(expected_groups)}")
        meshes: Dict[str, Any] = {}
        labels: Dict[str, Dict[str, Any]] = {}
        label_files = set()
        for m in order:
            e = inputs96[m]
            meshes[m] = {"triangles": int(e["triangles"]), "fovy": float(e["fovy"]), "tier": e["tier"],
                         "rig_centre": [float(v) for v in e["rig_centre"]],
                         "distances": [float(v) for v in e["distances"]], "mesh_args": [str(a) for a in e["mesh_args"]],
                         "poses": str(e["poses"]), "cap_far_rows": [int(v) for v in e["cap_far_rows"]],
                         "direction_id": [int(v) for v in e["direction_id"]],
                         "unit_radius": float(prep95[m]["unit_radius"]),
                         "groups": (fc.REPO / run["idea95_root"] / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()}
            rec = labels100.get(m)
            if rec is None:
                raise Incomplete(f"{m}: idea 100 has no label record")
            labels[m] = {k: f"{run['idea100_root']}/{rec[k]}" for k in ("visible_train", "rows_train", "visible_cap", "rows_cap")}
            labels[m].update({k: int(rec[k]) for k in ("count_train", "count_cap")})
            label_files.update(labels[m][k] for k in ("visible_train", "rows_train", "visible_cap", "rows_cap"))
        if set(run["label_pins"]) != label_files:
            raise fc.StepFailed("the label_pins of configs/learned_node_batching.json do not name the label files of idea 100's "
                                f"labels stage: expected {sorted(label_files)}")
        problems = _pin_problems(run["label_pins"])
        if problems:
            raise fc.StepFailed("pinned label files changed or are missing: " + "; ".join(problems))
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 100's label files pinned and read")
        return {"meshes": meshes, "order": order, "labels": labels,
                "direction_ids": [int(v) for v in st96["check"]["outputs"]["direction_ids"]],
                "hole_shares": st96["check"]["outputs"]["hole_shares"]}
    return Stage("source", guarded(fn), "the pins, idea 96's inputs and check, idea 95's groups and idea 100's label files, read")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/110_learned_node_batching/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/learned_node_batching.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "idea 110's tool at its pin, then its --self-check")


def tree_stage() -> Stage:
    """Idea 100's build_tree per mesh over idea 95's groups.csv, saved as an npz (left, right, group)."""
    def fn(ctx: Context):
        trees: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            centroid, tris = read_groups(fc.REPO / ctx.out["meshes"][m]["groups"])
            tree = N100.build_tree(centroid, tris)
            path = ctx.stage_dir / m / "tree.npz"
            path.parent.mkdir(parents=True, exist_ok=True)
            np.savez(path, left=tree.left, right=tree.right, group=tree.group)
            trees[m] = {"file": _rel(ctx, path), "groups": int(centroid.shape[0]), "nodes": int(tree.left.shape[0])}
            print(f"  {m}: tree over {trees[m]['groups']} groups, {trees[m]['nodes']} nodes")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "idea 100's build_tree per mesh over idea 95's groups (npz per mesh)")


def _calib_index(n: int, k: int) -> np.ndarray:
    """k training-row indices spread evenly over n rows (the calibration views)."""
    return np.unique(np.linspace(0, n - 1, min(int(k), n)).round().astype(np.int64))


def calibrate_stage() -> Stage:
    """Per mesh: the cuts of a grid of depths (0 .. leaves) on a few training views, timed by the tool; the pass time is fitted as
    time = a * draws + b * triangles over the (view, depth) rows, and the call cost is a / b triangles. The tool's draw calls and
    triangles must equal the model's for every row (checked)."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            tree = _tree(ctx, m)
            rows_tr = _label_rows(ctx, m, "train")
            vis_tr = _label_visible(ctx, m, "train", rows_tr, tree.groups)
            idx = _calib_index(rows_tr.size, int(CFG["calib_views"]))
            cal_rows = rows_tr[idx]
            vis = vis_tr[idx]
            k = idx.size
            grid = sorted({int(round(x)) for x in np.linspace(0, tree.max_depth + 1, int(CFG["calib_grid"]))})
            folder = ctx.stage_dir / m
            arms: List[Tuple[str, Path]] = []
            cuts: Dict[int, np.ndarray] = {}
            for d in grid:
                cuts[d] = np.broadcast_to(C.fixed_cut(tree, d), (k, tree.n))
                path = folder / f"cal_d{d}.bin"
                _write_stream(path, C.draw_stream(vis, tree, cuts[d]))
                arms.append((f"cal_d{d}", path))
            res = run_tool(ctx, m, info, cal_rows.tolist(), arms, folder, "cal", CFG["calib_warmup"], CFG["calib_repeats"])
            by: Dict[str, Dict[int, Dict[str, Any]]] = {}
            for r in res["rows"]:
                by.setdefault(r["arm"], {})[r["view"]] = r
            draws_all, tris_all, time_all = [], [], []
            per_depth: Dict[str, float] = {}
            for d in grid:
                st = C.cut_stats(vis, tree, cuts[d], rho=1.0)
                total = 0.0
                for i, view in enumerate(cal_rows.tolist()):
                    r = by[f"cal_d{d}"][view]
                    if int(r["draw_calls"]) != int(st["draws"][i]) or int(r["kept_triangles"]) != int(st["drawn_tris"][i]):
                        raise fc.StepFailed(f"{m}: the tool's draws ({r['draw_calls']}, {r['kept_triangles']}) differ from the "
                                            f"model's ({st['draws'][i]}, {st['drawn_tris'][i]}) at depth {d}, view {view}")
                    t = max(float(r["median_ns"]), float(r["cpu_ns_median"]))
                    draws_all.append(int(r["draw_calls"]))
                    tris_all.append(int(r["kept_triangles"]))
                    time_all.append(t)
                    total += t
                per_depth[str(d)] = total
            a, b, r2 = C.fit_cost(draws_all, tris_all, time_all)
            if not (a > 0.0 and b > 0.0):
                raise Incomplete(f"BLOCKED: the cost fit on {m} is not positive (a = {a:.4g}, b = {b:.4g}); the draws do not "
                                 "explain the pass time")
            out[m] = {"a": a, "b": b, "r2": r2, "rho": a / b, "grid": grid, "cal_idx": idx.tolist(),
                      "cal_rows": cal_rows.tolist(), "per_depth_ns": per_depth, "rows": len(time_all)}
            print(f"  {m}: fit a = {a:.4g} ns per draw, b = {b:.4g} ns per triangle, R^2 {r2:.3f}, call = {a / b:.1f} triangles")
        return {"calib": out}
    return Stage("calibrate", guarded(fn), "per mesh: pass times of the depth grid on a few training views; fit a draws + b tris")


def train_stage() -> Stage:
    """Per mesh: the fitted cost, the cost-optimal labels, the best fixed depth d (least fitted cost on the training views), the
    qualifying shells (a far shell where the optimal cut is cheaper than the root on the training views; decided here, before
    training), then idea 100's MLP per seed. A mesh with no qualifying shell ends the run BLOCKED with the numbers."""
    def fn(ctx: Context):
        cfg = {"hidden": [int(w) for w in CFG["hidden"]], "learning_rate": float(CFG["learning_rate"]),
               "max_steps": int(ctx.p["max_steps"]), "patience": int(CFG["patience"]),
               "val_fraction": float(CFG["val_fraction"]), "threads": int(CFG["threads"])}
        plan: Dict[str, Any] = {}
        report: Dict[str, Any] = {}
        blocked: List[str] = []
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            tree = _tree(ctx, m)
            rho = float(ctx.out["calib"][m]["rho"])
            rows = _label_rows(ctx, m, "train")
            vis = _label_visible(ctx, m, "train", rows, tree.groups)
            masks = np.stack([C.fixed_cut(tree, d) for d in range(tree.max_depth + 1)])
            totals = C.cut_costs(vis, tree, masks, rho).sum(axis=0)
            d_star = int(np.argmin(totals))
            pos = read_positions(fc.REPO / info["poses"])
            rig, dist = info["rig_centre"], info["distances"]
            sh_tr = C.shell_index(pos[rows], rig, dist)
            cap_rows = np.asarray(info["cap_far_rows"], np.int64)
            sh_cap = C.shell_index(pos[cap_rows], rig, dist)
            tot = C.shell_totals(vis, tree, sh_tr, FAR_SHELLS, rho)
            qual = [s for s in FAR_SHELLS if tot[s]["qualifies"]]
            report[m] = {"rho": rho, "d_star": d_star, "fitted_totals_rel_min": (totals / totals.min()).tolist(),
                         "shells": {str(s): tot[s] for s in FAR_SHELLS}, "qualifying": qual}
            if not qual:
                blocked.append(f"{m}: " + ", ".join(f"shell {s} root {tot[s]['root']:.4g} vs optimal {tot[s]['oracle']:.4g} "
                                                   f"({tot[s]['views']} views)" for s in FAR_SHELLS))
            plan[m] = {"tree": tree, "rows": rows, "vis": vis, "rho": rho, "d_star": d_star, "rig": rig,
                       "cap_rows": cap_rows, "sh_cap": sh_cap, "pos": pos}
        (ctx.stage_dir / "shells.json").write_text(json.dumps(report, indent=1, default=float), encoding="utf-8")
        if blocked:
            raise Incomplete("BLOCKED: no shell where a cut beats the root on " + "; ".join(blocked))
        models: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            p = plan[m]
            info = ctx.out["meshes"][m]
            cut = C.optimal_cut(p["vis"], p["tree"], p["rho"])
            qual = report[m]["qualifying"]
            gate_idx = np.flatnonzero(np.isin(p["sh_cap"], qual))
            gate_rows = p["cap_rows"][gate_idx]
            feats = N100.camera_features(p["pos"][p["rows"]], info["rig_centre"], info["unit_radius"])
            per_seed: Dict[str, Any] = {}
            for seed in ctx.p["seeds"]:
                out = ctx.stage_dir / m / f"seed{int(seed)}"
                out.mkdir(parents=True, exist_ok=True)
                res = T100.train_node_net(feats, cut, seed=int(seed), cfg=cfg, out_dir=out)
                per_seed[str(int(seed))] = {"onnx": _rel(ctx, Path(res["onnx"])), "first_loss": float(res["first_loss"]),
                                            "final_loss": float(res["final_loss"]), "best_step": int(res["best_step"]),
                                            "steps_run": int(res["steps_run"]), "parameters": int(res["parameters"]),
                                            "fit_rows": int(res["fit_rows"]), "held_rows": int(res["held_rows"]),
                                            "threads": int(res["threads"]), "torch_version": res["torch_version"]}
                print(f"  {m} seed {seed}: loss {res['first_loss']:.4f} -> {res['final_loss']:.4f}, best step "
                      f"{res['best_step']} of {res['steps_run']}")
            models[m] = {"d_star": p["d_star"], "rho": p["rho"], "qualifying": qual,
                         "gate": {"rows": [int(v) for v in gate_rows], "idx": [int(v) for v in gate_idx],
                                  "dirs": [int(info["direction_id"][int(i)]) for i in gate_idx]},
                         "cut_share": float(cut.mean()), "seeds": per_seed}
            print(f"  {m}: d = {p['d_star']} (fitted), qualifying shells {qual}, {gate_idx.size} gate views")
        return {"models": models, "shells": report}
    return Stage("train", guarded(fn), "per mesh: fitted cost, best fixed depth, qualifying shells (before training), MLP per seed")


def near_stage() -> Stage:
    """Per mesh: the measured pass time of d-1, d and d+1 on the calibration views (the same views as the fit); the baseline is the
    measured best (the smaller depth on a tie). Both the depth and the timings are kept."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            tree = _tree(ctx, m)
            d = int(ctx.out["models"][m]["d_star"])
            cands = sorted({c for c in (d - 1, d, d + 1) if 0 <= c <= tree.max_depth + 1})
            cal = ctx.out["calib"][m]
            cal_rows = np.asarray(cal["cal_rows"], np.int64)
            rows_tr = _label_rows(ctx, m, "train")
            vis = _label_visible(ctx, m, "train", rows_tr, tree.groups)[np.asarray(cal["cal_idx"], np.int64)]
            folder = ctx.stage_dir / m
            arms: List[Tuple[str, Path]] = []
            for c in cands:
                path = folder / f"near_d{c}.bin"
                cut = np.broadcast_to(C.fixed_cut(tree, c), (cal_rows.size, tree.n))
                _write_stream(path, C.draw_stream(vis, tree, cut))
                arms.append((f"near_d{c}", path))
            res = run_tool(ctx, m, info, cal_rows.tolist(), arms, folder, "near", CFG["calib_warmup"], CFG["calib_repeats"])
            measured: Dict[str, float] = {}
            for c in cands:
                measured[str(c)] = float(pass_time(res["rows"], f"near_d{c}", cal_rows.tolist()).sum())
            base = min(cands, key=lambda c: (measured[str(c)], c))
            out[m] = {"candidates": cands, "measured_ns": measured, "d_base": int(base), "d_star": d}
            print(f"  {m}: measured best of {cands} is depth {base} (fitted d = {d})")
        return {"near": out}
    return Stage("near", guarded(fn), "per mesh: measured frame cost of d-1, d, d+1 on the calibration views; the baseline")


def batches_stage() -> Stage:
    """Per mesh, on the gate views (the cap views of the qualifying shells): the baseline's, the depth-0 and the learned draw
    streams, with the modelled costs of every arm kept in an npz (the leaf cut is modelled only). The network-must-decide guard
    ends the run BLOCKED on a degenerate network (owner round 51 item 3)."""
    def fn(ctx: Context):
        tau = float(CFG["tau"])
        out: Dict[str, Dict[str, str]] = {}
        stats: Dict[str, Any] = {}
        modelled: Dict[str, str] = {}
        for m in ctx.out["order"]:
            info, lab = ctx.out["meshes"][m], ctx.out["labels"][m]
            tree = _tree(ctx, m)
            rho = float(ctx.out["models"][m]["rho"])
            gate = ctx.out["models"][m]["gate"]
            gate_idx = np.asarray(gate["idx"], np.int64)
            gate_rows = np.asarray(gate["rows"], np.int64)
            cap_rows = np.asarray(info["cap_far_rows"], np.int64)
            if not np.array_equal(read_rows(fc.REPO / lab["rows_cap"]), cap_rows):
                raise fc.StepFailed(f"{m}: idea 100's held-out rows differ from idea 96's cap_far_rows")
            vis = _label_visible(ctx, m, "cap", cap_rows, tree.groups)[gate_idx]
            if (vis.sum(axis=1) == 0).any():
                raise Incomplete(f"{m}: a gate view has no visible group; such a view cannot be timed")
            feats = N100.camera_features(read_positions(fc.REPO / info["poses"])[gate_rows], info["rig_centre"],
                                         info["unit_radius"])
            d_base = int(ctx.out["near"][m]["d_base"])
            base_mask = C.fixed_cut(tree, d_base)
            constant = {d: C.fixed_cut(tree, d) for d in range(tree.max_depth + 1)}
            V = gate_rows.size
            arms: Dict[str, np.ndarray] = {}
            folder = ctx.stage_dir / m
            files: Dict[str, Path] = {}

            def write(name: str, cut: np.ndarray) -> None:
                files[name] = folder / f"draws_{name}.bin"
                _write_stream(files[name], C.draw_stream(vis, tree, cut))

            arms[FIXED_ARM] = np.broadcast_to(base_mask, (V, tree.n))
            write(FIXED_ARM, arms[FIXED_ARM])
            arms[ROOT_ARM] = np.broadcast_to(C.fixed_cut(tree, 0), (V, tree.n))
            write(ROOT_ARM, arms[ROOT_ARM])
            arms[LEAF_ARM] = np.broadcast_to(C.fixed_cut(tree, tree.max_depth + 1), (V, tree.n))  # modelled only
            seeds = [int(s) for s in ctx.p["seeds"]]
            for seed in seeds:
                onnx = ctx.root / ctx.out["models"][m]["seeds"][str(seed)]["onnx"]
                T100.predict_keep(onnx, feats)  # warm-up: the session is created here, not timed
                t0 = time.perf_counter()
                prob = T100.predict_keep(onnx, feats)
                infer_ms = (time.perf_counter() - t0) * 1e3 / max(1, feats.shape[0])
                learned = C.walk_cut(prob, tau, tree)
                reasons = C.degenerate_reasons(prob, tau, learned, base_mask, constant)
                if reasons:
                    raise Incomplete(f"BLOCKED: degenerate network on {m} seed {seed}: " + "; ".join(reasons))
                name = C.net_arm(seed)
                arms[name] = learned
                write(name, learned)
                stats.setdefault(m, {})[f"{name}_inference_ms_per_view"] = float(infer_ms)
            mod = {}
            for name, cut in arms.items():
                st = C.cut_stats(vis, tree, cut, rho)
                mod[f"{name}_draws"] = st["draws"]
                mod[f"{name}_drawn_tris"] = st["drawn_tris"]
                mod[f"{name}_cost"] = st["cost"]
                mod[f"{name}_visible_tris"] = st["visible_tris"]
                stats[m][f"{name}_draws_mean"] = float(st["draws"].mean())
                stats[m][f"{name}_waste_share"] = float(1.0 - st["visible_tris"].sum() / max(1, st["drawn_tris"].sum()))
            stats[m]["fixed_depth"] = d_base
            stats[m]["d_star"] = int(ctx.out["models"][m]["d_star"])
            stats[m]["visible_mean"] = float(vis.sum(axis=1).mean())
            stats[m]["qualifying"] = ctx.out["models"][m]["qualifying"]
            modelled_path = folder / "modelled.npz"
            np.savez(modelled_path, **mod)
            modelled[m] = _rel(ctx, modelled_path)
            out[m] = {k: _rel(ctx, v) for k, v in files.items()}
            print(f"  {m}: baseline depth {d_base}; draws baseline {stats[m][FIXED_ARM + '_draws_mean']:.1f}, depth0 "
                  f"{stats[m][ROOT_ARM + '_draws_mean']:.1f}, learned {stats[m][C.net_arm(seeds[0]) + '_draws_mean']:.1f}; "
                  f"the network decided on every seed")
        return {"batches": out, "stats": stats, "modelled": modelled}
    return Stage("batches", guarded(fn), "the baseline, depth-0 and learned draw streams on the gate views; modelled costs per arm")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        timed: Dict[str, Any] = {}
        arms_used = 3 + len(ctx.p["seeds"])  # baseline, fixed_b, depth0, the learned seeds (the leaf cut is not timed)
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}")
            gb = C.resident_gb(int(info["triangles"]), arms_used, int(CFG["bytes_per_triangle"]))
            if gb > float(CFG["vram_limit_gb"]):
                raise Incomplete(f"{mesh}: {gb:.2f} GB of resident meshes, above vram_limit_gb {CFG['vram_limit_gb']}")
            batches = ctx.out["batches"][mesh]
            names = [FIXED_ARM, FIXED_B_ARM, ROOT_ARM] + [C.net_arm(s) for s in ctx.p["seeds"]]
            arms = []
            for name in names:
                src = FIXED_ARM if name == FIXED_B_ARM else name
                arms.append((name, ctx.root / batches[src]))
            gate_rows = ctx.out["models"][mesh]["gate"]["rows"]
            res = run_tool(ctx, mesh, info, gate_rows, arms, ctx.stage_dir / mesh, "run", CFG["warmup"], ctx.p["repeats"])
            timed[mesh] = {"dir": res["dir"], "draw": res["draw"], "header": res["header"], "resident_gb": gb}
            print(f"  {mesh}: draws timed on {len(gate_rows)} gate views ({gb:.3f} GB resident)")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "per mesh: the tool with arms baseline, fixed_b, depth0 and learned_seedS (CPU and GPU)")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        nets = [C.net_arm(s) for s in seeds]
        arms = [FIXED_ARM, FIXED_B_ARM, ROOT_ARM] + nets
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        leaf_model: Dict[str, float] = {}
        for mesh in order:
            gate = ctx.out["models"][mesh]["gate"]
            views, directions = gate["rows"], np.asarray(gate["dirs"], np.int64)
            _, rows = read_tool_csv(ctx.root / ctx.out["timed"][mesh]["draw"])
            sums[mesh] = {a: C.direction_sums(pass_time(rows, a, views), directions, ids) for a in arms}
            worst = max(nets, key=lambda a: float(sums[mesh][a].sum()))
            sums[mesh]["learned_worst"] = sums[mesh][worst]
            st = ctx.out["stats"][mesh]
            mod = np.load(ctx.root / ctx.out["modelled"][mesh])
            leaf_model[mesh] = float(mod[f"{LEAF_ARM}_cost"].sum() / mod[f"{worst}_cost"].sum())
            per_mesh[mesh] = {"tier": ctx.out["meshes"][mesh]["tier"], "triangles": ctx.out["meshes"][mesh]["triangles"],
                              "visible_mean": st["visible_mean"], "fixed_depth": st["fixed_depth"], "d_star": st["d_star"],
                              "qualifying": st["qualifying"], "gate_views": len(views),
                              "draws_fixed": st[f"{FIXED_ARM}_draws_mean"], "draws_depth0": st[f"{ROOT_ARM}_draws_mean"],
                              "draws_leaves": st[f"{LEAF_ARM}_draws_mean"],
                              "draws_learned": float(np.mean([st[f"{a}_draws_mean"] for a in nets])),
                              "waste_fixed": st[f"{FIXED_ARM}_waste_share"],
                              "waste_learned": float(np.mean([st[f"{a}_waste_share"] for a in nets])),
                              "worst_seed_ratio": max(float(sums[mesh][a].sum() / sums[mesh][FIXED_ARM].sum()) for a in nets),
                              "depth0_ratio": float(sums[mesh][ROOT_ARM].sum() / sums[mesh][FIXED_ARM].sum()),
                              "leaves_ratio_modelled": leaf_model[mesh]}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(num: Dict[str, Dict[str, np.ndarray]], num_arms: List[str], den: Dict[str, Dict[str, np.ndarray]],
                   den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [num[m][a] for a in num_arms] for m in meshes},
                                      {m: den[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + ([Z.QUICK_TIER] if ctx.mode == "quick" else [])
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m][FIXED_B_ARM] for m in meshes}, {m: sums[m][FIXED_ARM] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(sums, nets, sums, FIXED_ARM, meshes)
            depth0 = pooled(sums, [ROOT_ARM], sums, "learned_worst", meshes)  # reported; unearned check (worst seed)
            leaves_median = float(np.median([leaf_model[m] for m in meshes]))
            unearned = []
            if any(ctx.out["near"][m]["d_base"] == 0 for m in meshes):
                unearned.append("the best fixed depth is depth 0 (no room for a cut on this tier)")
            if np.isfinite(depth0["median"]) and depth0["median"] <= 1.0:
                unearned.append(f"the depth-0 cut is at least as fast as the worst learned seed (ratio {depth0['median']:.4f})")
            if leaves_median <= 1.0:
                unearned.append(f"the leaf cut is at least as cheap as the worst learned seed (modelled ratio {leaves_median:.4f})")
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "depth0_vs_learned": depth0,
                           "leaves_vs_learned_modelled": leaves_median, "unearned": unearned}
            ctx.metrics[f"median_ratio_vs_fixed_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_fixed_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            ctx.metrics[f"depth0_ratio_vs_learned_{unit}"] = round(float(depth0["median"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, learned / baseline {_f(gate['median'])} (CI upper {_f(gate['ci_upper'])}), "
                  f"depth-0 / learned {_f(depth0['median'])} (reported), leaves / learned modelled {leaves_median:.4f}, "
                  f"pooled A/A {_f(control['median'])} half-width {100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        for mesh in order:
            renderer = G.renderer_problem(ctx.out["timed"][mesh]["header"], CFG["renderer_required"])
            if renderer:
                problems.append(f"{mesh}: {renderer}")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh, "hole_shares": ctx.out["hole_shares"]}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier or another GPU says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the pooled worst-seed median of learned / baseline and "
                                       "its joint CI, the ablations and the unearned check")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_fixed": u["gate"]["median"], "ci_upper_vs_fixed": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | learned / baseline (frame cost, pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | depth 0 / worst learned (measured, reported) | leaves / worst learned (modelled, reported) | "
                 "unearned | gate |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|"]
        unearned_tiers = []
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            flag = "; ".join(u["unearned"]) or "no"
            if u["unearned"]:
                unearned_tiers.append(row["unit"])
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{_f(u['depth0_vs_learned']['median'])} | {u['leaves_vs_learned_modelled']:.4f} | {flag} | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Visibility from idea 100's labels for both "
                  f"arms; materials synthetic (seed {CFG['materials_seed']}); the draw cost is fitted per mesh on the "
                  f"calibration views (pass time = a draws + b triangles); frame cost = max(CPU submission, GPU) per pass; "
                  f"{CFG['draws']} draws per timer query; order seed {CFG['order_seed']}.", "",
                  "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | fitted d | baseline depth | qualifying shells | gate views | visible groups (mean) "
                  "| draws baseline | draws depth 0 | draws leaves | draws learned | wasted share baseline | wasted share learned "
                  "| worst-seed ratio |", "|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['d_star']} | {s['fixed_depth']} | "
                         f"{s['qualifying']} | {s['gate_views']} | {s['visible_mean']:.1f} | {s['draws_fixed']:.1f} | "
                         f"{s['draws_depth0']:.1f} | {s['draws_leaves']:.1f} | {s['draws_learned']:.1f} | "
                         f"{s['waste_fixed']:.3f} | {s['waste_learned']:.3f} | {_f(s['worst_seed_ratio'])} |")
        lines += ["", "## What this does not say", "",
                  "- Visibility is idea 100's label set for both arms and is not timed; a frame also pays to find it.",
                  "- The materials are synthetic; the driver's cost per state change is only approximated.",
                  "- The cost fit uses a few training views and a linear model; its R^2 is in calibration's output.",
                  "- The gate covers only the shells where a cut beats the root on the training views (see shells.json).",
                  "- The leaf cut is modelled only (one draw per visible group is too many draws to time).",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a verdict.",
                  "- Image quality, correctness and hole shares are reported only (the gate does not read them).", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        if result.passed == result.total and unearned_tiers:
            raise Incomplete(f"BLOCKED: PASS recorded as unearned on {unearned_tiers}: the baseline is depth 0, or an ablation is "
                             "at least as fast as the learned cut; see gate_summary.md")
        return ctx.decide_gate(result, report=_rel(ctx, report), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95,
                pinned_sha256={rel: _pinned_digest(rel) for rel in [
                    *CFG["pins"], *F96.CFG["pins"], CFG["tool"],
                    *(f"{r[k]}/state.json" for r in CFG["source_runs"].values()
                      for k in ("root", "idea95_root", "idea100_root")),
                    *(k for r in CFG["source_runs"].values()
                      for k in (*r["input_pins"], *r["group_pins"], *r["label_pins"]))]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds, 3000 training steps at most.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=C.UNITS_EXPECTED,
              seeds=list(CFG["train_seeds"]), repeats=int(CFG["repeats"]), max_steps=int(CFG["max_steps"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds, 300 training steps. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"]), max_steps=int(CFG["quick_max_steps"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), calibrate_stage(), train_stage(), near_stage(), batches_stage(),
          timing_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
