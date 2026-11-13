"""
Idea 118 - a learned refit-or-rebuild decision per tree node in moving scenes. Per size tier, on idea 96's 9 merged meshes, the
CPU time of one tree update per frame of 8 held-out deterministic moving-object paths: the learned rule (refit every box, then
rebuild the subtrees the network marks) against the baseline (refit every frame, rebuild the whole tree when its SAH sum has
grown past 1.2 times its value after the last rebuild). Idea 118's tool times both (single thread, steady_clock). Idea 100's
tree helpers (its flow's read_groups, save_tree, load_tree and its node_core) and idea 96's flow (meshes, pooled_core, the
bootstrap draws, the CI constants) are loaded by path. Plan: .ignore/implementation/plan_refit_or_rebuild.md (sections 2, 3.7).

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); idea 100's flow is loaded the same way (it loads idea 96's). Nothing of theirs is rebound or edited.

    source     the pins and idea 96's and idea 95's recorded outputs (inputs, prepare), read, not re-run
    tool       idea 118's tool at its pin, then --self-check
    tree       per mesh: group boxes from idea 79's centroid and area, idea 100's build_tree, the tree files (tool layout)
    motion     per mesh: split_motion_paths (24 paths of 32 frames, seeded), the motion file (tool layout)
    train      per mesh and seed: the logistic network on 12 training paths, tau on 4 calibration paths, the probability file
    timing     per mesh: the tool on the 8 held-out paths, arms baseline, baseline_b (A/A) and learned per seed
    score      per tier: the pooled A/A control (baseline_b / baseline) and the pooled worst-seed median with its joint CI
    summary    the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import importlib.util
import json
import subprocess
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

import refit_or_rebuild_core as Q  # noqa: E402  (this idea's gate, tree update, network, threshold and motion paths)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "refit_or_rebuild.json").read_text(encoding="utf-8"))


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
F100 = _load("idea100_flow", CFG["idea100_flow"])  # its read/save/load of the tree, and its node_core (Q100)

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


def source95_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea95_root"]


def source96_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root"]


def split_ids() -> Dict[str, List[int]]:
    """Path ids by role: training, calibration and the held-out timed paths (the gate's bootstrap units)."""
    s = CFG["split"]
    train = list(range(int(s["train"])))
    calib = list(range(int(s["train"]), int(s["train"]) + int(s["calib"])))
    held = list(range(int(s["train"]) + int(s["calib"]), int(s["paths"])))
    return {"train": train, "calib": calib, "held": held}


# -- binary layouts (the tool's inputs) ---------------------------------------------------------------------------------

def read_group_table(path: Path) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(removable (G,) bool, centre (G, 3), area (G,), triangles (G,) int64) of idea 79's groups.csv (columns group,
    removable, cx, cy, cz, nx, ny, nz, cone, area, triangles). The group column must count 0..G-1 in order."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise fc.StepFailed(f"{path} has no groups")
    if [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise fc.StepFailed(f"{path}: the group column is not 0..G-1 in order")
    removable = np.asarray([r["removable"].strip().lower() in ("1", "true") for r in rows], bool)
    centre = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
    area = np.asarray([float(r["area"]) for r in rows], np.float64)
    triangles = np.asarray([int(r["triangles"]) for r in rows], np.int64)
    return removable, centre, area, triangles


def write_tool_tree(path: Path, tree: Any, box_min: np.ndarray, box_max: np.ndarray) -> Path:
    """The tool's tree file: int32 N, then left[N], right[N], group[N], then float32 box_min[3N], box_max[3N]."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(tree.left.shape[0])
    with open(path, "wb") as f:
        np.array([n], "<i4").tofile(f)
        for arr in (tree.left, tree.right, tree.group):
            np.asarray(arr, "<i4").tofile(f)
        np.asarray(box_min, "<f4").reshape(-1).tofile(f)
        np.asarray(box_max, "<f4").reshape(-1).tofile(f)
    return path


def write_motion_bin(path: Path, paths: np.ndarray) -> Path:
    """The tool's motion file: int32 P, F, G, then float32 (P, F, G, 6) row-major."""
    path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(paths)
    with open(path, "wb") as f:
        np.array(arr.shape[:3], "<i4").tofile(f)
        arr.astype("<f4").reshape(-1).tofile(f)
    return path


def read_motion_bin(path: Path) -> np.ndarray:
    with open(path, "rb") as f:
        p, frames, groups = (int(v) for v in np.fromfile(f, "<i4", 3))
        data = np.fromfile(f, "<f4")
    if data.size != p * frames * groups * 6:
        raise fc.StepFailed(f"{path}: {data.size} values for {p} paths, {frames} frames, {groups} groups")
    return data.astype(np.float64).reshape(p, frames, groups, 6)


def write_probs_bin(path: Path, probs: np.ndarray) -> Path:
    """The tool's probability file: int32 P, F, N, then float32 (P, F, N) row-major."""
    path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(probs)
    with open(path, "wb") as f:
        np.array(arr.shape, "<i4").tofile(f)
        arr.astype("<f4").reshape(-1).tofile(f)
    return path


def read_update_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    """(header, rows) of the tool's PREFIX_update.csv: `#` lines are key=value, the rest is a CSV table."""
    header: Dict[str, str] = {}
    body: List[str] = []
    with open(path, encoding="utf-8", newline="") as f:
        for line in f:
            if line.startswith("#"):
                if "=" in line:
                    k, v = line[1:].strip().split("=", 1)
                    header[k.strip()] = v.strip()
            else:
                body.append(line)
    return header, list(csv.DictReader(body))


def header_problems(header: Dict[str, str], order_seed: int, warmup: int, repeats: int, allow_battery: bool) -> List[str]:
    out: List[str] = []
    for key, want in (("order_seed", order_seed), ("warmup", warmup), ("repeats", repeats)):
        if header.get(key) != str(want):
            out.append(f"{key} {header.get(key)!r}, expected {want}")
    if header.get("ac_power") == "0" and not allow_battery:
        out.append("the laptop was on battery")
    return out


def gpu_name() -> str:
    """The first GPU's name as nvidia-smi reports it, or '' when nvidia-smi is missing or fails (recorded, not timed)."""
    try:
        text = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True,
                              check=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[0] if lines else ""


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE, the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/refit_or_rebuild.json): " + ", ".join(sorted(unpinned)))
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
    """Idea 96's finished run of the same mode (inputs) and idea 95's (prepare), read: every pinned file checked, then the
    outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG["pins"], **F95.CFG["pins"], state96: run["state_sha256"],
                state95: run["idea95_state_sha256"], **run["group_pins"]}
        _pin_check(pins)
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs",) if s not in st96] + [s for s in ("prepare",) if s not in st95]
        # Idea 96's inputs and idea 95's prepare are the only recorded outputs this idea reads.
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
            raise fc.StepFailed("configs/refit_or_rebuild.json group_pins do not name the groups.csv files of idea 95's "
                                f"prepare stage: expected {sorted(expected_groups)}")
        meshes: Dict[str, Any] = {}
        for m in order:
            e = inputs96[m]
            meshes[m] = {"triangles": int(e["triangles"]), "tier": e["tier"],
                         "groups": (source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()}
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 95's groups.csv pinned for each")
        return {"meshes": meshes, "order": order}
    return Stage("source", guarded(fn), "the pins and idea 96's and idea 95's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/118_refit_or_rebuild/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/refit_or_rebuild.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "idea 118's tool at its pin, then its --self-check")


def tree_stage() -> Stage:
    """Per mesh: the group boxes (idea 79's centroid and area), idea 100's build_tree over the centroids (the frame-0 tree),
    its save (npz, idea 100's layout) and the tool's tree file with the frame-0 refit boxes."""
    def fn(ctx: Context):
        trees: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            removable, centre, area, triangles = read_group_table(fc.REPO / ctx.out["meshes"][m]["groups"])
            boxes = Q.group_boxes_from_table(centre, area)
            tree = Q.build_tree(centre, triangles)
            bmin, bmax = Q.refit_boxes(tree, boxes[:, :3], boxes[:, 3:])
            npz = ctx.stage_dir / m / "tree.npz"
            F100.save_tree(npz, tree, removable)
            bin_path = write_tool_tree(ctx.stage_dir / m / "tree.bin", tree, bmin, bmax)
            trees[m] = {"npz": _rel(ctx, npz), "bin": _rel(ctx, bin_path), "groups": int(centre.shape[0]),
                        "nodes": int(tree.left.shape[0])}
            print(f"  {m}: {trees[m]['groups']} groups, {trees[m]['nodes']} nodes")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "per mesh: the boxes of idea 79's groups, idea 100's build_tree, the tree files")


def motion_stage() -> Stage:
    """Per mesh: 24 seeded moving-object paths of 32 frames (split_motion_paths), written in the tool's layout."""
    def fn(ctx: Context):
        motions: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            _, centre, area, _ = read_group_table(fc.REPO / ctx.out["meshes"][m]["groups"])
            boxes0 = Q.group_boxes_from_table(centre, area)
            paths = Q.split_motion_paths(boxes0, int(CFG["split"]["paths"]), int(CFG["frames"]), int(CFG["motion_seed"]),
                                         slab_share=float(CFG["motion"]["slab_share"]), turn=float(CFG["motion"]["turn"]),
                                         shift=float(CFG["motion"]["shift"]))
            path = write_motion_bin(ctx.stage_dir / m / "motion.bin", paths)
            motions[m] = {"file": _rel(ctx, path), "paths": int(paths.shape[0]), "frames": int(paths.shape[1]),
                          "groups": int(paths.shape[2])}
            print(f"  {m}: {motions[m]['paths']} paths of {motions[m]['frames']} frames")
        return {"motions": motions}
    return Stage("motion", guarded(fn), "per mesh: 24 seeded moving-object paths (training, calibration, held out)")


def train_stage() -> Stage:
    """Per mesh: the frame tables of every path (plan 3.5), then per seed the logistic network on the training paths' inner
    nodes, tau on the calibration paths, the probabilities of every path. The tables file keeps the SAH totals for the
    reported quality."""
    def fn(ctx: Context):
        sp = split_ids()
        trained: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            tree, _ = F100.load_tree(ctx.root / ctx.out["trees"][m]["npz"])
            motion = read_motion_bin(ctx.root / ctx.out["motions"][m]["file"])
            # TODO(main session): labels use the frame-0 topology, not the learned arm's own states after rebuilds (plan section 4).
            tables = [Q.frame_tables(tree, motion[p]) for p in range(motion.shape[0])]
            feats = np.stack([t["features"] for t in tables])  # (P, F, N, 5)
            good = np.stack([t["good"] for t in tables])  # (P, F, N)
            inner = tables[0]["inner"]  # (N,)
            sa_fresh_total = np.stack([t["sa_fresh"].sum(axis=1) for t in tables])  # (P, F)
            sa_refit_total = np.stack([t["sa_refit"].sum(axis=1) for t in tables])
            n = int(inner.shape[0])
            tables_path = ctx.stage_dir / m / "tables.npz"
            tables_path.parent.mkdir(parents=True, exist_ok=True)
            np.savez(tables_path, sa_fresh_total=sa_fresh_total, sa_refit_total=sa_refit_total)
            rows_x = feats[sp["train"]][:, :, inner, :].reshape(-1, feats.shape[-1])
            rows_y = good[sp["train"]][:, :, inner].reshape(-1)
            seeds: Dict[str, Any] = {}
            for s in ctx.p["seeds"]:
                w = Q.fit_logistic(rows_x, rows_y, steps=int(CFG["fit_steps"]), rate=float(CFG["fit_rate"]),
                                   l2=float(CFG["fit_l2"]))
                probs = Q.predict_keep(w, feats.reshape(-1, feats.shape[-1])).reshape(feats.shape[0], feats.shape[1], n)
                calib_p = probs[sp["calib"]].reshape(-1, n)
                calib_good = (good[sp["calib"]] & inner[None, None, :]).reshape(-1, n)
                tau = Q.choose_refit_tau(calib_p, calib_good, Q.BUDGET_REBUILT)
                calib_total = max(int(calib_good.sum()), 1)
                share = float((calib_good & (calib_p < tau)).sum()) / calib_total
                probs_path = write_probs_bin(ctx.stage_dir / m / f"probs_seed{s}.bin", probs)
                seeds[str(s)] = {"probs": _rel(ctx, probs_path), "tau": tau, "calib_rebuild_share": share,
                                 "train_good_share": float(rows_y.mean()), "weights": [float(v) for v in w]}
                print(f"  {m} seed {s}: tau {_num(tau)}, calibration rebuild share {share:.4f}")
            trained[m] = {"seeds": seeds, "tables": _rel(ctx, tables_path), "nodes": n}
        return {"trained": trained}
    return Stage("train", guarded(fn), "per mesh and seed: the logistic network, tau on the calibration paths, the "
                                       "probability file of every path")


def timing_stage() -> Stage:
    """Per mesh: the tool on the 8 held-out paths, arms baseline, baseline_b and learned per seed. The GPU name is recorded
    first: the RTX 3080 check is part of the gate (the score stage reads it)."""
    def fn(ctx: Context):
        sp = split_ids()
        name = gpu_name()
        print(f"  GPU named by nvidia-smi: {name or 'none'}")
        timed: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            tree_bin = ctx.root / ctx.out["trees"][m]["bin"]
            motion = ctx.root / ctx.out["motions"][m]["file"]
            args: List[str] = [str(TOOL), "--tree", str(tree_bin), "--motion", str(motion)]
            arms = ["baseline=baseline", "baseline_b=baseline"]
            for s in ctx.p["seeds"]:
                info = ctx.out["trained"][m]["seeds"][str(s)]
                args += ["--probs", f"seed{s}={ctx.root / info['probs']}"]
                arms.append(f"learned_seed{s}=learned:seed{s}:{_num(info['tau'])}")
            for arm in arms:
                args += ["--arm", arm]
            prefix = folder / "run"
            args += ["--path-ids", ",".join(str(p) for p in sp["held"]), "--warmup", str(int(CFG["warmup"])),
                     "--repeats", str(ctx.p["repeats"]), "--order-seed", str(int(CFG["order_seed"])), "--out", str(prefix)]
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{m}: the tool reports the laptop on battery; plug in and re-run")
            csv_path = Path(f"{prefix}_update.csv")
            if not csv_path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {csv_path.name} (exit {proc.returncode})")
            header, rows = read_update_csv(csv_path)
            problems = header_problems(header, int(CFG["order_seed"]), int(CFG["warmup"]), ctx.p["repeats"],
                                       bool(CFG["allow_battery"]))
            if problems:
                raise fc.StepFailed(f"{m}: update.csv header: " + "; ".join(problems))
            expected = len(sp["held"]) * int(CFG["frames"]) * len(arms)
            if len(rows) != expected:
                raise fc.StepFailed(f"{m}: {len(rows)} rows, expected {expected}")
            timed[m] = {"csv": _rel(ctx, csv_path), "header": dict(header), "gpu": name}
            print(f"  {m}: {len(rows)} rows timed")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "per mesh: the tool on the 8 held-out paths, baseline, baseline_b and learned "
                                        "arms, header and rows checked")


def score_stage() -> Stage:
    """Per tier: the pooled A/A control of the baseline and the pooled worst-seed median of the learned update with its joint
    CI (the held-out path ids resampled jointly). Tree quality and the rebuild counts are reported."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        sp = split_ids()
        held = sp["held"]
        pos = {p: i for i, p in enumerate(held)}
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        arms = ["baseline", "baseline_b"] + [f"learned_seed{s}" for s in seeds]
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for m in order:
            _, rows = read_update_csv(ctx.root / ctx.out["timed"][m]["csv"])
            acc = {a: np.zeros(len(held)) for a in arms}
            quality: Dict[str, List[float]] = {a: [] for a in arms}
            roots: Dict[str, List[int]] = {a: [] for a in arms}
            with np.load(ctx.root / ctx.out["trained"][m]["tables"]) as z:
                fresh = np.asarray(z["sa_fresh_total"])
            for r in rows:
                p, f, arm = int(r["path"]), int(r["frame"]), r["arm"]
                if p in pos and arm in acc:
                    acc[arm][pos[p]] += float(r["update_ns_median"])
                    quality[arm].append(float(r["sah_sum"]) / max(float(fresh[p, f]), 1e-12))
                    roots[arm].append(int(r["rebuilt_roots"]))
            sums[m] = acc
            per_mesh[m] = {"tier": ctx.out["meshes"][m]["tier"], "triangles": ctx.out["meshes"][m]["triangles"],
                           "sah_vs_fresh": {a: float(np.mean(quality[a])) for a in arms if quality[a]},
                           "rebuilt_roots_mean": {a: float(np.mean(roots[a])) for a in arms if roots[a]},
                           "gpu": ctx.out["timed"][m]["gpu"]}
        draws = K.split_bootstrap_draws(len(held), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(num_arms: List[str], den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [sums[m][a] for a in num_arms] for m in meshes},
                                      {m: sums[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m]["baseline_b"] for m in meshes}, {m: sums[m]["baseline"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled([f"learned_seed{s}" for s in seeds], "baseline", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate,
                           "reported": {"learned_vs_baseline_seed1337": pooled(["learned_seed1337"], "baseline", meshes)
                                        if 1337 in seeds else None}}
            ctx.metrics[f"median_ratio_vs_baseline_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_baseline_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled learned / baseline {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        for m in order:
            if ctx.out["timed"][m]["gpu"] and "RTX 3080" not in ctx.out["timed"][m]["gpu"]:
                problems.append(f"{m}: the GPU named by nvidia-smi is {ctx.out['timed'][m]['gpu']!r}, not the RTX 3080")
            if not ctx.out["timed"][m]["gpu"]:
                problems.append(f"{m}: nvidia-smi named no GPU")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier or another GPU says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control of the baseline, the pooled worst-seed median of the "
                                       "learned update and its joint CI; reported figures")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_baseline": u["gate"]["median"],
                         "ci_upper_vs_baseline": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | learned / baseline update CPU time (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the held-out motion path ids resampled jointly across the tier's meshes "
                  f"({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). {CFG['frames']} frames per path, order seed "
                  f"{CFG['order_seed']}; the arms run in one process, one thread.", "",
                  "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | GPU named | SAH sum / fresh, baseline | SAH sum / fresh, learned (seed 1337) | "
                  "rebuilt roots per frame, baseline | rebuilt roots per frame, learned (seed 1337) |",
                  "|---|---|---:|---|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            q, r = s["sah_vs_fresh"], s["rebuilt_roots_mean"]
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['gpu'] or 'none'} | {_f(q.get('baseline'))} | "
                         f"{_f(q.get('learned_seed1337'))} | {_f(r.get('baseline'))} | {_f(r.get('learned_seed1337'))} |")
        lines += ["", "## What this does not say", "",
                  "- The denominator is the usual engine rule (refit each frame, rebuild the whole tree past 1.2 times the "
                  "SAH sum), not the best possible update.",
                  "- Group boxes are cubes of side sqrt(area) around idea 79's centroid; the motion is synthetic.",
                  "- The network's inference (numpy) is outside the timed update; its cost is not in the gate.",
                  "- Holes and image quality do not apply: this idea is tree update cost, reported as tree quality only.",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are "
                  "never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config96=F96.CFG, warmup=int(CFG["warmup"]), frames=int(CFG["frames"]),
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values()),
                                           *(k for r in CFG["source_runs"].values() for k in r["group_pins"])]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), motion_stage(), train_stage(), timing_stage(), score_stage(),
          summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
