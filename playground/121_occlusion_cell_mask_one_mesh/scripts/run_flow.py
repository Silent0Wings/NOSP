"""
Idea 121 - one mesh on the GPU, a predicted 1/0 mask per spatial cell. Per size tier, on idea 96's 9 merged meshes, the GPU
time of drawing the predicted cells of one uploaded mesh (one glMultiDrawElements over the cells marked 1) against drawing
the full mesh, N = 512 repeated draws per timer query on the RTX 3080, idea 89's held-out far cap views. The mask comes from
idea 100's trained node network and its walk (tau from idea 100's own rule); the resident bytes of the masked arm must be at
most 1.10 x those of the full mesh. Plan: .ignore/implementation/plan_occlusion_cell_mask_one_mesh.md (sections 2, 3).
REDESIGNED gate (owner round 51 item 5, [ambigious] [need revision]), not yet run.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 87's gpu_core (G: tool arguments, CSV header
split, header and row checks, series), idea 93's direction_sums and pooled_core (P), idea 56's bootstrap draws (K), idea
73's CI constants (BAR), idea 95's mesh source (MS, bound to idea 95's output root of this mode) and size_core (Z).
Idea 100's node_core (tree, camera features, walk, tau) and train_nodes (held-out split, ONNX inference) are loaded by path
too; its trained networks, label files and config are read from its finished run, never retrained here.

    source      the pins (idea 96's, idea 95's and idea 100's code, configs and state.json, the groups.csv files) and the
                recorded outputs of idea 96 (inputs, check), idea 95 (prepare, costs) and idea 100 (labels, train) read
    tool        this idea's tool at its pin, then --self-check
    tree        per mesh: the binary tree over idea 79's group centroids (node_core.build_tree), as tree.npz with the flags
    mask        per mesh and seed: idea 100's network and its recorded tau (asserted against node_core.choose_tau
                on the held-out far poses), then per held-out far cap view the timed network call and the walk
                (node_core.walk_batch); the mask file the tool reads (non-removable cells always 1). Guards: a
                degenerate mask or a pooled hole share above 10 x idea 100's hole budget ends INCOMPLETE. Reported:
                the distance-rule and constant ablations
    draw        per mesh: the tool with arms full, full_b, mask_seedS, copies_seedS, backface_point; --draws 512
    score       per tier: the pooled A/A control (full_b / full), the pooled worst-seed median of masked / exact
                back-face culling at the camera point (backface_point) with its joint CI (idea 93's pooled_core):
                the gate. Reported: the same against the full mesh and copies, the 1.10 x memory figure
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
from typing import Any, Dict, List, Mapping, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import mask_core as M  # noqa: E402  (this idea's gate, arguments, mask and range layouts)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "cell_mask.json").read_text(encoding="utf-8"))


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
NODE = _load("idea100_node_core", CFG["idea100_node_core"])  # idea 100's tree, camera features, walk and tau
TN = _load("idea100_train_nodes", CFG["idea100_train_nodes"])  # idea 100's held-out split and ONNX inference

GATE = M.GATE
DECLARED = M.DECLARED
GATE_SPEC = M.GATE_SPEC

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


def train_seed_of(entry: Mapping[str, Any], s: int) -> int:
    """The seed idea 136's network was trained with, for the held-out split and tau: the recorded train_seed when present.
    It is S for every network except T100k_1 seed 1337 (train seed 1340, idea 136's usable-network rule). S stays the key."""
    return int(entry.get("train_seed", s))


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
        tree = NODE.Tree(left=z["left"], right=z["right"], group=z["group"], box_min=z["box_min"], box_max=z["box_max"],
                         triangles=z["triangles"])
        return tree, np.asarray(z["removable"], bool)


def read_draw_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_draw.csv: (header, rows). Each row has the columns of mask_core.DRAW_COLUMNS, typed; `ranges` is the number of
    glMultiDrawElements ranges of that view and arm (0 when nothing is drawn)."""
    with open(path, encoding="utf-8", newline="") as f:
        header, body = G.split_header(f.read().splitlines())
    reader = csv.DictReader(body)
    if tuple(reader.fieldnames or ()) != M.DRAW_COLUMNS:
        raise fc.StepFailed(f"{path}: columns {list(reader.fieldnames or [])} are not {list(M.DRAW_COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    try:
        for r in reader:
            rows.append({"view": int(r["view"]), "entry": int(r["entry"]), "arm": r["arm"],
                         "kept_triangles": int(r["kept_triangles"]), "median_ns": float(r["median_ns"]),
                         "min_ns": float(r["min_ns"]), "ranges": int(r["ranges"])})
    except (KeyError, ValueError) as exc:
        raise fc.StepFailed(f"{path}: a row does not parse ({exc})") from exc
    return header, rows


def _bytes_of(header: Mapping[str, str], arm: str) -> int:
    """The resident bytes the tool reports for one arm (header key bytes_<arm>), positive or a failed step."""
    key = f"bytes_{arm}"
    if key not in header:
        raise fc.StepFailed(f"the tool's header has no {key}")
    try:
        value = int(header[key])
    except ValueError as exc:
        raise fc.StepFailed(f"the tool's header {key} is not an integer ({exc})") from exc
    if value <= 0:
        raise fc.StepFailed(f"the tool's header {key} is {value}, not positive")
    return value


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE, the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/cell_mask.json): " + ", ".join(sorted(unpinned)))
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
            raise fc.StepFailed("configs/cell_mask.json group_pins do not name the groups.csv files of idea 95's prepare "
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
                seeds[str(s)] = {"onnx": _repo_rel(source100_root(ctx) / trained100[m][str(s)]["onnx"]),
                                 "tau": float(trained100[m][str(s)]["tau"]),
                                 "train_seed": train_seed_of(trained100[m][str(s)], int(s))}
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
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/121_occlusion_cell_mask_one_mesh/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/cell_mask.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        if CFG["order_seed"] is None:
            raise Incomplete("configs/cell_mask.json order_seed is not set; the tool's order rule needs it")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, then its --self-check")


def tree_stage() -> Stage:
    def fn(ctx: Context):
        trees: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            removable, centroid, triangles = read_groups(fc.REPO / ctx.out["meshes"][m]["groups"])
            tree = NODE.build_tree(centroid, triangles)
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            save_tree(folder / "tree.npz", tree, removable)
            trees[m] = {"npz": _rel(ctx, folder / "tree.npz"), "groups": int(centroid.shape[0]),
                        "nodes": int(tree.left.shape[0]), "removable_share": float(removable.mean())}
            print(f"  {m}: {trees[m]['groups']} groups, {trees[m]['nodes']} nodes, removable {trees[m]['removable_share']:.3f}")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "per mesh: the binary tree over idea 79's group centroids (node_core.build_tree)")


def _ablation(prob_cal: Any, prob_cap: Any, visible_cal: Any, visible_cap: Any, tree: Any, budget: float,
              removable: np.ndarray) -> Dict[str, Any]:
    """Reported only, never gated: the walk with a substitute keep score in place of the network. tau is chosen by idea 100's
    rule on the same calibration poses; the result is the tau, the drawn share and the pooled holes on the cap views."""
    tau = NODE.choose_tau(prob_cal, visible_cal, tree, budget, removable)
    kept, _ = NODE.walk_batch(prob_cap, tau, tree)
    mask = M.mask_rows(kept | ~removable[None, :])
    return {"tau": float(tau), "share_drawn": float(mask.mean()),
            "hole_share_pooled": float(M.hole_shares(visible_cap, mask)[0])}


def _distance_prob(cameras: Any, tree: Any, unit_radius: float) -> np.ndarray:
    """The distance rule in place of the network (reported ablation): keep score 1 / (1 + d / unit radius), d the distance from
    the camera to the centre of each tree node's box. (views, N) float64."""
    cam = np.asarray(cameras, np.float64)
    centre = 0.5 * (np.asarray(tree.box_min, np.float64) + np.asarray(tree.box_max, np.float64))
    d = np.linalg.norm(cam[:, None, :] - centre[None, :, :], axis=2)
    return 1.0 / (1.0 + d / float(unit_radius))


def mask_stage() -> Stage:
    """Per mesh and seed: idea 100's network (pinned) and its recorded tau (idea 100's train stage), read and asserted against
    node_core.choose_tau on the same held-out far poses; then per held-out far cap view the timed network call (reported,
    after a warm-up) and the walk (node_core.walk_batch). Cells that are not removable are always drawn, as idea 100 draws
    them. Guards, both ending the run INCOMPLETE before any draw: a degenerate mask (the network must decide something: the same
    on every view, more than 90 % of the views on one mask, keeps or drops everything, or the complement of the removable cells)
    and a pooled hole share above 10 x idea 100's hole budget. Per view, a view whose mask draws nothing on any seed is counted,
    reported and left out of the timed views of every arm. Reported only: a distance-rule and a constant ablation on the first
    seed's calibration poses."""
    def fn(ctx: Context):
        bind(ctx)
        cfg100 = json.loads((fc.REPO / CFG["idea100_config"]).read_text(encoding="utf-8"))
        val, budget = float(cfg100["val_fraction"]), float(cfg100["hole_budget"])
        far_shells = np.asarray(CFG95["far_shell_indices"])
        first_seed = int(ctx.p["seeds"][0])
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, rec = ctx.out["meshes"][m], ctx.out["idea100"][m]
            tree, removable = load_tree(ctx.root / ctx.out["trees"][m]["npz"])
            removable = np.asarray(removable, bool)
            groups = int(ctx.out["trees"][m]["groups"])
            shell_id = np.asarray(MS.load_mesh(m).shell_id)
            rows = read_rows(fc.REPO / rec["rows_train"])
            poses = read_poses(MS.measured_dir(m) / "poses.csv")
            feats = NODE.camera_features(poses[rows], info["rig_centre"], info["unit_radius"])
            visible = read_bits(fc.REPO / rec["visible_train"], rows.size, groups)
            cap = np.asarray(info["cap_far_rows"], np.int64)
            if not np.array_equal(read_rows(fc.REPO / rec["rows_cap"]), cap):
                raise fc.StepFailed(f"{m}: idea 100's held-out rows differ from idea 96's cap_far_rows")
            feats_cap = NODE.camera_features(poses[cap], info["rig_centre"], info["unit_radius"])
            visible_cap = read_bits(fc.REPO / rec["visible_cap"], cap.size, groups)
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            out[m] = {}
            masks: Dict[int, np.ndarray] = {}
            stats: Dict[int, Dict[str, Any]] = {}
            for s in ctx.p["seeds"]:
                onnx = fc.REPO / rec["seeds"][str(s)]["onnx"]
                _, held = TN.split_holdout(rows.size, train_seed_of(rec["seeds"][str(s)], int(s)), val)
                far = np.isin(shell_id[rows[held]], far_shells)
                if far.any():
                    held = held[far]
                tau_recorded = float(rec["seeds"][str(s)]["tau"])
                tau_here = NODE.choose_tau(TN.predict_keep(onnx, feats[held]), visible[held], tree, budget, removable)
                if abs(tau_here - tau_recorded) > 1e-12:
                    raise fc.StepFailed(f"{m} seed {s}: tau {tau_here!r} from the calibration poses differs from idea 100's "
                                        f"recorded tau {tau_recorded!r}")
                tau = tau_recorded
                TN.predict_keep(onnx, feats_cap[:1])  # warm-up: session construction is not timed (audit S2)
                rows_p, times = [], []
                for i in range(cap.size):
                    t0 = time.perf_counter()
                    p = TN.predict_keep(onnx, feats_cap[i:i + 1])
                    times.append(time.perf_counter() - t0)
                    rows_p.append(p[0])
                probs = np.stack(rows_p)
                kept, tested = NODE.walk_batch(probs, tau, tree)
                mask = M.mask_rows(kept | ~removable[None, :])
                reason = M.degenerate_reason(mask, removable)
                if reason:
                    raise Incomplete(f"BLOCKED: degenerate, {m} seed {s}: {reason}; the network decided nothing a baseline "
                                     "would not, so no verdict is read")
                pooled, worst = M.hole_shares(visible_cap, mask)
                problem = M.hole_problem(pooled, budget)
                if problem:
                    raise Incomplete(f"BLOCKED: holes, {m} seed {s}: {problem}")
                if int(s) == first_seed:
                    cameras_cal = poses[rows[held]]
                    cal_visible = visible[held]
                    out[m]["ablation"] = {
                        "distance": _ablation(_distance_prob(cameras_cal, tree, info["unit_radius"]),
                                              _distance_prob(poses[cap], tree, info["unit_radius"]),
                                              cal_visible, visible_cap, tree, budget, removable),
                        "constant": _ablation(np.full((held.size, int(tree.left.shape[0])), 0.5),
                                              np.full((cap.size, int(tree.left.shape[0])), 0.5),
                                              cal_visible, visible_cap, tree, budget, removable)}
                masks[int(s)] = mask
                stats[int(s)] = {"tau": float(tau), "tau_recomputed": float(tau_here), "calibration_rows": int(held.size),
                                 "groups": groups, "inference_us_median": float(np.median(times)) * 1e6,
                                 "inference_us_mean": float(np.mean(times)) * 1e6, "share_drawn": float(mask.mean()),
                                 "groups_drawn_mean": float(mask.sum(axis=1).mean()),
                                 "nodes_tested_mean": float(tested.mean()),
                                 "hole_share_pooled": pooled, "hole_share_worst_view": worst}
            # Per view: a view whose mask draws nothing on any seed would give an empty query; it is left out of every arm.
            empty = np.zeros(cap.size, bool)
            for s in masks:
                empty |= masks[s].sum(axis=1) == 0
            keep_index = [int(i) for i in np.flatnonzero(~empty)]
            if not keep_index:
                raise Incomplete(f"BLOCKED: {m}: no view has a mask that draws anything")
            out[m]["keep_index"] = keep_index
            out[m]["views_empty"] = int(empty.sum())
            for s in masks:
                path = folder / f"mask_seed{int(s)}.bin"
                path.write_bytes(M.mask_bytes(masks[s][keep_index]))
                out[m][str(s)] = {"mask": _rel(ctx, path), "views": len(keep_index), "views_empty": int(empty.sum()),
                                  **stats[s]}
                print(f"  {m} seed {s}: tau {stats[s]['tau']:.6g}, {stats[s]['inference_us_median']:.1f} us per view (median), "
                      f"drawn {stats[s]['share_drawn']:.3f}, hole share {stats[s]['hole_share_pooled']:.5f}, "
                      f"empty views {int(empty.sum())}")
            a_ = out[m]["ablation"]
            print(f"  {m}: ablations (reported) distance {a_['distance']['share_drawn']:.3f} drawn, "
                  f"constant {a_['constant']['share_drawn']:.3f} drawn")
        return {"mask": out}
    return Stage("mask", guarded(fn), "per mesh and seed: idea 100's network and recorded tau, the mask file per timed view, "
                                      "the degenerate, 90 % and hole guards, the empty views, the reported ablations")


def draw_stage() -> Stage:
    """Per mesh: the tool on the timed cap views (idea 96's cap views, less the views the mask stage left out) with arms full,
    full_b (A/A), full_copy, mask_seedS, copies_seedS, cells_backface_seedS and backface_point; the header, the bytes per arm,
    the rows and the views the tool skipped (header skipped_rows) checked."""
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
            keep_index = [int(i) for i in ctx.out["mask"][m]["keep_index"]]
            view_rows = [int(info["cap_far_rows"][i]) for i in keep_index]
            rows_file = write_rows(folder / "view_rows.txt", view_rows)
            prefix = folder / "run"
            masks = {s: ctx.root / ctx.out["mask"][m][str(s)]["mask"] for s in seeds}
            # Exactly the tool's flags (the C++ worker's CLI): the mesh, the poses, the view rows, the masks, the draw count.
            # The tool needs no tree and no probabilities: the walk is done here, offline, per view.
            args = [TOOL, *[str(a) for a in info["mesh_args"]], "--max-group", str(int(CFG95["max_group"])),
                    "--poses", str(MS.measured_dir(m) / "poses.csv"), "--view-rows", str(rows_file), "--out", str(prefix),
                    "--width", str(int(CFG95["width"])), "--height", str(int(CFG95["height"])), "--fovy", _num(info["fovy"]),
                    "--warmup", str(int(CFG["warmup"])), "--repeats", str(int(ctx.p["repeats"])),
                    "--draws", str(int(CFG["draws"])), "--order-seed", str(int(CFG["order_seed"])),
                    *M.arm_tokens(seeds, masks)]
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
            draw_path = Path(f"{prefix}_draw.csv")
            if not draw_path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {draw_path.name} (exit {proc.returncode})")
            header, rows = read_draw_csv(draw_path)
            problem = G.renderer_problem(header, CFG["renderer_required"])
            if problem:
                raise Incomplete(f"{m}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
            problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                         repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
            if problems:
                raise fc.StepFailed(f"{m}: draw.csv header: " + "; ".join(problems))
            skipped = {int(v) for v in str(header.get("skipped_rows", "")).split(",") if v.strip()}
            # The views timed: the mask stage's views less the ones the tool skipped (the same for every arm).
            position = [i for i in keep_index if int(info["cap_far_rows"][i]) not in skipped]
            if not position:
                raise Incomplete(f"{m}: the tool timed no view")
            arms = M.arm_names(seeds)
            resident = {arm: _bytes_of(header, arm) for arm in arms}
            G.check_rows(rows, [int(info["cap_far_rows"][i]) for i in position], arms)
            timed[m] = {"dir": _rel(ctx, folder), "draw": _rel(ctx, draw_path), "header": dict(header), "bytes": resident,
                        "position": position, "skipped_rows": sorted(skipped)}
            print(f"  {m}: drawn on {len(position)} views ({len(skipped)} skipped by the tool), {len(arms)} arms")
        return {"timed": timed}
    return Stage("draw", guarded(fn), "per mesh: the tool on the timed views, the A/A pair, full_copy, the masks, the copies, "
                                      "the cells and the backface arm; header, bytes, rows and skipped views checked")


def score_stage() -> Stage:
    """Per tier: the pooled A/A control (full_b / full), the pooled worst-seed median of the masked draw over exact back-face
    culling at the camera point (backface_point) with its joint CI (idea 93's pooled_core), which is the gate; reported only,
    the same statistic against the full mesh, the full mesh over full_copy, the decomposition (masked over cells, cells over
    backface), the copies and the resident-bytes figures. A failing control or a short tier is BLOCKED."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        arms = M.arm_names(seeds)
        masked = [M.mask_arm(s) for s in seeds]
        cells = [M.cells_arm(s) for s in seeds]
        bf = M.BACKFACE_ARM
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for m in order:
            info, timed = ctx.out["meshes"][m], ctx.out["timed"][m]
            renderer = G.renderer_problem(timed["header"], CFG["renderer_required"])
            if renderer:
                problems.append(f"{m}: {renderer}")
            _, rows = read_draw_csv(ctx.root / timed["draw"])
            views = [int(info["cap_far_rows"][i]) for i in timed["position"]]
            directions = np.asarray([int(info["direction_id"][i]) for i in timed["position"]], np.int64)
            sums[m] = {}
            for arm in arms:
                sums[m][arm] = P.direction_sums(M.gpu_times(G.series(rows, arm, views, "median_ns"), arm), directions, ids)
            bytes_full = timed["bytes"]["full"]
            memory = {str(s): M.memory_ratio(timed["bytes"][M.mask_arm(s)], bytes_full) for s in seeds}
            per_mesh[m] = {
                "tier": info["tier"], "triangles": info["triangles"], "views_timed": len(views),
                "views_skipped": len(info["cap_far_rows"]) - len(views),
                "worst_seed_ratio_vs_backface": max(float(sums[m][a].sum() / sums[m][bf].sum()) for a in masked),
                "worst_seed_ratio_vs_full": max(float(sums[m][a].sum() / sums[m]["full"].sum()) for a in masked),
                "worst_seed_ratio_vs_copies": max(float(sums[m][M.mask_arm(s)].sum() / sums[m][M.copies_arm(s)].sum())
                                                  for s in seeds),
                "worst_seed_mask_over_cells": max(float(sums[m][M.mask_arm(s)].sum() / sums[m][M.cells_arm(s)].sum())
                                                  for s in seeds),
                "worst_seed_cells_over_backface": max(float(sums[m][M.cells_arm(s)].sum() / sums[m][bf].sum())
                                                      for s in seeds),
                "full_over_full_copy": float(sums[m]["full"].sum() / sums[m]["full_copy"].sum()),
                "memory_ratio": memory, "memory_ratio_worst": max(memory.values()),
                "memory_ok": bool(max(memory.values()) <= M.MEMORY_FACTOR),
                "bytes": timed["bytes"],
                "queries_per_view": {a: float(np.mean([r["ranges"] for r in rows if r["arm"] == a])) for a in arms},
                "kept_triangles_mean": {a: float(np.mean([r["kept_triangles"] for r in rows if r["arm"] == a])) for a in arms},
                "share_drawn": {str(s): ctx.out["mask"][m][str(s)]["share_drawn"] for s in seeds},
                "hole_share_pooled": {str(s): ctx.out["mask"][m][str(s)]["hole_share_pooled"] for s in seeds}}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(num_arms: List[str], den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [sums[m][a] for a in num_arms] for m in meshes},
                                      {m: sums[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m]["full_b"] for m in meshes}, {m: sums[m]["full"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(masked, bf, meshes)
            vs_full = pooled(masked, "full", meshes)
            full_effect = pooled(["full"], "full_copy", meshes)
            memory_worst = max(per_mesh[m]["memory_ratio_worst"] for m in meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "vs_full": vs_full,
                           "full_over_full_copy": full_effect, "memory_ratio_worst": memory_worst,
                           "memory_ok": bool(memory_worst <= M.MEMORY_FACTOR)}
            ctx.metrics[f"median_ratio_vs_backface_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_backface_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"median_ratio_vs_full_{unit}"] = round(float(vs_full["median"]), 9)
            ctx.metrics[f"full_over_full_copy_{unit}"] = round(float(full_effect["median"]), 9)
            ctx.metrics[f"memory_ratio_worst_vs_full_{unit}"] = round(float(memory_worst), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled masked / backface_point {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), masked / full {_f(vs_full['median'])} (reported), full / full_copy "
                  f"{_f(full_effect['median'])} (reported), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %, memory worst {_f(memory_worst)} (reported)")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier or another GPU says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the pooled worst-seed median over exact back-face "
                                       "culling and its joint CI (the gate); the full-mesh, full_copy, decomposition and memory "
                                       "figures reported")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_backface": u["gate"]["median"],
                         "ci_upper_vs_backface": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))

        # Unearned (owner round 51): a PASS where a substitute for the network is at least as fast. The ablations are not
        # timed; 'as fast' is read as the share of cells drawn (the draw cost follows the cells drawn): the distance rule or the
        # constant draws no more cells than the network does (medians over the tier's meshes).
        unearned: Dict[str, str] = {}
        for unit, u in units.items():
            if not GATE_SPEC.unit_passes({"median_ratio_vs_backface": u["gate"]["median"],
                                          "ci_upper_vs_backface": u["gate"]["ci_upper"]}):
                continue
            net = float(np.median([np.mean([ctx.out["mask"][m][str(x)]["share_drawn"] for x in ctx.p["seeds"]])
                                   for m in u["meshes"]]))
            dist = float(np.median([ctx.out["mask"][m]["ablation"]["distance"]["share_drawn"] for m in u["meshes"]]))
            const = float(np.median([ctx.out["mask"][m]["ablation"]["constant"]["share_drawn"] for m in u["meshes"]]))
            if min(dist, const) <= net:
                unearned[unit] = (f"distance rule draws {dist:.3f} and constant {const:.3f} of the cells, the network "
                                  f"{net:.3f}")
        decision = result.verdict + (" (UNEARNED)" if result.verdict == "PASS" and unearned else "")
        note = DECLARED + ("" if not unearned else "; UNEARNED: " + "; ".join(f"{k}: {v}" for k, v in unearned.items()))

        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {decision}, {result.passed}/{result.total} tiers pass ({result.detail}).", ""]
        if unearned:
            lines += ["UNEARNED: " + "; ".join(f"{k}: {v}" for k, v in unearned.items()) + ".", ""]
        lines += ["| tier | meshes | (masked draw) / (exact back-face culling), pooled, worst seed | CI lower | CI upper | "
                  "A/A | A/A half-width | reported: masked / full | reported: full / full_copy | reported: memory worst "
                  "(masked / full, 1.10 x) | gate |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c, f, fc_ = u["gate"], u["control"], u["vs_full"], u["full_over_full_copy"]
            gate_word = "pass" if GATE_SPEC.unit_passes(row) else "fail"
            if row["unit"] in unearned:
                gate_word = "pass (unearned)"
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{_f(f['median'])} | {_f(fc_['median'])} | {_f(u['memory_ratio_worst'])} "
                         f"({'within' if u['memory_ok'] else 'over'}) | {gate_word} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). N = {CFG['draws']} draws per query, order seed "
                  f"{CFG['order_seed']}.", "", "## Per mesh (the gate's baseline, and the reported comparisons)", "",
                  "| mesh | tier | triangles | views timed / skipped | masked / backface_point (worst seed, gate) | "
                  "masked / full (worst seed) | masked / copies (worst seed) | masked / cells (worst seed: mask effect) | "
                  "cells / backface_point (worst seed: back-face effect) | full / full_copy (first-upload effect) | "
                  "kept triangles per view: full, backface_point, masked, cells, copies (mean of seeds) | "
                  "draw ranges per view: full, masked (mean of seeds) | bytes: full, masked, copies (mean of seeds) |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|"]
        for unit, u in units.items():
            for m in u["meshes"]:
                s = per_mesh[m]
                b, kt = s["bytes"], s["kept_triangles_mean"]
                masked_q = float(np.mean([s["queries_per_view"][M.mask_arm(x)] for x in ctx.p["seeds"]]))
                copies_b = float(np.mean([b[M.copies_arm(x)] for x in ctx.p["seeds"]]))
                masked_b = float(np.mean([b[M.mask_arm(x)] for x in ctx.p["seeds"]]))
                masked_t = float(np.mean([kt[M.mask_arm(x)] for x in ctx.p["seeds"]]))
                cells_t = float(np.mean([kt[M.cells_arm(x)] for x in ctx.p["seeds"]]))
                copies_t = float(np.mean([kt[M.copies_arm(x)] for x in ctx.p["seeds"]]))
                lines.append(f"| {m} | {unit} | {s['triangles']} | {s['views_timed']} / {s['views_skipped']} | "
                             f"{_f(s['worst_seed_ratio_vs_backface'])} | {_f(s['worst_seed_ratio_vs_full'])} | "
                             f"{_f(s['worst_seed_ratio_vs_copies'])} | {_f(s['worst_seed_mask_over_cells'])} | "
                             f"{_f(s['worst_seed_cells_over_backface'])} | {_f(s['full_over_full_copy'])} | "
                             f"{kt['full']:.0f}, {kt[M.BACKFACE_ARM]:.0f}, {masked_t:.0f}, {cells_t:.0f}, {copies_t:.0f} | "
                             f"{s['queries_per_view']['full']:.1f}, {masked_q:.1f} | "
                             f"{b['full']}, {masked_b:.0f}, {copies_b:.0f} |")
        lines += ["", "## Mask, inference and holes per mesh and seed (reported, never gated, except the guards)", "",
                  "| mesh | seed | tau (idea 100's record) | tau recomputed | calibration poses | views kept | views empty | "
                  "ONNX inference us per view (median) | cells drawn (share) | nodes tested (mean) | hole share "
                  "(pooled / worst view) |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for unit, u in units.items():
            for m in u["meshes"]:
                for x in ctx.p["seeds"]:
                    mk = ctx.out["mask"][m][str(x)]
                    hp = per_mesh[m]["hole_share_pooled"][str(x)]
                    lines.append(f"| {m} | {x} | {mk['tau']:.6g} | {mk['tau_recomputed']:.6g} | {mk['calibration_rows']} | "
                                 f"{mk['views']} | {mk['views_empty']} | {mk['inference_us_median']:.1f} | "
                                 f"{mk['share_drawn']:.3f} | {mk['nodes_tested_mean']:.1f} | {hp:.5f} / "
                                 f"{mk['hole_share_worst_view']:.5f} |")
        lines += ["", "## Ablations, the network replaced (reported, never gated; first seed's calibration poses)", "",
                  "| mesh | distance rule: tau, cells drawn, holes | constant 0.5: tau, cells drawn, holes | network, mean of "
                  "seeds: cells drawn |", "|---|---|---|---:|"]
        for unit, u in units.items():
            for m in u["meshes"]:
                ab = ctx.out["mask"][m]["ablation"]
                d, c = ab["distance"], ab["constant"]
                net = float(np.mean([ctx.out["mask"][m][str(x)]["share_drawn"] for x in ctx.p["seeds"]]))
                lines.append(f"| {m} | {d['tau']:.6g}, {d['share_drawn']:.3f}, {d['hole_share_pooled']:.5f} | "
                             f"{c['tau']:.6g}, {c['share_drawn']:.3f}, {c['hole_share_pooled']:.5f} | {net:.3f} |")
        lines += ["", "## What this does not say", "",
                  "- The masked arm draws every triangle of its kept cells: it has no per-triangle back-face culling. "
                  "backface_point and cells_backface cull per triangle at the camera point; the cells column above separates "
                  "the cell mask from that removal. The gate compares masked with backface_point as the owner chose.",
                  "- Views whose mask draws nothing, or that the tool skipped, are left out of every arm equally and counted.",
                  "- The mask is computed offline per view; the frame would pay the network call and the walk on top, reported "
                  "above and not added to the draw time.",
                  "- The timed pass is one isolated view at a time, hot caches, one mesh resident; it is not a frame.",
                  "- Holes are raw data; a pooled hole share above 10 x idea 100's hole budget ends the run INCOMPLETE. "
                  "Cells that are not removable are always drawn.",
                  "- The thresholds come from idea 100's held-out poses; a new scene or a moving object needs new labels.",
                  "- One laptop and GPU model (RTX 3080 Laptop); the resident bytes are the tool's own count of what it uploads "
                  "and are reported only (they hold by construction).",
                  "- A PASS with an ablation at least as fast (by cells drawn) is marked UNEARNED.",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a "
                  "verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


def _source_pin_paths() -> List[str]:
    """Every source file the run reads, of both modes: the state.json files, the groups.csv files and idea 100's label and
    network files (the pins of configs/cell_mask.json, checked by the source stage)."""
    out: List[str] = []
    for run in CFG["source_runs"].values():
        out += [f"{run['root']}/state.json", f"{run['idea95_root']}/state.json", f"{run['idea100_root']}/state.json"]
        out += list(run["group_pins"]) + list(run["idea100_pins"])
    return out


_PINNED = [*CFG["pins"], CFG["tool"], *F96.CFG["pins"], *F95.CFG["pins"], *_source_pin_paths()]

PARAMS = Params(
    # The digests of every pinned file (this idea's, idea 96's and 95's code, the tool, the source runs' state, group and
    # network files) are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config96=F96.CFG, warmup=int(CFG["warmup"]),
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in _PINNED}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds per arm, 512 draws per query.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=M.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), mask_stage(), draw_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
