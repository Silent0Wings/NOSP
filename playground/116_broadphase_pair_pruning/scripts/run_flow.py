"""
Idea 116 - a collision broad phase with learned pair pruning per region. Per size tier, on idea 96's 9 merged meshes, the CPU
time per frame of the learned broad phase (region lookup by descent of a k-d partition of the motion space, then
sort-and-sweep over the bodies in kept regions) against sort-and-sweep over all bodies, on held-out synthetic body motion,
with the pooled A/A control of the baseline. Missed overlapping pairs are reported only.

The hole budget is a ladder (owner round 51, item 9): the steps of hole_budget_ladder are run in order on the test scenes; the
first step whose gate passes with no degenerate network is chosen (else the last), and that one step is confirmed once on
fresh scenes (split `confirm`, its own seed). A network whose output is degenerate (the same on every view, keeps or drops
nearly everything, or changes nothing beyond the baseline) makes its step fail, and the confirmed step ends the run BLOCKED
if it is degenerate. A constant network and a distance rule are ablations, reported and never gated. The sort alone
(sort_only) is reported. A PASS where an ablation is at least as fast is marked PASS UNEARNED.

Plan: .ignore/implementation/plan_broadphase_pair_pruning.md. The gate is DECLARED by the owner (round 51, item 1, 2026-11-13).

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85, 89,
92 and 93); nothing of theirs is rebound or edited. Used from them: idea 93's pooled_core (P), idea 56's bootstrap draws (K),
idea 73's CI constants (BAR), idea 95's Z (tier names, group names, tier shortfalls) and F95.guarded. The mesh enters the
motion only through its bounds (the box of its group centroids).

    source    the pins and idea 96's and idea 95's recorded outputs (state.json, the groups.csv files), read, not re-run
    tool      the tool at its pin, then --self-check
    tree      per mesh: the bounds, a k-d partition of the motion space (64 cells) from the training scenes' centres
    motion    per mesh: the sanity check (a perfect region oracle keeps below oracle_share_max of the training bodies),
              then the test and confirm scenes' bodies files
    train     per mesh and seed: the region network on the train scenes; keep scores of calib, test and confirm; the
              constant and distance-rule ablations (same files)
    tau       per mesh, budget step and variant: the keep threshold on the calib scenes, taus.json
    timing    per mesh and split (test, confirm): the tool with sap, sap_b, sort_only and one learned arm per step and
              variant; header, rows, the sap parity and the region parity checked
    score     the ladder on the test split, the chosen step on the confirm split: pooled statistics, the A/A controls, the
              network guard, the ablations and the sort share (reported)
    summary   the gate (GateSpec, one row per tier, on the confirm split) and gate_summary.md with the ladder log

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import importlib.util
import json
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

import broadphase_pair_pruning_core as Q  # noqa: E402  (this idea's gate, scenes, regions, network and threshold)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "broadphase_pair_pruning.json").read_text(encoding="utf-8"))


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
F95, F93, F92, Z = F96.F95, F96.F93, F96.F92, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded
ABLATIONS = ("const", "dist", "lag")  # reported, never gated: a constant network, a distance rule and the lagged-contact rule
LADDER = [float(b) for b in CFG["hole_budget_ladder"]]  # owner round 51, item 9: strict first, then loosen
STEPS = [f"step{k}" for k in range(len(LADDER))]
EVAL, CONFIRM = "test", "confirm"
TIMED = (EVAL, CONFIRM)


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def variant_names(seeds: List[int]) -> List[str]:
    """The keep scores run through the tool: one per network seed, then the two ablations."""
    return [f"seed{s}" for s in seeds] + list(ABLATIONS)


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE, the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/broadphase_pair_pruning.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


def source95_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea95_root"]


def _rel(ctx: Context, path: Path) -> str:
    return path.relative_to(ctx.root).as_posix()


def read_groups(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """(centroid (G, 3), triangles (G,) int64) of idea 79's groups.csv (columns group, removable, cx, cy, cz, nx, ny, nz,
    cone, area, triangles). The group column must count 0..G-1 in order."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise fc.StepFailed(f"{path} has no groups")
    if [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise fc.StepFailed(f"{path}: the group column is not 0..G-1 in order")
    centroid = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
    triangles = np.asarray([int(r["triangles"]) for r in rows], np.int64)
    return centroid, triangles


def load_tree(ctx: Context, mesh: str) -> Dict[str, Any]:
    """The regions file of one mesh read back (float32 values, as the tool reads them), with the region extents."""
    info = ctx.out["trees"][mesh]
    tree = Q.read_regions(ctx.root / info["regions"])
    extent = np.asarray(info["extent"], np.float64)
    if tree["count"] != int(info["count"]) or extent.size != tree["count"]:
        raise fc.StepFailed(f"{mesh}: the regions file holds {tree['count']} regions, the flow recorded {info['count']}")
    tree["extent"] = extent
    return tree


def scenes_on_bounds(ctx: Context, split: str, lo: np.ndarray, hi: np.ndarray, diagonal: float) -> np.ndarray:
    """(scenes, frames, bodies, 6) boxes of one split on a box [lo, hi] (split_motion, seeded per split and scene)."""
    half = float(CFG["half_frac"]) * diagonal
    speed = float(CFG["speed_frac"]) * diagonal
    frames = int(ctx.p["frames"][split])
    return np.stack([Q.split_motion(split, s, lo, hi, int(CFG["bodies"]), frames, half, speed,
                                    spring=float(CFG["spring"]), damping=float(CFG["damping"]),
                                    rest_pairs=int(CFG["rest_pairs"]), rest_speed=float(CFG["rest_speed"]))
                     for s in range(int(ctx.p["scenes"][split]))])


def mesh_scenes(ctx: Context, mesh: str, split: str) -> np.ndarray:
    """The scenes of one split on one mesh's bounds (the only part of the mesh the motion uses)."""
    tree = ctx.out["trees"][mesh]
    return scenes_on_bounds(ctx, split, np.asarray(tree["bounds_min"], np.float64),
                            np.asarray(tree["bounds_max"], np.float64), float(tree["diagonal"]))


def region_of_scene(scene: np.ndarray, tree: Dict[str, Any]) -> Tuple[np.ndarray, np.ndarray]:
    """Region ids (frames, bodies) by the descent, and centres (frames, bodies, 3) of one scene."""
    cen = Q.body_centres(scene)
    reg = Q.region_ids(cen, tree["left"], tree["right"], tree["region"], tree["axis"], tree["split"])
    return reg, cen


def scene_inputs(scene: np.ndarray, tree: Dict[str, Any]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Region ids, centres and the overlap labels (frames, regions) of one scene, and the network's features of its frames.
    The labels of frame t are never used for frame t: the features read only frames t-1 and t-2 (region_features)."""
    reg, cen = region_of_scene(scene, tree)
    pairs = [Q.overlap_pairs(scene[t]) for t in range(scene.shape[0])]
    labels = Q.region_labels(reg, pairs, int(tree["count"]))
    return reg, cen, labels


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's and idea 95's finished runs of the same mode, read: every pinned file and state.json checked, the groups.csv
    files of idea 95's prepare stage pinned for each mesh; idea 96's inputs taken as they are (tiers, triangle counts)."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG.get("pins", {}), state96: run["state_sha256"], state95: run["idea95_state_sha256"],
                **run["group_pins"]}
        _pin_check(pins)
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs",) if s not in st96] + [s for s in ("prepare",) if s not in st95]
        if missing:
            raise Incomplete(f"idea 96's or idea 95's {ctx.mode} run lacks the stages {missing}")
        order = list(st96["inputs"]["outputs"]["order"])
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 has {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        inputs96 = st96["inputs"]["outputs"]["meshes"]
        prep95 = st95["prepare"]["outputs"]["meshes"]
        expected_groups = {(source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()
                           for m in order}
        if set(run["group_pins"]) != expected_groups:
            raise fc.StepFailed("configs/broadphase_pair_pruning.json group_pins do not name the groups.csv files of idea 95's "
                                f"prepare stage: expected {sorted(expected_groups)}")
        meshes: Dict[str, Any] = {}
        for m in order:
            meshes[m] = {"tier": inputs96[m]["tier"], "triangles": int(inputs96[m]["triangles"]),
                         "groups": (source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()}
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 95's groups.csv pinned for each")
        return {"meshes": meshes, "order": order}
    return Stage("source", guarded(fn), "the pins and idea 96's and idea 95's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/116_broadphase_pair_pruning/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/broadphase_pair_pruning.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "the tool at its pin, then its --self-check")


def tree_stage() -> Stage:
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        depth = int(CFG["region_depth"])
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            centroid, _ = read_groups(fc.REPO / info["groups"])
            lo, hi = centroid.min(axis=0), centroid.max(axis=0)  # the mesh's bounds: the only part of it the motion uses
            diagonal = float(np.linalg.norm(hi - lo))
            train = scenes_on_bounds(ctx, "train", lo, hi, diagonal)
            part = Q.kd_partition(Q.body_centres(train).reshape(-1, 3), lo, hi, depth)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            path = Q.write_regions(folder / "regions.bin", part["left"], part["right"], part["region"], part["axis"],
                                   part["split"], part["box_min"], part["box_max"])
            back = Q.read_regions(path)  # the float32 cells, as the tool reads them
            rmin, rmax = Q.region_boxes(back["region"], back["box_min"], back["box_max"])
            if rmin.shape[0] != 2 ** depth:
                raise fc.StepFailed(f"{mesh}: {rmin.shape[0]} cells, expected {2 ** depth}")
            out[mesh] = {"regions": _rel(ctx, path), "count": int(rmin.shape[0]),
                         "extent": np.linalg.norm(rmax - rmin, axis=1).tolist(),
                         "bounds_min": lo.tolist(), "bounds_max": hi.tolist(), "diagonal": diagonal, "tier": info["tier"]}
            print(f"  {mesh}: {rmin.shape[0]} k-d cells over the motion space (bounds diagonal {diagonal:.3f})")
        return {"trees": out}
    return Stage("tree", guarded(fn), "per mesh: the bounds and a k-d partition of the motion space into 64 cells")


def motion_stage() -> Stage:
    def fn(ctx: Context):
        files: Dict[str, Any] = {}
        oracle: Dict[str, float] = {}
        limit = float(CFG["oracle_share_max"])
        for mesh in ctx.out["order"]:
            # Sanity check (plan 3.1): a perfect region oracle must not keep nearly every body on the training scenes, or no
            # network can prune and the run can only block. Checked before anything is written for the mesh.
            tree = load_tree(ctx, mesh)
            regions = int(tree["count"])
            shares = []
            for scene in mesh_scenes(ctx, mesh, "train"):
                reg, _ = region_of_scene(scene, tree)
                pairs = [Q.overlap_pairs(scene[t]) for t in range(scene.shape[0])]
                shares.append(Q.oracle_kept_share(reg, pairs, regions))
            oracle[mesh] = float(np.mean(shares))
            if oracle[mesh] >= limit:
                raise Incomplete(f"{mesh}: a perfect region oracle keeps {oracle[mesh]:.3f} of the bodies on the training "
                                 f"scenes (limit {limit}); the motion gives the network nothing to prune (plan 3.1)")
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            files[mesh] = {}
            for split in TIMED:
                scenes = mesh_scenes(ctx, mesh, split)
                path = Q.write_bodies(folder / f"bodies_{split}.bin", scenes)
                files[mesh][f"bodies_{split}"] = _rel(ctx, path)
            print(f"  {mesh}: oracle keeps {oracle[mesh]:.3f} of the bodies (train)")
        return {"motion": files, "oracle_kept_share_train": oracle}
    return Stage("motion", guarded(fn), "per mesh: the sanity check (oracle kept share on the training scenes) and the test and "
                                        "confirm scenes' bodies files")


def _store(ctx: Context, folder: Path, mesh: str, key: str, split: str, arr: np.ndarray, networks: Dict[str, Any]) -> None:
    """Writes one variant's keep scores of one split: calib as npy (for the threshold), the others as the tool's binary.
    Audit 4 S1-3: a frame without history (t = 0) keeps every region for every variant (score 1.0, the top of the [0, 1]
    range; the tool keeps a region when its score >= tau and tau is one of the scores, so the frame is always kept)."""
    arr = Q.no_history_kept(arr)
    if split == "calib":
        path = folder / f"probs_calib_{key}.npy"
        np.save(path, arr)
    else:
        path = Q.write_probs(folder / f"probs_{split}_{key}.bin", arr)
    networks[f"probs_{split}"].setdefault(mesh, {})[key] = _rel(ctx, path)


def train_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        networks: Dict[str, Any] = {"probs_calib": {}, "probs_test": {}, "probs_confirm": {},
                                    "constant_regions": {"calib": {}, "test": {}, "confirm": {}},  # S2-4: per split
                                    "inference_us_per_frame": {}}
        for mesh in ctx.out["order"]:
            tree = load_tree(ctx, mesh)
            extent = tree["extent"]
            regions = int(tree["count"])
            features, labels = [], []
            for scene in mesh_scenes(ctx, mesh, "train"):
                reg, cen, lab = scene_inputs(scene, tree)
                features.append(Q.region_features(reg, cen, extent, lab).reshape(-1, len(Q.FEATURES)))
                labels.append(lab.reshape(-1))
            X, y = np.concatenate(features), np.concatenate(labels)
            if int(y.sum()) == 0:
                raise Incomplete(f"{mesh}: no region holds an overlapping pair in the train scenes; the network is not trained")
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            scenes_by_split = {split: mesh_scenes(ctx, mesh, split) for split in ("calib", *TIMED)}
            for split in networks["constant_regions"]:
                networks["constant_regions"][split][mesh] = {}
            networks["inference_us_per_frame"][mesh] = {}
            for seed in seeds:
                model = Q.fit_logistic(X, y, seed, epochs=int(CFG["epochs"]), lr=float(CFG["lr"]), l2=float(CFG["l2"]))
                key = f"seed{seed}"
                inference_ns, inference_frames = 0.0, 0
                scores: Dict[str, np.ndarray] = {}
                for split, scenes in scenes_by_split.items():
                    probs = np.zeros((scenes.shape[0], scenes.shape[1], regions), np.float32)
                    for s, scene in enumerate(scenes):
                        reg, cen, lab = scene_inputs(scene, tree)
                        feats = Q.region_features(reg, cen, extent, lab).reshape(-1, len(Q.FEATURES))
                        t0 = time.perf_counter()
                        probs[s] = Q.predict(model, feats).reshape(scene.shape[0], regions)
                        if split == EVAL:
                            inference_ns += (time.perf_counter() - t0) * 1e9
                            inference_frames += scene.shape[0]
                    scores[split] = probs
                    _store(ctx, folder, mesh, key, split, probs, networks)
                # Regions whose keep score is the same on every view of a split: the guard reads the count, per split (plan 3.7).
                for split in scores:
                    flat = scores[split].reshape(-1, regions)
                    networks["constant_regions"][split][mesh][key] = int(np.sum(np.ptp(flat, axis=0) == 0))
                # The network's inference time per frame (plan 3.7): measured outside the tool's timed loop; reported only.
                networks["inference_us_per_frame"][mesh][key] = inference_ns / 1e3 / max(inference_frames, 1)
                print(f"  {mesh} seed {seed}: {int(y.sum())} positive region-frames of {y.size}")
            # Ablations (plan 3.3): a constant at the training positive rate, and the distance rule on the previous frame's pairs.
            rate = float(y.mean())
            rmin, rmax = Q.region_boxes(tree["region"], tree["box_min"], tree["box_max"])
            if rmin.shape[0] != regions:
                raise fc.StepFailed(f"{mesh}: region boxes {rmin.shape[0]}, expected {regions}")
            for split, scenes in scenes_by_split.items():
                _store(ctx, folder, mesh, "const", split, np.full(scenes.shape[:2] + (regions,), rate, np.float32), networks)
                dist = np.stack([Q.distance_probs(scene, rmin, rmax) for scene in scenes]).astype(np.float32)
                _store(ctx, folder, mesh, "dist", split, dist, networks)
                # Audit 4 S1-1: the lagged-contact rule, no learned choice: (label at t-1 + 0.5 x label at t-2) / 1.5.
                lag = np.stack([Q.lag_scores(scene_inputs(scene, tree)[2]) for scene in scenes]).astype(np.float32)
                _store(ctx, folder, mesh, "lag", split, lag, networks)
            print(f"  {mesh}: ablations written (constant {rate:.4f}, distance rule, lagged-contact rule)")
        return {"networks": networks}
    return Stage("train", guarded(fn), "per mesh and seed: the region network on the train scenes; keep scores for calib, test "
                                       "and confirm; the constant and distance-rule ablations")


def tau_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        variants = variant_names(seeds)
        taus: Dict[str, Dict[str, Dict[str, float]]] = {}
        for mesh in ctx.out["order"]:
            tree = load_tree(ctx, mesh)
            regions = int(tree["count"])
            calib = mesh_scenes(ctx, mesh, "calib")
            scenes, frames, bodies, _ = calib.shape
            body_region = np.zeros((scenes * frames, bodies), np.int64)
            pf, pi, pj = [], [], []
            for s in range(scenes):
                reg, _ = region_of_scene(calib[s], tree)
                for t in range(frames):
                    n = s * frames + t
                    body_region[n] = reg[t]
                    pairs = Q.overlap_pairs(calib[s, t])
                    if pairs.size:
                        pf.append(np.full(pairs.shape[0], n, np.int64))
                        pi.append(pairs[:, 0])
                        pj.append(pairs[:, 1])
            empty = np.zeros(0, np.int64)
            pair_frame = np.concatenate(pf) if pf else empty
            pair_i = np.concatenate(pi) if pi else empty
            pair_j = np.concatenate(pj) if pj else empty
            taus[mesh] = {}
            for k, budget in enumerate(LADDER):
                taus[mesh][STEPS[k]] = {}
                for key in variants:
                    # Audit 4 S1-2: every variant, the distance rule included, gets its threshold at each step's budget.
                    probs = np.load(ctx.root / ctx.out["networks"]["probs_calib"][mesh][key]).reshape(scenes * frames, regions)
                    try:
                        tau = Q.choose_tau(probs, body_region, pair_frame, pair_i, pair_j, budget)
                    except ValueError as exc:
                        raise Incomplete(f"{mesh} {STEPS[k]} {key}: {exc}")
                    taus[mesh][STEPS[k]][key] = tau
                print(f"  {mesh}: budget {budget} -> tau for {len(variants)} variants over {pair_frame.size} calib pairs")
        path = ctx.stage_dir / "taus.json"
        path.write_text(json.dumps({"ladder": LADDER, "taus": taus}, indent=1), encoding="utf-8")
        return {"taus": taus, "taus_file": _rel(ctx, path)}
    return Stage("tau", guarded(fn), "per mesh, budget step and variant: the keep threshold on the calib scenes (missed share "
                                     f"at most each step of {LADDER})")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        variants = variant_names(seeds)
        warmup, repeats = int(CFG["warmup"]), int(ctx.p["repeats"])
        arms = ["sap", "sap_b", "sort_only"] + [f"learned_{s}_{v}" for s in STEPS for v in variants]
        out: Dict[str, Any] = {}
        for split in TIMED:
            scenes, frames = int(ctx.p["scenes"][split]), int(ctx.p["frames"][split])
            out[split] = {}
            for mesh in ctx.out["order"]:
                tree = ctx.out["trees"][mesh]
                folder = ctx.stage_dir / mesh / split
                folder.mkdir(parents=True, exist_ok=True)
                csv_path = folder / "run_broadphase.csv"
                dump_path = folder / "region_dump.bin"
                args: List[Any] = [TOOL, "--regions", ctx.root / tree["regions"],
                                   "--bodies", ctx.root / ctx.out["motion"][mesh][f"bodies_{split}"],
                                   "--warmup", str(warmup), "--repeats", str(repeats),
                                   "--order-seed", str(int(CFG["order_seed"])), "--out", folder / "run",
                                   "--dump-regions", dump_path,
                                   "--arm", "sap=sap", "--arm", "sap_b=sap", "--arm", "sort_only=sort"]
                for v in variants:
                    args += ["--probs", f"{v}={ctx.root / ctx.out['networks'][f'probs_{split}'][mesh][v]}"]
                for s in STEPS:
                    for v in variants:
                        tau = ctx.out["taus"][mesh][s][v]
                        args += ["--arm", f"learned_{s}_{v}=learned:{v}:{tau!r}"]
                proc = fc.run([str(a) for a in args], log=folder / "tool.log")
                if not (csv_path.is_file() and dump_path.is_file()):
                    raise fc.StepFailed(f"{mesh} {split}: the tool wrote no {csv_path.name} or no {dump_path.name} "
                                        f"(exit {proc.returncode})")
                header, rows = Q.read_rows(csv_path)
                problems = Q.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=warmup, repeats=repeats,
                                             scenes=scenes, frames=frames, bodies=int(CFG["bodies"]),
                                             regions=int(tree["count"]))
                if problems:
                    raise fc.StepFailed(f"{mesh} {split}: csv header: " + "; ".join(problems))
                try:
                    Q.check_rows(rows, scenes, frames, arms)
                except ValueError as exc:
                    raise fc.StepFailed(f"{mesh} {split}: {exc}")
                # The baseline finds every overlapping pair (the sweep is exact); a miss here is a tool bug, not a result.
                bad = [r for r in rows if r["arm"] in ("sap", "sap_b") and r["reported_pairs"] != r["true_pairs"]]
                if bad:
                    raise fc.StepFailed(f"{mesh} {split}: sort-and-sweep reports {bad[0]['reported_pairs']} pairs, "
                                        f"{bad[0]['true_pairs']} overlap (scene {bad[0]['scene']}, frame {bad[0]['frame']})")
                # The tool's region of every body equals the flow's region_ids, exactly (plan 3.2).
                tree_data = load_tree(ctx, mesh)
                test = mesh_scenes(ctx, mesh, split)
                expected = np.stack([region_of_scene(test[s], tree_data)[0] for s in range(scenes)])
                got = Q.read_dump(dump_path)
                if got.shape != expected.shape or not np.array_equal(got, expected):
                    raise fc.StepFailed(f"{mesh} {split}: the tool's region ids differ from region_ids in "
                                        f"{int(np.sum(got != expected)) if got.shape == expected.shape else 'shape'} entries")
                out[split][mesh] = {"csv": _rel(ctx, csv_path), "header": dict(header)}
                print(f"  {mesh} {split}: {len(rows)} rows, region ids equal region_ids")
        return {"timing": out}
    return Stage("timing", guarded(fn), "per mesh and split (test, confirm): the tool with sap, sap_b, sort_only and one learned "
                                        "arm per budget step and variant; header, rows, sap parity and region parity checked")


def _read_split(ctx: Context, split: str) -> Dict[str, Dict[str, Any]]:
    """Per mesh: the host, the bodies, and per arm the sums over frames of each scene (CPU, candidates, kept, reported)."""
    scenes = int(ctx.p["scenes"][split])
    data: Dict[str, Dict[str, Any]] = {}
    for mesh in ctx.out["order"]:
        header, rows = Q.read_rows(ctx.root / ctx.out["timing"][split][mesh]["csv"])
        arms = sorted({r["arm"] for r in rows})
        data[mesh] = {
            "host": header.get("host_cpu", ""), "bodies": int(header["bodies"]),
            "sums": {a: Q.column_sums(rows, a, "cpu_ns_median", scenes) for a in arms},
            "cand": {a: Q.column_sums(rows, a, "candidates", scenes) for a in arms},
            "kept": {a: Q.column_sums(rows, a, "kept_bodies", scenes) for a in arms},
            "reported": {a: Q.column_sums(rows, a, "reported_pairs", scenes) for a in arms},
            "truth": Q.column_sums(rows, "sap", "true_pairs", scenes),
        }
    return data


def _units(ctx: Context, data: Dict[str, Dict[str, Any]]) -> Dict[str, List[str]]:
    by_tier = {t: [m for m in ctx.out["order"] if ctx.out["trees"][m]["tier"] == t]
               for t in [t.name for t in Z.TIERS] + [Z.QUICK_TIER]}
    return {t: ms for t, ms in by_tier.items() if ms}


def _evaluate(ctx: Context, split: str, data: Dict[str, Dict[str, Any]], k: int) -> Dict[str, Any]:
    """One ladder step on one split: the per-tier statistics (gate, ablations, sort), the per-mesh figures, the network guard
    per seed, and the gate verdict over the tiers."""
    seeds = [int(s) for s in ctx.p["seeds"]]
    step = STEPS[k]
    scenes, frames = int(ctx.p["scenes"][split]), int(ctx.p["frames"][split])
    keep_max, keep_min = float(CFG["degenerate_keep_share_max"]), float(CFG["degenerate_keep_share_min"])
    learned = [f"learned_{step}_seed{s}" for s in seeds]
    draws = K.split_bootstrap_draws(scenes, BAR.CI_RESAMPLES, BAR.CI_SEED)
    level = BAR.CI_LEVEL
    degenerate: List[str] = []
    per_mesh: Dict[str, Any] = {}
    for mesh in ctx.out["order"]:
        d = data[mesh]
        sap = d["sums"]["sap"]
        for seed in seeds:
            a = f"learned_{step}_seed{seed}"
            reasons = Q.network_reasons(
                const_regions=int(ctx.out["networks"]["constant_regions"][split][mesh][f"seed{seed}"]),
                regions=int(ctx.out["trees"][mesh]["count"]),
                kept_share=float(d["kept"][a].sum() / (scenes * frames * d["bodies"])),
                candidate_ratio=float(d["cand"][a].sum() / d["cand"]["sap"].sum()), keep_max=keep_max, keep_min=keep_min)
            if reasons:
                degenerate.append(f"{split} {step} {mesh} seed {seed}: " + "; ".join(reasons))
        ablation = {}
        for name in ABLATIONS:
            a = f"learned_{step}_{name}"
            ablation[name] = {"ratio": float(d["sums"][a].sum() / sap.sum()),
                              "candidate_ratio": float(d["cand"][a].sum() / d["cand"]["sap"].sum()),
                              "kept_share": float(d["kept"][a].sum() / (scenes * frames * d["bodies"]))}
        per_mesh[mesh] = {
            "tier": ctx.out["trees"][mesh]["tier"], "regions": int(ctx.out["trees"][mesh]["count"]),
            "worst_seed_ratio": max(float(d["sums"][a].sum() / sap.sum()) for a in learned),
            "candidate_ratio": max(float(d["cand"][a].sum() / d["cand"]["sap"].sum()) for a in learned),
            "missed_share": max(float(1.0 - d["reported"][a].sum() / d["truth"].sum()) for a in learned)
            if d["truth"].sum() > 0 else float("nan"),
            "kept_share": max(float(d["kept"][a].sum() / (scenes * frames * d["bodies"])) for a in learned),
            "ablation": ablation,
            "sort_share": float(d["sums"]["sort_only"].sum() / sap.sum()),
            "inference_us_per_frame": max(float(v) for v in ctx.out["networks"]["inference_us_per_frame"][mesh].values()),
        }
    units: Dict[str, Any] = {}
    rows: List[Dict[str, Any]] = []
    for unit, meshes in _units(ctx, data).items():
        gate = P.pooled_median_ci({m: [data[m]["sums"][a] for a in learned] for m in meshes},
                                  {m: data[m]["sums"]["sap"] for m in meshes}, draws, level)
        abl = {name: P.pooled_median_ci({m: [data[m]["sums"][f"learned_{step}_{name}"]] for m in meshes},
                                        {m: data[m]["sums"]["sap"] for m in meshes}, draws, level) for name in ABLATIONS}
        srt = P.pooled_median_ci({m: [data[m]["sums"]["sort_only"]] for m in meshes},
                                 {m: data[m]["sums"]["sap"] for m in meshes}, draws, level)
        if not (np.isfinite(gate["median"]) and np.isfinite(gate["ci_upper"])):
            raise fc.StepFailed(f"{split} {step} {unit}: the pooled statistic is not finite; no verdict is read from it")
        units[unit] = {"meshes": meshes, "gate": gate, "ablation": abl, "sort": srt}
        rows.append({"unit": unit, "median_ratio_vs_sap": gate["median"], "ci_upper_vs_sap": gate["ci_upper"]})
    result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
    print(f"  {split} {step} (budget {LADDER[k]}): {result.verdict}, {result.passed}/{result.total} tiers pass, "
          f"{len(degenerate)} degenerate network(s)")
    return {"step": k, "budget": LADDER[k], "split": split, "units": units, "per_mesh": per_mesh,
            "degenerate": degenerate, "gate_rows": rows, "verdict": result.verdict, "passed": result.passed,
            "total": result.total, "detail": result.detail}


def score_stage() -> Stage:
    def fn(ctx: Context):
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        problems: List[str] = []
        data = {split: _read_split(ctx, split) for split in TIMED}
        for mesh in ctx.out["order"]:
            host = data[EVAL][mesh]["host"]
            if not CFG["cpu_required"]:
                problems.append(f"{mesh}: cpu_required is empty; the timing host is not named (host CPU {host!r})")
            elif CFG["cpu_required"] not in host:
                problems.append(f"{mesh}: host CPU {host!r} is not {CFG['cpu_required']!r}")
        # The pooled A/A control of each split (plan 3.7): it does not depend on the ladder step.
        controls: Dict[str, Dict[str, Any]] = {}
        for split in TIMED:
            draws = K.split_bootstrap_draws(int(ctx.p["scenes"][split]), BAR.CI_RESAMPLES, BAR.CI_SEED)
            controls[split] = {}
            for unit, meshes in _units(ctx, data[split]).items():
                control = P.pooled_control({m: data[split][m]["sums"]["sap_b"] for m in meshes},
                                           {m: data[split][m]["sums"]["sap"] for m in meshes}, draws, BAR.CI_LEVEL, limit, half)
                controls[split][unit] = control
                if control["fails"]:
                    problems.append(f"{split} {unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                    f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                    f"{100.0 * half:.2f} %)")
        # The ladder on the test split: the first step that passes with no degenerate network is chosen (else the last).
        ladder = [_evaluate(ctx, EVAL, data[EVAL], k) for k in range(len(LADDER))]
        chosen = next((r["step"] for r in ladder if not r["degenerate"] and r["verdict"] == "PASS"), len(LADDER) - 1)
        confirm = _evaluate(ctx, CONFIRM, data[CONFIRM], chosen)
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["trees"][m]["tier"] for m in ctx.out["order"]}, ctx.out["order"])
        for unit, u in confirm["units"].items():
            ctx.metrics[f"median_ratio_vs_sap_{unit}"] = round(float(u["gate"]["median"]), 9)
            ctx.metrics[f"ci_upper_vs_sap_{unit}"] = round(float(u["gate"]["ci_upper"]), 9)
        out = {"ladder": ladder, "chosen": chosen, "budget": LADDER[chosen], "confirm": confirm, "controls": controls,
               "problems": problems}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure is kept either way. A degenerate confirmed network ends the run first; then a failing control, a short
        # tier or another CPU, each of which says nothing about the arms.
        if confirm["degenerate"]:
            raise Incomplete("BLOCKED: degenerate network (plan 3.7, owner round 51 item 3): " + "; ".join(confirm["degenerate"]))
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "the hole-budget ladder on the test split, the chosen step confirmed on fresh scenes; the "
                                       "pooled A/A controls, the network guard and the ablations (reported)")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        confirm, ladder = scores["confirm"], scores["ladder"]
        units, per_mesh = confirm["units"], confirm["per_mesh"]
        rows = confirm["gate_rows"]
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        # Unearned (owner round 51, item 3): a passing tier is unearned when an ablation is at least as fast as the learned arm.
        unearned: Dict[str, str] = {}
        for row in rows:
            u = units[row["unit"]]
            if not GATE_SPEC.unit_passes(row):
                continue
            faster = Q.unearned_ablations({name: u["ablation"][name]["median"] for name in ABLATIONS}, u["gate"]["median"])
            if faster:
                unearned[row["unit"]] = ", ".join(faster)
        verdict_text = result.verdict + (" (PASS UNEARNED: an ablation is at least as fast in "
                                         + "; ".join(f"{t} ({a})" for t, a in unearned.items()) + ")" if unearned else "")
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision (confirm split, fresh scenes, step {confirm['step']}, hole budget {confirm['budget']}): "
                 f"{verdict_text}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "## Hole-budget ladder (test scenes; each step logged; owner round 51 item 9)", "",
                 "| step | hole budget | verdict on test | tiers passing | degenerate networks | chosen |",
                 "|---|---:|---|---:|---:|---|"]
        for r in ladder:
            lines.append(f"| {r['step']} | {r['budget']} | {r['verdict']} | {r['passed']}/{r['total']} | {len(r['degenerate'])} | "
                         f"{'yes' if r['step'] == scores['chosen'] else ''} |")
        lines += ["", f"The chosen step is confirmed once on fresh scenes (split `confirm`, seed {Q.SPLIT_SEEDS['confirm']}) that "
                  "were not used to choose it.", "", "| tier | meshes | learned / sort-and-sweep CPU (pooled, worst seed) | CI lower | "
                  "CI upper | A/A | A/A half-width | sort-only / sweep | gate | unearned |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], scores["controls"][CONFIRM][row["unit"]]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{_f(u['sort']['median'])} | {'pass' if GATE_SPEC.unit_passes(row) else 'fail'} | "
                         f"{'UNEARNED (' + unearned[row['unit']] + ')' if row['unit'] in unearned else '-'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the scenes resampled jointly across the tier's meshes "
                  f"({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Order seed {CFG['order_seed']}, "
                  f"{CFG['bodies']} bodies per scene.", "", "## Ablations, pooled per tier (reported, never gated)", "",
                  "| tier | constant network, learned / sweep | distance rule, learned / sweep | lagged-contact rule, learned / "
                  "sweep |", "|---|---:|---:|---:|"]
        for unit, u in units.items():
            lines.append(f"| {unit} | {_f(u['ablation']['const']['median'])} | {_f(u['ablation']['dist']['median'])} | "
                         f"{_f(u['ablation']['lag']['median'])} |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | regions | worst-seed ratio | candidate pairs ratio | missed overlapping share | kept bodies "
                  "share | const ratio | dist ratio | sort-only share | network inference us per frame |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {s['tier']} | {s['regions']} | {_f(s['worst_seed_ratio'])} | "
                         f"{_f(s['candidate_ratio'])} | {_f(s['missed_share'])} | {_f(s['kept_share'])} | "
                         f"{_f(s['ablation']['const']['ratio'])} | {_f(s['ablation']['dist']['ratio'])} | "
                         f"{_f(s['sort_share'])} | {_f(s['inference_us_per_frame'])} |")
        lines += ["", "## What this does not say", "",
                  "- The network runs offline; its inference is not in the timed loop (plan 116 section 5).",
                  "- The lagged labels (the network's features and the lagged-contact rule) come from the full overlap set of every "
                  "body, which the pruned sweep does not see: in an engine a dropped region's contact stays unseen, so the missed "
                  "pairs there could be higher than reported here (audit 4 S1-4).",
                  "- The baseline is one-axis sort-and-sweep, cold each pass; a uniform grid, a dynamic BVH or a kept sort order is not in this gate.",
                  "- The motion is synthetic (three attractors on springs); a real scene needs its own data.",
                  "- The regions are a k-d partition of the motion space fitted on the training scenes; the mesh enters only through its bounds.",
                  "- The tiers differ only in their meshes' bounds; every tier times 512 bodies.",
                  "- Frames inside a scene are correlated; the bootstrap resamples 16 scenes per tier, so the CI is optimistic.",
                  "- Missed overlapping pairs are reported as raw data; the hole budget is set on the calib scenes.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier, confirm split)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values()),
                                           *(f"{r['idea95_root']}/state.json" for r in CFG["source_runs"].values())]}),
    # Full: idea 96's 9 merged meshes, three seeds, 16 test and 16 confirm scenes of 100 frames, 20 timed rounds.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), scenes=dict(CFG["scenes"]), frames=dict(CFG["frames"]),
              repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, a few scenes, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), scenes=dict(CFG["quick_scenes"]), frames=dict(CFG["quick_frames"]),
               repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), motion_stage(), train_stage(), tau_stage(), timing_stage(),
          score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
