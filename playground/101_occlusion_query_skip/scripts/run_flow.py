"""
Idea 101 - learned skipping of GPU occlusion queries. Per size tier, on idea 96's 9 merged meshes, the time of an occlusion
pass that queries only the unsure nodes of idea 100's tree (a depth pre-pass of the previous view's visible groups, one
GL_ANY_SAMPLES_PASSED query per tested node box, then the kept groups drawn), with the learned skip (idea 100's node
network: keep_prob above tau_hi taken as visible, below tau_lo as hidden, not queried) against the same pass querying
every node the walk reaches. CPU plus GPU time per view, N = 512 repeats per query on the RTX 3080, idea 89's held-out far
cap views. Plan: .ignore/implementation/plan_occlusion_query_skip.md (sections 2, 3). PROPOSED gate, not yet confirmed.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 87's gpu_core (G: tool arguments, CSV header
split, header and row checks, series), idea 93's direction_sums and pooled_core (P), idea 56's bootstrap draws (K), idea
73's CI constants (BAR), idea 95's mesh source (MS, bound to idea 95's output root of this mode) and size_core (Z).
Idea 100's node_core (tree, camera features, node labels) and train_nodes (held-out split, ONNX inference) are loaded by
path too; its trained networks and its label files are read from its finished run, never retrained here.

    source      the pins (idea 96's, idea 95's and idea 100's code, configs and state.json, the groups.csv files) and the
                recorded outputs of idea 96 (inputs, check), idea 95 (prepare, costs) and idea 100 (labels, train), read
    tool        idea 101's tool at its pin, then --self-check
    tree        per mesh: the binary tree over idea 79's group centroids (node_core.build_tree), as tree.npz and tree.bin
    train       per mesh and seed: tau_lo and tau_hi (query_core.choose_band) on idea 100's held-out calibration poses
    probs       per mesh and seed: the network's keep probabilities for each held-out far cap view (timed, reported),
                the file the tool reads, and the holes of the band walk (reported)
    timing      per mesh: the tool with --arm allquery (twice, A/A) and learned_seedS, rows checked
    score       per tier: the pooled A/A control (allquery_b / allquery) and the pooled worst-seed median with its joint CI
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

import query_core as Q  # noqa: E402  (this idea's gate, thresholds, band walk, arguments and binary layouts)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "query_skip.json").read_text(encoding="utf-8"))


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
F95, F93, F92 = F96.F95, F96.F93, F96.F92
G, Z = F96.G, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR
MS = F95.MS  # idea 95's mesh source (bound to idea 95's output root by bind())
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json: the draw geometry, as idea 96 drew with it
NODE = _load("idea100_node_core", CFG["idea100_node_core"])  # idea 100's tree, camera features and node labels
TN = _load("idea100_train_nodes", CFG["idea100_train_nodes"])  # idea 100's held-out split and ONNX inference

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _num(v: Any) -> str:
    return f"{float(v):.9g}"


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _repo_rel(path: Path) -> str:
    return Path(path).relative_to(fc.REPO).as_posix()


def source95_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea95_root"]


def source96_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root"]


def source100_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea100_root"]


def bind(ctx: Context) -> None:
    """Points idea 95's mesh source at idea 95's output root of this mode and its costs-stage records (the dataset and the
    poses of each merged mesh). Run first in every stage that loads a mesh, so a resumed run binds as a fresh one does."""
    MS.bind(source95_root(ctx), ctx.out.get("recorded", {}))


def write_rows(path: Path, rows: Any) -> Path:
    """The tool's --view-rows file: one pose row number per line, no header."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{int(r)}\n" for r in rows), encoding="utf-8")
    return path


def read_rows(path: Path) -> np.ndarray:
    """The row numbers of a rows file (one per line), as int64."""
    return np.asarray([int(v) for v in Path(path).read_text(encoding="utf-8").split()], np.int64).reshape(-1)


def read_bits(path: Path, rows: int, groups: int) -> np.ndarray:
    """(rows, groups) bool of a uint8 visibility file written row-major; a size mismatch is a failed step."""
    data = np.fromfile(path, np.uint8)
    if data.size != rows * groups:
        raise fc.StepFailed(f"{path}: {data.size} bytes, expected {rows} x {groups}")
    return data.reshape(rows, groups).astype(bool)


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


def read_groups(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """(centroid (G, 3), triangles (G,) int64) of idea 79's groups.csv (columns group, removable, cx, cy, cz, ..., triangles).
    The group column must count 0..G-1 in order."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise fc.StepFailed(f"{path} has no groups")
    if [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise fc.StepFailed(f"{path}: the group column is not 0..G-1 in order")
    centroid = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
    triangles = np.asarray([int(r["triangles"]) for r in rows], np.int64)
    return centroid, triangles


def save_tree(path: Path, tree: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, left=tree.left, right=tree.right, group=tree.group, box_min=tree.box_min, box_max=tree.box_max,
             triangles=tree.triangles)


def load_tree(path: Path) -> Any:
    with np.load(path) as z:
        return NODE.Tree(left=z["left"], right=z["right"], group=z["group"], box_min=z["box_min"], box_max=z["box_max"],
                         triangles=z["triangles"])


def read_query_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_query.csv: (header, rows). Each row has the columns of query_core.QUERY_COLUMNS, typed."""
    with open(path, encoding="utf-8", newline="") as f:
        header, body = G.split_header(f.read().splitlines())
    reader = csv.DictReader(body)
    if tuple(reader.fieldnames or ()) != Q.QUERY_COLUMNS:
        raise fc.StepFailed(f"{path}: columns {list(reader.fieldnames or [])} are not {list(Q.QUERY_COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    try:
        for r in reader:
            rows.append({"view": int(r["view"]), "arm": r["arm"], "queries": int(r["queries"]),
                         "kept_triangles": int(r["kept_triangles"]), "gpu_ns_median": float(r["gpu_ns_median"]),
                         "gpu_ns_min": float(r["gpu_ns_min"]), "cpu_ns_median": float(r["cpu_ns_median"])})
    except (KeyError, ValueError) as exc:
        raise fc.StepFailed(f"{path}: a row does not parse ({exc})") from exc
    return header, rows


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE, the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/query_skip.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run (inputs, check), idea 95's (prepare, costs) and idea 100's (labels, train) of the same mode,
    read: every pinned file checked, then the outputs taken as they are."""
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
        st100 = json.loads((fc.REPO / state100).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "check") if s not in st96] + [s for s in ("prepare", "costs") if s not in st95] + \
                  [s for s in ("labels", "train") if s not in st100]
        if missing:
            raise Incomplete(f"idea 96's, 95's or 100's {ctx.mode} run lacks the stages {missing}")
        order = list(st96["inputs"]["outputs"]["order"])
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 drew {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        inputs96 = st96["inputs"]["outputs"]["meshes"]
        prep95 = st95["prepare"]["outputs"]["meshes"]
        groups = {m: _repo_rel(source95_root(ctx) / prep95[m]["dir"] / "groups.csv") for m in order}
        if set(run["group_pins"]) != set(groups.values()):
            raise fc.StepFailed("configs/query_skip.json group_pins do not name the groups.csv files of idea 95's prepare "
                                f"stage: expected {sorted(groups.values())}")
        labels100 = st100["labels"]["outputs"]["labels"]
        trained100 = st100["train"]["outputs"]["trained"]
        idea100: Dict[str, Any] = {}
        for m in order:
            if m not in labels100 or m not in trained100:
                raise Incomplete(f"idea 100's {ctx.mode} run has no labels or no networks for {m}")
            rec = labels100[m]
            seeds: Dict[str, Any] = {}
            for s in ctx.p["seeds"]:
                if str(s) not in trained100[m]:
                    raise Incomplete(f"idea 100's {ctx.mode} run has no network for {m} seed {s}")
                seeds[str(s)] = {"onnx": _repo_rel(source100_root(ctx) / trained100[m][str(s)]["onnx"])}
            idea100[m] = {"rows_train": _repo_rel(source100_root(ctx) / rec["rows_train"]),
                          "visible_train": _repo_rel(source100_root(ctx) / rec["visible_train"]),
                          "rows_cap": _repo_rel(source100_root(ctx) / rec["rows_cap"]),
                          "visible_cap": _repo_rel(source100_root(ctx) / rec["visible_cap"]), "seeds": seeds}
        meshes: Dict[str, Any] = {}
        for m in order:
            e = inputs96[m]
            meshes[m] = {"triangles": int(e["triangles"]), "fovy": float(e["fovy"]), "tier": e["tier"],
                         "rig_centre": [float(v) for v in e["rig_centre"]],
                         "distances": [float(v) for v in e["distances"]], "mesh_args": [str(a) for a in e["mesh_args"]],
                         "cap_far_rows": [int(v) for v in e["cap_far_rows"]],
                         "direction_id": [int(v) for v in e["direction_id"]],
                         "unit_radius": float(prep95[m]["unit_radius"]), "groups": groups[m]}
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 100's labels and networks pinned for each")
        return {"meshes": meshes, "order": order, "direction_ids": [int(v) for v in st96["check"]["outputs"]["direction_ids"]],
                "recorded": st95["costs"]["outputs"]["recorded"], "idea100": idea100}
    return Stage("source", guarded(fn), "the pins and idea 96's, idea 95's and idea 100's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/101_occlusion_query_skip/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/query_skip.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        if CFG["order_seed"] is None:
            raise Incomplete("configs/query_skip.json order_seed is not set (TODO(main session)); the tool's order rule needs it")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "idea 101's tool at its pin, then its --self-check")


def tree_stage() -> Stage:
    def fn(ctx: Context):
        trees: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            centroid, triangles = read_groups(fc.REPO / ctx.out["meshes"][m]["groups"])
            tree = NODE.build_tree(centroid, triangles)
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            save_tree(folder / "tree.npz", tree)
            (folder / "tree.bin").write_bytes(Q.tree_bytes(tree))
            trees[m] = {"npz": _rel(ctx, folder / "tree.npz"), "bin": _rel(ctx, folder / "tree.bin"),
                        "groups": int(centroid.shape[0]), "nodes": int(tree.left.shape[0])}
            print(f"  {m}: {trees[m]['groups']} groups, {trees[m]['nodes']} nodes")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "per mesh: the binary tree over idea 79's group centroids (node_core.build_tree)")


def train_stage() -> Stage:
    """Per mesh and seed: idea 100's trained network read (pinned), its held-out tenth of the training poses (the split of
    idea 100's trainer, the same seed) scored, and tau_lo and tau_hi chosen by query_core.choose_band on those poses."""
    def fn(ctx: Context):
        bind(ctx)
        # Idea 100's split fraction (its pinned config) and its far-shell filter, so the band is calibrated on idea
        # 100's own calibration poses, never on rows its network was fit on (audit S2).
        cfg100 = json.loads((fc.REPO / CFG["idea100_config"]).read_text(encoding="utf-8"))
        val = float(cfg100["val_fraction"])
        bands: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, rec = ctx.out["meshes"][m], ctx.out["idea100"][m]
            tree = load_tree(ctx.root / ctx.out["trees"][m]["npz"])
            groups = int(ctx.out["trees"][m]["groups"])
            rows = read_rows(fc.REPO / rec["rows_train"])
            poses = read_poses(MS.measured_dir(m) / "poses.csv")
            feats = NODE.camera_features(poses[rows], info["rig_centre"], info["unit_radius"])
            node_vis = NODE.node_labels(read_bits(fc.REPO / rec["visible_train"], rows.size, groups), tree)
            bands[m] = {}
            for s in ctx.p["seeds"]:
                _, held = TN.split_holdout(rows.size, int(s), val)
                far = np.isin(np.asarray(MS.load_mesh(m).shell_id)[rows[held]], np.asarray(CFG95["far_shell_indices"]))
                if far.any():
                    held = held[far]
                probs = TN.predict_keep(fc.REPO / rec["seeds"][str(s)]["onnx"], feats[held])
                lo, hi = Q.choose_band(probs, node_vis[held], tree, drop_budget=float(CFG["drop_budget"]),
                                       rise_budget=float(CFG["rise_budget"]))
                bands[m][str(s)] = {"tau_lo": float(lo), "tau_hi": float(hi), "calibration_rows": int(held.size),
                                    "band_collapsed": bool(lo >= hi),
                                    "visible_node_share": float(node_vis[held].mean())}
                print(f"  {m} seed {s}: tau_lo {lo:.6g}, tau_hi {hi:.6g} on {held.size} calibration poses")
        return {"bands": bands}
    return Stage("train", guarded(fn), "per mesh and seed: idea 100's network read, tau_lo and tau_hi on its held-out poses")


def probs_stage() -> Stage:
    """Per mesh and seed: the network's keep probabilities for each held-out far cap view (one timed ONNX call per view,
    reported only), written as the tool's (views, N) float32 file; the holes of the band walk (visible groups it does not
    reach), reported only."""
    def fn(ctx: Context):
        bind(ctx)
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, rec = ctx.out["meshes"][m], ctx.out["idea100"][m]
            tree = load_tree(ctx.root / ctx.out["trees"][m]["npz"])
            groups = int(ctx.out["trees"][m]["groups"])
            n_nodes = int(tree.left.shape[0])
            cap = np.asarray(info["cap_far_rows"], np.int64)
            if not np.array_equal(read_rows(fc.REPO / rec["rows_cap"]), cap):
                raise fc.StepFailed(f"{m}: idea 100's held-out rows differ from idea 96's cap_far_rows")
            poses = read_poses(MS.measured_dir(m) / "poses.csv")
            feats = NODE.camera_features(poses[cap], info["rig_centre"], info["unit_radius"])
            visible = read_bits(fc.REPO / rec["visible_cap"], cap.size, groups)
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            out[m] = {}
            for s in ctx.p["seeds"]:
                onnx = fc.REPO / rec["seeds"][str(s)]["onnx"]
                rows_p, times = [], []
                for i in range(cap.size):
                    t0 = time.perf_counter()
                    p = TN.predict_keep(onnx, feats[i:i + 1])
                    times.append(time.perf_counter() - t0)
                    rows_p.append(p[0])
                probs = np.stack(rows_p)
                path = folder / f"probs_seed{int(s)}.bin"
                path.write_bytes(Q.probs_bytes(probs, n_nodes))
                band = ctx.out["bands"][m][str(s)]
                reached = Q.reached_groups(probs, band["tau_lo"], tree)
                pooled, worst = Q.hole_shares(visible, reached)
                out[m][str(s)] = {"probs": _rel(ctx, path), "views": int(cap.size), "nodes": n_nodes, "groups": groups,
                                  "inference_us_median": float(np.median(times)) * 1e6,
                                  "inference_us_mean": float(np.mean(times)) * 1e6,
                                  "groups_reached_mean": float(reached.sum(axis=1).mean()),
                                  "hole_share_pooled": pooled, "hole_share_worst_view": worst}
                print(f"  {m} seed {s}: {out[m][str(s)]['inference_us_median']:.1f} us per view (median), groups reached "
                      f"{out[m][str(s)]['groups_reached_mean']:.1f} of {groups}, hole share {pooled:.5f}")
        return {"probs": out}
    return Stage("probs", guarded(fn), "per held-out view and seed: the timed ONNX inference, the file the tool reads, the holes")


def timing_stage() -> Stage:
    """Per mesh: the tool with the A/A pair (allquery, allquery_b) and one learned arm per seed, on idea 96's cap views;
    the header and the rows checked."""
    def fn(ctx: Context):
        bind(ctx)
        seeds = [int(s) for s in ctx.p["seeds"]]
        timed: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{m}: {problem}")
            info = ctx.out["meshes"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            rows_file = write_rows(folder / "view_rows.txt", info["cap_far_rows"])
            prefix = folder / "run"
            bands = {s: (ctx.out["bands"][m][str(s)]["tau_lo"], ctx.out["bands"][m][str(s)]["tau_hi"]) for s in seeds}
            probs = {s: ctx.root / ctx.out["probs"][m][str(s)]["probs"] for s in seeds}
            # Exactly the tool's flags (nosp_x101_query_skip.cpp): it needs no bucket geometry, only the poses, the
            # view rows, the tree and the probabilities (main session: idea 92's tool_arguments would pass flags it rejects).
            args = [TOOL, *[str(a) for a in info["mesh_args"]], "--max-group", str(int(CFG95["max_group"])),
                    "--poses", str(MS.measured_dir(m) / "poses.csv"), "--view-rows", str(rows_file), "--out", str(prefix),
                    "--width", str(int(CFG95["width"])), "--height", str(int(CFG95["height"])), "--fovy", _num(info["fovy"]),
                    "--warmup", str(int(CFG["warmup"])), "--repeats", str(int(ctx.p["repeats"])),
                    "--order-seed", str(int(CFG["order_seed"])), *Q.arm_tokens(seeds, bands),
                    "--tree", str(ctx.root / ctx.out["trees"][m]["bin"]), *Q.probs_tokens(probs)]
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
            query_path = Path(f"{prefix}_query.csv")
            if not query_path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {query_path.name} (exit {proc.returncode})")
            header, rows = read_query_csv(query_path)
            problem = G.renderer_problem(header, CFG["renderer_required"])
            if problem:
                raise Incomplete(f"{m}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
            problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                         repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
            if problems:
                raise fc.StepFailed(f"{m}: query.csv header: " + "; ".join(problems))
            G.check_rows(rows, info["cap_far_rows"], Q.arm_names(seeds))
            timed[m] = {"dir": _rel(ctx, folder), "query": _rel(ctx, query_path), "header": dict(header)}
            print(f"  {m}: timed on {len(info['cap_far_rows'])} views, {len(Q.arm_names(seeds))} arms")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "per mesh: the tool on idea 96's cap views, the A/A pair and one learned arm per seed; "
                                        "header and rows checked")


def score_stage() -> Stage:
    """Per tier: the pooled A/A control (allquery_b / allquery), the pooled worst-seed median of the learned pass over the
    query-every-node pass with its joint CI (idea 93's pooled_core), and the figures reported beside them."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        arms = Q.arm_names(seeds)
        learned = [Q.learned_arm(s) for s in seeds]
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for m in order:
            info, timed = ctx.out["meshes"][m], ctx.out["timed"][m]
            renderer = G.renderer_problem(timed["header"], CFG["renderer_required"])
            if renderer:
                problems.append(f"{m}: {renderer}")
            _, rows = read_query_csv(ctx.root / timed["query"])
            views, directions = info["cap_far_rows"], np.asarray(info["direction_id"], np.int64)
            sums[m] = {}
            for arm in arms:
                gpu = G.series(rows, arm, views, "gpu_ns_median")
                cpu = G.series(rows, arm, views, "cpu_ns_median")
                sums[m][arm] = P.direction_sums(Q.pass_times(gpu, cpu, arm), directions, ids)
            per_mesh[m] = {"tier": info["tier"], "triangles": info["triangles"],
                           "queries_mean": {a: float(np.mean([r["queries"] for r in rows if r["arm"] == a])) for a in arms},
                           "kept_triangles_mean": {a: float(np.mean([r["kept_triangles"] for r in rows if r["arm"] == a]))
                                                   for a in arms},
                           "worst_seed_ratio": max(float(sums[m][a].sum() / sums[m]["allquery"].sum()) for a in learned),
                           "hole_share_pooled": {str(s): ctx.out["probs"][m][str(s)]["hole_share_pooled"] for s in seeds}}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(num_arms: List[str], den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [sums[m][a] for a in num_arms] for m in meshes},
                                      {m: sums[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m]["allquery_b"] for m in meshes}, {m: sums[m]["allquery"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(learned, "allquery", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate}
            ctx.metrics[f"median_ratio_vs_allquery_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_allquery_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled learned / query-every-node {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh, "bands": ctx.out["bands"], "probs": ctx.out["probs"]}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier or another GPU says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the pooled worst-seed median and its joint CI; "
                                       "reported figures")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh, bands, probs = scores["units"], scores["per_mesh"], scores["bands"], scores["probs"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_allquery": u["gate"]["median"],
                         "ci_upper_vs_allquery": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | (learned pass) / (query-every-node pass), pooled, worst seed | CI lower | CI upper | "
                 "A/A | A/A half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). N = {CFG['repeats']} timed rounds per "
                  f"query arm, order seed {CFG['order_seed']}.", "", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | queries per view: allquery, learned (each seed) | kept triangles: "
                  "allquery, learned (mean of seeds) | worst-seed ratio | hole share (pooled, per seed) |",
                  "|---|---|---:|---|---|---:|---|"]
        for unit, u in units.items():
            for m in u["meshes"]:
                s = per_mesh[m]
                q = s["queries_mean"]
                kt = s["kept_triangles_mean"]
                learned_q = ", ".join(f"{q[Q.learned_arm(x)]:.1f}" for x in ctx.p["seeds"])
                learned_kt = float(np.mean([kt[Q.learned_arm(x)] for x in ctx.p["seeds"]]))
                holes = ", ".join(f"{s['hole_share_pooled'][str(x)]:.5f}" for x in ctx.p["seeds"])
                lines.append(f"| {m} | {unit} | {s['triangles']} | {q['allquery']:.1f}; {learned_q} | "
                             f"{kt['allquery']:.0f}, {learned_kt:.0f} | {_f(s['worst_seed_ratio'])} | {holes} |")
        lines += ["", "## Band thresholds and inference per mesh (reported, never gated)", "",
                  "| mesh | seed | tau_lo | tau_hi | ONNX inference us per view (median) | groups reached (mean) | "
                  "hole share (worst view) |", "|---|---:|---:|---:|---:|---:|---:|"]
        for m, per_seed in bands.items():
            for s, b in per_seed.items():
                pr = probs[m][s]
                lines.append(f"| {m} | {s} | {b['tau_lo']:.6g} | {b['tau_hi']:.6g} | {pr['inference_us_median']:.1f} | "
                             f"{pr['groups_reached_mean']:.1f} of {pr['groups']} | {pr['hole_share_worst_view']:.5f} |")
        lines += ["", "## What this does not say", "",
                  "- The CPU and GPU parts are added, as if they never overlapped; a real frame overlaps them.",
                  "- The timed pass is one isolated view at a time, hot caches, one mesh resident; it is not a frame.",
                  "- The ONNX time is CPU, Python, one call per view; it is reported, not added to the pass time.",
                  "- The thresholds come from idea 100's held-out poses; a new scene or a moving object needs new labels.",
                  "- One laptop and GPU model (RTX 3080 Laptop). Holes are reported as raw data, not a caveat (owner round 45).",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a "
                  "verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config96=F96.CFG, warmup=int(CFG["warmup"]),
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"]]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds per query arm.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), train_stage(), probs_stage(), timing_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
