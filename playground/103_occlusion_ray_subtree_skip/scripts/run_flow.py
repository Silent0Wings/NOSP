"""
Idea 103 - ray tracing that skips the BVH subtrees the camera's rays will miss. Per size tier, on idea 96's 9 merged meshes,
the single-thread time of tracing idea 79's 64 x 64 primary rays of each held-out far cap view through the full mesh's
BVH8_CPU (tinybvh), with the node-pruning network's disabled nodes skipped, against the same walk with no node skipped
(N = 512 rounds per arm, the tool idea 103's cpp/, the RTX 3080 box). Plan: .ignore/implementation/plan_occlusion_ray_subtree_skip.md
(sections 2, 3 and 4). The gate was declared by the owner in round 50, before any run.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 87's gpu_core (G: tool arguments, split_header,
header checks), idea 93's pooled_core (P), idea 56's bootstrap draws (K), idea 73's CI constants (BAR), idea 95's
configs/size_tiers.json (the draw geometry) and mesh source (MS). Idea 100's node_core (the tree, the labels, the walk's
threshold, the camera features) and train_nodes (the network) are loaded by path too, never copied.

    source      the pins (idea 96's and idea 95's code, configs and state files, the groups.csv files) and the recorded
                outputs of idea 96 (inputs, check) and idea 95 (prepare, costs), read, not re-run
    tool        idea 103's tool at its pin, then --self-check
    tree        per mesh: the binary tree over idea 79's group centroids (node_core.build_tree)
    labels      per mesh: the visible groups of the training poses, by idea 100's tool at its pin (--mode labels)
    train       per mesh and seed: the node network (train_nodes), tau on the held-out tenth of the training poses, and the
                group keep probabilities of the held-out far cap views (ray_core.group_probs)
    timing      per mesh: the tool on the cap views, arms full, full_b and skip_seed<S>; header and rows checked
    score       per tier: the pooled A/A control (full_b / full) and the pooled worst-seed median with its joint CI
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
from typing import Any, Dict, List, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ray_core as Q  # noqa: E402  (this idea's gate, arms, probabilities and trace rows)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "ray_skip.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name (each idea's flow is called run_flow). A pin mismatch is not an
    import error (--list and --describe-gate still work): the source stage, which runs first, ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses and NamedTuples look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


F96 = _load("idea96_flow", CFG["idea96_flow"])
F95, F93, F92 = F96.F95, F96.F93, F96.F92
G, Z = F96.G, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR
MS = F95.MS  # idea 95's mesh source (bound by bind() below)
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json: the draw geometry, as idea 96 drew with it
N100 = _load("idea100_node_core", CFG["node_core"])  # idea 100's tree, labels, walk threshold and camera features
TN = _load("idea100_train_nodes", CFG["train_nodes"])  # idea 100's network: training, ONNX export and inference

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
TOOL100 = fc.REPO / CFG["tool100"]
RAYS = int(CFG["rays_side"]) ** 2  # the rays of one view: idea 79's ray grid, rays_side x rays_side
guarded = F95.guarded


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _num(v: Any) -> str:
    return f"{float(v):.17g}"


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def source95_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea95_root"]


def source96_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root"]


def bind(ctx: Context) -> None:
    """Points idea 95's mesh source at idea 95's output root of this mode and its costs-stage records (the dataset and the
    poses of each merged mesh). Run first in every stage that loads a mesh, so a resumed run binds as a fresh one does."""
    MS.bind(source95_root(ctx), ctx.out.get("recorded", {}))


def write_rows(path: Path, rows: Any) -> Path:
    """The tool's --view-rows file: one pose row number per line, no header."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{int(r)}\n" for r in rows), encoding="utf-8")
    return path


def read_poses(path: Path) -> np.ndarray:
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


def read_groups(path: Path) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(removable (G,) bool, centroid (G, 3), triangles (G,) int64) of idea 79's groups.csv (columns group, removable, cx,
    cy, cz, nx, ny, nz, cone, area, triangles). The group column must count 0..G-1 in order."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise fc.StepFailed(f"{path} has no groups")
    if [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise fc.StepFailed(f"{path}: the group column is not 0..G-1 in order")
    flags = []
    for r in rows:
        text = r["removable"].strip().lower()
        if text not in ("0", "1", "false", "true"):
            raise fc.StepFailed(f"{path}: removable flag {r['removable']!r} is not 0 or 1")
        flags.append(text in ("1", "true"))
    removable = np.asarray(flags, bool)
    centroid = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
    triangles = np.asarray([int(r["triangles"]) for r in rows], np.int64)
    return removable, centroid, triangles


def save_tree(path: Path, tree: Any, removable: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, left=tree.left, right=tree.right, group=tree.group, box_min=tree.box_min, box_max=tree.box_max,
             triangles=tree.triangles, removable=np.asarray(removable, bool))


def load_tree(path: Path) -> Tuple[Any, np.ndarray]:
    with np.load(path) as z:
        tree = N100.Tree(left=z["left"], right=z["right"], group=z["group"], box_min=z["box_min"], box_max=z["box_max"],
                         triangles=z["triangles"])
        return tree, np.asarray(z["removable"], bool)


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE, the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/ray_skip.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


def _read_trace(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_trace.csv: (header, typed rows). The '#' lines are the header; the rest is checked by ray_core."""
    with open(path, encoding="utf-8", newline="") as f:
        header, body = G.split_header(f.read().splitlines())
    return header, Q.read_trace_rows(body)


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode (inputs, check) and idea 95's (prepare, costs), read: every pinned file
    checked, then the outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        state100 = f"{run['idea100_root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG["pins"], **F95.CFG["pins"], state96: run["state_sha256"],
                state95: run["idea95_state_sha256"], state100: run["idea100_state_sha256"], **run["group_pins"],
                **run["idea100_pins"]}
        _pin_check(pins)
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "check") if s not in st96] + [s for s in ("prepare", "costs") if s not in st95]
        if missing:
            raise Incomplete(f"idea 96's or idea 95's {ctx.mode} run lacks the stages {missing}")
        order = list(st96["inputs"]["outputs"]["order"])
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 drew {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        inputs96 = st96["inputs"]["outputs"]["meshes"]
        prep95 = st95["prepare"]["outputs"]["meshes"]
        expected_groups = {(source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()
                           for m in order}
        if set(run["group_pins"]) != expected_groups:
            raise fc.StepFailed("configs/ray_skip.json group_pins do not name the groups.csv files of idea 95's prepare "
                                f"stage: expected {sorted(expected_groups)}")
        meshes: Dict[str, Any] = {}
        for m in order:
            e = inputs96[m]
            meshes[m] = {"triangles": int(e["triangles"]), "fovy": float(e["fovy"]), "tier": e["tier"],
                         "rig_centre": [float(v) for v in e["rig_centre"]],
                         "distances": [float(v) for v in e["distances"]], "mesh_args": [str(a) for a in e["mesh_args"]],
                         "cap_far_rows": [int(v) for v in e["cap_far_rows"]],
                         "direction_id": [int(v) for v in e["direction_id"]],
                         "unit_radius": float(prep95[m]["unit_radius"]),
                         "groups": (source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()}
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 95's groups.csv pinned for each")
        st100 = json.loads((fc.REPO / state100).read_text(encoding="utf-8"))["stages"]
        if not all(k in st100 for k in ("labels", "train")):
            raise Incomplete(f"idea 100's {ctx.mode} run lacks its labels or train stage")
        idea100 = {"root": run["idea100_root"], "labels": st100["labels"]["outputs"]["labels"],
                   "trained": st100["train"]["outputs"]["trained"]}
        return {"meshes": meshes, "order": order, "direction_ids": [int(v) for v in st96["check"]["outputs"]["direction_ids"]],
                "recorded": st95["costs"]["outputs"]["recorded"], "idea100": idea100}
    return Stage("source", guarded(fn), "the pins and idea 96's, 95's and 100's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/103_occlusion_ray_subtree_skip/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/ray_skip.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "idea 103's tool at its pin, then its --self-check")


def tree_stage() -> Stage:
    def fn(ctx: Context):
        trees: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            removable, centroid, triangles = read_groups(fc.REPO / ctx.out["meshes"][m]["groups"])
            tree = N100.build_tree(centroid, triangles)
            path = ctx.stage_dir / m / "tree.npz"
            save_tree(path, tree, removable)
            trees[m] = {"file": _rel(ctx, path), "groups": int(centroid.shape[0]), "nodes": int(tree.left.shape[0]),
                        "removable": int(removable.sum())}
            print(f"  {m}: {trees[m]['groups']} groups, {trees[m]['nodes']} nodes, {trees[m]['removable']} removable")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "per mesh: the binary tree over idea 79's group centroids (idea 100's build_tree)")


def labels_stage() -> Stage:
    """Idea 100's labels of the training poses, read (round 50: ideas 101-105 reuse idea 100's tree, labels and networks);
    nothing is traced again. The file sizes are checked against this run's trees."""
    def fn(ctx: Context):
        bind(ctx)
        root = fc.REPO / ctx.out["idea100"]["root"]
        labels: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            rec = ctx.out["idea100"]["labels"].get(m)
            if rec is None:
                raise Incomplete(f"idea 100's run has no labels for {m}")
            groups = int(ctx.out["trees"][m]["groups"])
            rows_file, vis = root / rec["rows_train"], root / rec["visible_train"]
            count = len(rows_file.read_text(encoding="utf-8").split())
            if vis.stat().st_size != count * groups:
                raise fc.StepFailed(f"{m}: idea 100's {vis.name} is {vis.stat().st_size} bytes, expected {count} x {groups}")
            labels[m] = {"visible_train": vis.relative_to(fc.REPO).as_posix(),
                         "rows_train": rows_file.relative_to(fc.REPO).as_posix(), "count_train": count}
            print(f"  {m}: idea 100's labels on {count} training poses")
        return {"labels": labels}
    return Stage("labels", guarded(fn), "per mesh: idea 100's labels of the training poses, read")

def train_stage() -> Stage:
    """Per mesh and seed: idea 136's node network (idea 100's networks with the usable-network rule) and its tau, read (not
    retrained), and the group keep probabilities of the held-out far cap views (the walk's rule: a group's probability is the smallest over its path),
    written as raw float32 (views, G) rows for the tool's --probs, with the recorded tau for --tau."""
    def fn(ctx: Context):
        bind(ctx)
        root = fc.REPO / ctx.out["idea100"]["root"]
        trained: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            tree, _ = load_tree(ctx.root / ctx.out["trees"][m]["file"])
            poses = read_poses(MS.measured_dir(m) / "poses.csv")
            cap = np.asarray(info["cap_far_rows"], np.int64)
            feats_cap = N100.camera_features(poses[cap], info["rig_centre"], info["unit_radius"])
            per_seed: Dict[str, Any] = {}
            for seed in ctx.p["seeds"]:
                rec = ctx.out["idea100"]["trained"].get(m, {}).get(str(seed))
                if rec is None:
                    raise Incomplete(f"idea 100's run has no network for {m} seed {seed}")
                onnx = root / rec["onnx"]
                ts = Q.train_seed_of(rec, seed)  # idea 136's retrained network: its train seed (the key stays the seed)
                keep_cap = TN.predict_keep(onnx, feats_cap)
                gp = Q.group_probs(keep_cap, tree)
                probs_path = ctx.stage_dir / m / f"probs_seed{int(seed)}.f32"
                probs_path.parent.mkdir(parents=True, exist_ok=True)
                gp.astype(np.float32).tofile(probs_path)
                per_seed[str(seed)] = {"onnx": onnx.relative_to(fc.REPO).as_posix(), "tau": float(rec["tau"]),
                                       "train_seed": ts, "probs": _rel(ctx, probs_path),
                                       "probs_shape": [int(gp.shape[0]), int(gp.shape[1])]}
                print(f"  {m} seed {seed}: idea 136's network (train seed {ts}), tau {float(rec['tau']):.6g}")
            trained[m] = per_seed
        return {"trained": trained}
    return Stage("train", guarded(fn), "per mesh and seed: idea 136's network and tau, read, and the group keep "
                                       "probabilities of the held-out far cap views")

def timing_stage() -> Stage:
    """Per mesh: idea 103's tool on the held-out far cap views with the arms full, full_b and one skip arm per seed (its
    --probs and --tau). Header (power, order rule) and rows checked; a missing or extra row is a StepFailed."""
    def fn(ctx: Context):
        bind(ctx)
        seeds = [int(s) for s in ctx.p["seeds"]]
        arms = Q.arm_names(seeds)
        timed: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{m}: {problem}")
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            rows_file = write_rows(folder / "view_rows.txt", info["cap_far_rows"])
            prefix = folder / "run"
            # Exactly the tool's flags (nosp_x103_ray_skip.cpp, SetArg and ValidateArgs): the mesh, then Q.timing_arguments.
            # The grid is --rays = rays_side (a side length, 16..128). idea 92's tool_arguments is not used: it passes
            # --target, --shell-distances, --directions, --margin, --width, --height and --arm, which this tool rejects.
            skip_arms = [(Q.skip_arm(s), ctx.root / ctx.out["trained"][m][str(s)]["probs"],
                          ctx.out["trained"][m][str(s)]["tau"]) for s in seeds]
            args = [TOOL, *[str(a) for a in info["mesh_args"]],
                    *Q.timing_arguments(max_group=int(CFG95["max_group"]), poses=MS.measured_dir(m) / "poses.csv",
                                        view_rows=rows_file, out=prefix, rays=int(CFG["rays_side"]), fovy=info["fovy"],
                                        warmup=int(CFG["warmup"]), repeats=ctx.p["repeats"],
                                        order_seed=int(CFG["order_seed"]), skip_arms=skip_arms,
                                        allow_battery=bool(CFG["allow_battery"]))]
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
            trace_path = Path(f"{prefix}_trace.csv")
            if not trace_path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {trace_path.name} (exit {proc.returncode})")
            header, rows = _read_trace(trace_path)
            # CPU only: the gate names no renderer (round 50), so the tool's header carries none and none is checked.
            problems = Q.tool_header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                              repeats=ctx.p["repeats"], rays_side=int(CFG["rays_side"]),
                                              allow_battery=bool(CFG["allow_battery"]))
            problems += Q.trace_problems(rows, info["cap_far_rows"], arms, RAYS)
            # Parity (audit S2): the custom walk must find tinybvh's own closest hits on the full tree.
            # Pre-run audit S1: float-edge disagreements on shared edges are tolerated up to 1e-4 of the rays.
            mism = header.get("walk_mismatches")
            if mism is None or not str(mism).isdigit():
                problems.append(f"the tool's header has no walk_mismatches count ({mism!r})")
            elif int(mism) > 1e-4 * len(info["cap_far_rows"]) * RAYS:
                problems.append(f"the custom walk differs from tinybvh's Intersect on {mism} rays of the full tree "
                                f"(over 1e-4 of {len(info['cap_far_rows']) * RAYS})")
            if problems:
                raise fc.StepFailed(f"{m}: trace.csv: " + "; ".join(problems))
            timed[m] = {"dir": _rel(ctx, folder), "trace": _rel(ctx, trace_path), "header": dict(header),
                        "views": len(info["cap_far_rows"]), "rows": len(rows)}
            print(f"  {m}: traced on {timed[m]['views']} views, {len(arms)} arms")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "per mesh: the tool on the cap views, arms full, full_b and skip_seed<S>; header and "
                                        "rows checked")


def score_stage() -> Stage:
    """Per tier, as idea 97's score stage with the trace's per-view ns_median: the pooled A/A control (full_b / full), the
    pooled worst-seed median sum(skip) / sum(full) with its joint CI, and the nodes visited and holes, reported."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        skips = [Q.skip_arm(s) for s in seeds]
        arms = Q.arm_names(seeds)
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        nodes: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for m in order:
            info, timed = ctx.out["meshes"][m], ctx.out["timed"][m]
            views, directions = info["cap_far_rows"], np.asarray(info["direction_id"], np.int64)
            header, rows = _read_trace(ctx.root / timed["trace"])
            sums[m] = {a: P.direction_sums(Q.trace_series(rows, a, views, "ns_median"), directions, ids) for a in arms}
            nodes[m] = {a: P.direction_sums(Q.trace_series(rows, a, views, "nodes_visited"), directions, ids) for a in arms}
            per_mesh[m] = {"tier": info["tier"], "triangles": info["triangles"],
                           "worst_seed_ratio": max(float(sums[m][a].sum() / sums[m][Q.ARM_FULL].sum()) for a in skips),
                           "ns_mean_full": float(Q.trace_series(rows, Q.ARM_FULL, views).mean()),
                           "ns_mean_skip": {a: float(Q.trace_series(rows, a, views).mean()) for a in skips},
                           "hole_share": {a: Q.hole_share(rows, a, views) for a in arms},
                           # What each skip arm did (audit S1): removed triangles, skipped blocks, hits kept.
                           "removed_share": {a: float(Q.trace_series(rows, a, views, "removed_tris").mean())
                                             / float(info["triangles"]) for a in skips},
                           "blocks_off_mean": {a: float(Q.trace_series(rows, a, views, "blocks_off").mean())
                                               for a in skips},
                           "hit_share_vs_full": {a: float(Q.trace_series(rows, a, views, "hits").sum())
                                                 / max(1.0, float(Q.trace_series(rows, Q.ARM_FULL, views, "hits").sum()))
                                                 for a in skips}}
        # The network must decide something (owner, round 51; pre-run audit S0): INCOMPLETE, never a verdict, when a
        # skip arm skips nothing on a mesh, or keeps fewer than 90 % of the full arm's hits (fast for a wrong reason).
        degenerate = [f"{m} {a}: removes nothing" for m, s in per_mesh.items() for a in skips if s["removed_share"][a] == 0.0]
        degenerate += [f"{m} {a}: keeps {s['hit_share_vs_full'][a]:.3f} of the full arm's hits (< 0.9)"
                       for m, s in per_mesh.items() for a in skips if s["hit_share_vs_full"][a] < 0.9]
        if degenerate:
            raise Incomplete("BLOCKED: degenerate skip arm (the network decided nothing useful): " + "; ".join(degenerate))
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m][Q.ARM_FULL_B] for m in meshes}, {m: sums[m][Q.ARM_FULL] for m in meshes},
                                       draws, level, limit, half)
            gate = P.pooled_median_ci({m: [sums[m][a] for a in skips] for m in meshes},
                                      {m: sums[m][Q.ARM_FULL] for m in meshes}, draws, level)
            visited = P.pooled_median_ci({m: [nodes[m][a] for a in skips] for m in meshes},
                                         {m: nodes[m][Q.ARM_FULL] for m in meshes}, draws, level)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "reported": {"nodes_visited_vs_full": visited}}
            ctx.metrics[f"median_ratio_vs_full_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_full_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled skip / full {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier or another renderer says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the pooled worst-seed median and its joint CI; "
                                       "reported figures")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_full": u["gate"]["median"], "ci_upper_vs_full": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | skip / full (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |",
                 "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Rays per view {RAYS}, order seed "
                  f"{CFG['order_seed']}.", "", "## Per tier, reported with the gate", "",
                  "| tier | nodes visited, skip / full (pooled, worst seed) |", "|---|---:|"]
        for unit, u in units.items():
            lines.append(f"| {unit} | {_f(u['reported']['nodes_visited_vs_full']['median'])} |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | skip / full (worst seed) | full ns per view (mean) | hole share, full | "
                  "hole share, worst skip seed | removed triangles (share, worst seed) | skip hits / full hits (lowest) |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            worst_hole = max(s["hole_share"][a] for a in s["ns_mean_skip"])
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {_f(s['worst_seed_ratio'])} | {s['ns_mean_full']:.1f} | "
                         f"{s['hole_share'][Q.ARM_FULL]:.5f} | {worst_hole:.5f} | {min(s['removed_share'].values()):.4f} | "
                         f"{min(s['hit_share_vs_full'].values()):.4f} |")
        # Degenerate arms (audit S1; idea 101's lesson): a skip arm that removes nothing cannot be faster, and one that
        # loses most hits is fast for a wrong reason. Either is stated beside the decision; the gate itself is unchanged.
        nothing = [m for m, s in per_mesh.items() if max(s["removed_share"].values()) == 0.0]
        lost = [m for m, s in per_mesh.items() if min(s["hit_share_vs_full"].values()) < 0.5]
        lines += ["", "Degenerate arms: " + ("none" if not (nothing or lost) else
                  (f"no triangle removed on {nothing}; " if nothing else "") +
                  (f"fewer than half of the full arm's hits kept on {lost} (fast for a wrong reason)" if lost else ""))]
        lines += ["", "## What this does not say", "",
                  "- The walk is one thread on the CPU, the rays are one 64 x 64 grid per view; a real frame traces more "
                  "rays, and its other work is not timed.",
                  "- The network sees only the camera position; a moving object or a changed mesh needs new labels and training.",
                  "- The skip is taken per BVH8 node from the groups' keep probabilities; the tree of idea 100 is not the BVH.",
                  "- One machine (the RTX 3080 laptop's CPU, single thread), hot caches.",
                  "- Holes are reported as raw data, not a caveat (owner round 45).",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are "
                  "never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95, config96=F96.CFG,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['idea100_root']}/state.json" for r in CFG["source_runs"].values()),
                                           *(k for r in CFG["source_runs"].values() for k in r["idea100_pins"]),
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values()),
                                           *(f"{r['idea95_root']}/state.json" for r in CFG["source_runs"].values()),
                                           *(k for r in CFG["source_runs"].values() for k in r["group_pins"])]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds of the walk over 64 x 64 rays per view.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), max_steps=int(CFG["max_steps"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds, fewer steps. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), max_steps=int(CFG["quick_max_steps"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), labels_stage(), train_stage(), timing_stage(), score_stage(),
          summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
