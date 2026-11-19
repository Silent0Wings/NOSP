"""
Idea 114 - mouse picking, the child the network keeps is entered first. Per size tier, on idea 96's 9 merged meshes, the CPU
time per ray of the learned pick (the same exact near-first tree walk, each node's child that idea 100's network keeps more
entered first) against the standard near-first walk, both timed by idea 114's tool (build-variants/x114). The network is
idea 100's trained node network, pinned per mesh and seed and run here, not retrained. Plan:
.ignore/implementation/plan_pick_ray_first_node.md (redesigned 2026-11-13).

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85, 89,
92 and 93); idea 100's node_core.py is loaded by path for build_tree and camera_features. Nothing of theirs is edited. Used
from idea 96: its meshes, cap views and direction ids, idea 93's pooled_core (P), idea 92's write_rows and the bootstrap
draws (K), idea 73's CI constants (BAR), and idea 95's mesh source (MS, bound to this mode's outputs as idea 100 does).

    source     the pins and idea 96's and idea 95's recorded outputs (inputs, check, prepare, costs), read, not re-run
    tool       idea 114's tool at its pin, then --self-check
    tree       per mesh, idea 100's build_tree over idea 79's groups (groups.csv centroids and triangle counts), written as the
               tool's tree file; the tool builds the same groups itself and checks the counts
    hints      per mesh and seed, idea 100's network (ONNX, pinned) at each cap view's camera: the keep file; the guard for a
               degenerate network output
    pick       per mesh, the tool on the cap views: the standard walk twice (A/A), the two ablations, then each seed's learned
               order; the header and rows checked; the guards for a baseline that does no work and a learned order that changes
               nothing
    score      per tier: the pooled A/A control and the pooled worst-seed median of the learned pick with its joint CI; the
               ablations' pooled ratios (reported)
    summary    the gate (GateSpec, one row per tier) and gate_summary.md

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
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pick_ray_first_node_core as Q  # noqa: E402  (this idea's gate, guards, pixels and file layouts)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "pick_ray_first_node.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name. A pin mismatch is not an import error (--list and
    --describe-gate still work): the source stage, which runs first, ends the run on it."""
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
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json, as idea 96 drew with it
MS = F95.MS      # idea 95's mesh source, bound per run (as idea 100 does)
N100 = _load("idea100_nodes", CFG["idea100_nodes"])  # build_tree and camera_features of idea 100's node_core.py

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded
ABLATIONS = {"constant": "const", "distance": "camdist"}  # reported, never gated (plan 2)


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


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


def source95_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea95_root"]


def bind(ctx: Context) -> None:
    """Points idea 95's mesh source at idea 95's output root of this mode and its costs-stage records (as idea 100 does).
    Run first in every stage that loads a mesh, so a resumed run binds as a fresh one does."""
    MS.bind(source95_root(ctx), ctx.out.get("recorded", {}))


def read_groups(path: Path) -> tuple:
    """(centroids (G, 3), triangle counts (G,)) of idea 79's groups.csv (columns group, removable, cx, cy, cz, nx, ny, nz,
    cone, area, triangles). The group column must count 0..G-1 in order. Membership is not in the file: the tool builds it."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise fc.StepFailed(f"{path} has no groups")
    if [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise fc.StepFailed(f"{path}: the group column is not 0..G-1 in order")
    centroid = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
    counts = np.asarray([int(r["triangles"]) for r in rows], np.int64)
    return centroid, counts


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


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode (inputs, check) and idea 95's (prepare, costs), read: every pinned file
    checked, then the outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG["pins"], **F95.CFG["pins"], state96: run["state_sha256"],
                state95: run["idea95_state_sha256"], **run["group_pins"]}
        empty = sorted(rel for rel, want in pins.items() if not want)
        if empty:
            raise Incomplete(f"configs/pick_ray_first_node.json has empty pins {empty[:3]}; fill them from idea 100's and "
                             "idea 96's finished runs")
        problems = _pin_problems(pins)
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "check") if s not in st96] + [s for s in ("prepare", "costs") if s not in st95]
        if missing:
            raise Incomplete(f"idea 96's or idea 95's {ctx.mode} run lacks the stages {missing}")
        order = list(st96["inputs"]["outputs"]["order"])
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 read {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        inputs96 = st96["inputs"]["outputs"]["meshes"]
        prep95 = st95["prepare"]["outputs"]["meshes"]
        meshes: Dict[str, Any] = {}
        for m in order:
            e = inputs96[m]
            meshes[m] = {"triangles": int(e["triangles"]), "fovy": float(e["fovy"]), "tier": e["tier"],
                         "rig_centre": [float(v) for v in e["rig_centre"]], "mesh_args": [str(a) for a in e["mesh_args"]],
                         "cap_far_rows": [int(v) for v in e["cap_far_rows"]],
                         "direction_id": [int(v) for v in e["direction_id"]],
                         "unit_radius": float(prep95[m]["unit_radius"]),
                         "groups": (source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()}
        expected_groups = {meshes[m]["groups"] for m in order}
        if set(run["group_pins"]) != expected_groups:
            raise fc.StepFailed("configs/pick_ray_first_node.json group_pins do not name the groups.csv files of idea 95's "
                                f"prepare stage: expected {sorted(expected_groups)}")
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes read; idea 95's groups.csv pinned for each")
        return {"meshes": meshes, "order": order, "direction_ids": [int(v) for v in st96["check"]["outputs"]["direction_ids"]],
                "recorded": st95["costs"]["outputs"]["recorded"]}
    return Stage("source", guarded(fn), "the pins and idea 96's and idea 95's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/114_pick_ray_first_node/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/pick_ray_first_node.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "idea 114's tool at its pin, then its --self-check")


def tree_stage() -> Stage:
    def fn(ctx: Context):
        trees: Dict[str, str] = {}
        for mesh in ctx.out["order"]:
            centroid, counts = read_groups(fc.REPO / ctx.out["meshes"][mesh]["groups"])
            tree = N100.build_tree(centroid, counts)  # the same tree idea 100's network was trained on (same inputs)
            path = Q.write_tree_file(ctx.stage_dir / mesh / "tree.bin", tree.left, tree.right, tree.group, counts)
            trees[mesh] = path.relative_to(ctx.root).as_posix()
            print(f"  {mesh}: tree over {centroid.shape[0]} groups, {tree.left.shape[0]} nodes")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "per mesh, idea 100's build_tree over idea 79's groups, written as the tool's tree file")


def hints_stage() -> Stage:
    def fn(ctx: Context):
        import onnxruntime as ort  # type: ignore # only this stage needs it

        bind(ctx)
        seeds = [int(s) for s in ctx.p["seeds"]]
        keep_files: Dict[str, Dict[str, str]] = {}
        seconds: Dict[str, Dict[str, float]] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            poses = read_poses(MS.measured_dir(mesh) / "poses.csv")
            cameras = poses[np.asarray(info["cap_far_rows"], np.int64)]
            feats = N100.camera_features(cameras, info["rig_centre"], float(info["unit_radius"]))
            keep_files[mesh], seconds[mesh] = {}, {}
            for s in seeds:
                model = CFG["models"].get(mesh, {}).get(str(s), {})
                if not model.get("path") or not model.get("sha256") or model.get("tau") is None:
                    raise Incomplete(f"configs/pick_ray_first_node.json models[{mesh}][{s}] is not pinned (idea 136's network, "
                                     "its sha256 and its calibrated tau from idea 136's train outputs)")
                if fc.sha256_file(fc.REPO / model["path"]) != model["sha256"]:
                    raise fc.StepFailed(f"{model['path']} does not match its pin")
                sess = ort.InferenceSession(str(fc.REPO / model["path"]), providers=["CPUExecutionProvider"])
                sess.run(["keep_prob"], {"camera": feats[:1]})  # warm-up: session construction is not timed
                t0 = time.perf_counter()
                keep = np.asarray(sess.run(["keep_prob"], {"camera": feats})[0], np.float64)
                seconds[mesh][str(s)] = time.perf_counter() - t0
                problem = Q.keep_problem(keep, float(model["tau"]))
                if problem:
                    raise Incomplete(f"BLOCKED: {problem} ({mesh}, seed {s})")
                nodes = read_tree_nodes(ctx, mesh)
                if keep.shape[1] != nodes:
                    raise fc.StepFailed(f"{mesh}: the network has {keep.shape[1]} outputs, the tree has {nodes} nodes")
                path = Q.write_keep_file(ctx.stage_dir / mesh / f"keep_seed{s}.bin", keep)
                keep_files[mesh][str(s)] = path.relative_to(ctx.root).as_posix()
                print(f"  {mesh} seed {s}: keep file {keep.shape[0]} views x {keep.shape[1]} nodes, inference "
                      f"{seconds[mesh][str(s)] * 1e3:.2f} ms")
        return {"keep": keep_files, "inference_s": seconds}
    return Stage("hints", guarded(fn), "per mesh and seed, idea 100's network (ONNX, pinned, not retrained) at each cap view's "
                                       "camera: the keep file, with the network-must-decide guard")


def read_tree_nodes(ctx: Context, mesh: str) -> int:
    return int(Q.read_tree_file(ctx.root / ctx.out["trees"][mesh])["left"].shape[0])


def pick_mesh(ctx: Context, mesh: str, info: Dict[str, Any], folder: Path) -> Dict[str, Any]:
    """One run of the tool on one mesh: the cap views, the shared pixels, the standard walk twice, the two ablations and each
    seed's learned order."""
    folder.mkdir(parents=True, exist_ok=True)
    rows_file = F92.write_rows(folder / "view_rows.txt", info["cap_far_rows"])
    pixels = Q.write_pixels(folder / "pixels.csv",
                            Q.split_pick_pixels(int(CFG["pixel_seed"]), int(CFG["rays"]), CFG95["width"], CFG95["height"]))
    arms = ["baseline=bvh", "baseline_b=bvh"]
    arms += [f"{name}={kind}" for name, kind in ABLATIONS.items()]
    arms.append("reference=tinybvh")  # reported only: tinybvh's own closest hit on the same rays
    for s in ctx.p["seeds"]:
        arms.append(f"learned_seed{int(s)}=order:{ctx.root / ctx.out['keep'][mesh][str(int(s))]}")
    prefix = folder / "run"
    poses = MS.measured_dir(mesh) / "poses.csv"
    args = [TOOL, *Q.tool_arguments(mesh_args=info["mesh_args"], max_group=int(CFG95["max_group"]),
                                    tree=ctx.root / ctx.out["trees"][mesh], poses=poses, view_rows=rows_file, pixels=pixels,
                                    out=prefix, width=CFG95["width"], height=CFG95["height"], fovy=info["fovy"],
                                    warmup=int(CFG["warmup"]), repeats=ctx.p["repeats"], order_seed=int(CFG["order_seed"]),
                                    arms=arms)]
    proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
    if proc.returncode == 3:
        raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
    pick_path = Path(f"{prefix}_pick.csv")
    if not pick_path.is_file():
        raise fc.StepFailed(f"{mesh}: the tool wrote no {pick_path.name} (exit {proc.returncode})")
    header, rows = Q.read_pick_csv(pick_path)
    if CFG["renderer_required"] not in header.get("renderer", ""):
        raise Incomplete(f"BLOCKED: {mesh}: renderer {header.get('renderer')!r} does not contain {CFG['renderer_required']!r}; "
                         "the GPU must be the RTX 3080")
    problems = Q.pick_header_problems(header, renderer_required=CFG["renderer_required"], order_seed=int(CFG["order_seed"]),
                                      warmup=int(CFG["warmup"]), repeats=ctx.p["repeats"], rays=int(CFG["rays"]),
                                      max_group=int(CFG95["max_group"]), allow_battery=bool(CFG["allow_battery"]))
    if problems:
        raise fc.StepFailed(f"{mesh}: pick.csv header: " + "; ".join(problems))
    expected = len(info["cap_far_rows"]) * len(arms)
    if len(rows) != expected:
        raise fc.StepFailed(f"{mesh}: {len(rows)} pick rows, expected {expected} (views x arms)")
    views = [int(v) for v in info["cap_far_rows"]]
    problem = Q.baseline_work_problem(rows, "baseline", views)
    if problem:
        raise Incomplete(f"BLOCKED: {mesh}: {problem}")
    for s in ctx.p["seeds"]:
        problem = Q.flip_share_problem(rows, f"learned_seed{int(s)}", views)
        if problem:
            raise Incomplete(f"BLOCKED: {mesh}, seed {int(s)}: {problem}")
    return {"dir": folder.relative_to(ctx.root).as_posix(), "pick": pick_path.relative_to(ctx.root).as_posix(),
            "header": dict(header)}


def pick_stage() -> Stage:
    def fn(ctx: Context):
        bind(ctx)
        picked: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            problem = Q.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}")
            picked[mesh] = pick_mesh(ctx, mesh, ctx.out["meshes"][mesh], ctx.stage_dir / mesh)
            print(f"  {mesh}: picks timed on {len(ctx.out['meshes'][mesh]['cap_far_rows'])} views")
        return {"picked": picked}
    return Stage("pick", guarded(fn), "per mesh: the tool on the cap views (standard walk twice, two ablations, each seed's "
                                      "learned order), header and rows checked, the degenerate-baseline and no-choice guards")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        learned_arms = [f"learned_seed{s}" for s in seeds]
        base: Dict[str, np.ndarray] = {}
        base_b: Dict[str, np.ndarray] = {}
        learned: Dict[str, Dict[str, np.ndarray]] = {}
        ablation: Dict[str, Dict[str, np.ndarray]] = {name: {} for name in ABLATIONS}
        reference: Dict[str, np.ndarray] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            views = [int(v) for v in info["cap_far_rows"]]
            dirs = np.asarray(info["direction_id"], np.int64)
            _, rows = Q.read_pick_csv(ctx.root / ctx.out["picked"][mesh]["pick"])
            base[mesh] = Q.direction_sums(Q.view_values(rows, "baseline", views), dirs, ids)
            base_b[mesh] = Q.direction_sums(Q.view_values(rows, "baseline_b", views), dirs, ids)
            learned[mesh] = {a: Q.direction_sums(Q.view_values(rows, a, views), dirs, ids) for a in learned_arms}
            for name in ABLATIONS:
                ablation[name][mesh] = Q.direction_sums(Q.view_values(rows, name, views), dirs, ids)
            reference[mesh] = Q.direction_sums(Q.view_values(rows, "reference", views), dirs, ids)
            per_mesh[mesh] = {
                "tier": info["tier"], "triangles": info["triangles"],
                "worst_seed_ratio": max(float(learned[mesh][a].sum() / base[mesh].sum()) for a in learned_arms),
                "ablation_ratio": {name: float(ablation[name][mesh].sum() / base[mesh].sum()) for name in ABLATIONS},
                "order_flips": {a: int(sum(int(r["order_flips"]) for r in rows if r["arm"] == a)) for a in learned_arms},
                "hits_baseline": int(sum(int(r["hits"]) for r in rows if r["arm"] == "baseline")),
                "checksum_differs": {a: _differs(rows, a, "baseline", views) for a in learned_arms},
                "flip_share_per_view": {a: [round(x, 6) for x in Q.flip_shares(rows, a, views)] for a in learned_arms},
                "reference_ratio": float(Q.direction_sums(Q.view_values(rows, "reference", views), dirs, ids).sum()
                                         / base[mesh].sum()),
                "reference_hit_views_differ": _differs(rows, "reference", "baseline", views),
                "inference_s_per_view": {str(s): float(ctx.out["inference_s"][mesh][str(s)]) / len(views) for s in seeds},
            }
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        problems: List[str] = []
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: base_b[m] for m in meshes}, {m: base[m] for m in meshes}, draws, level, limit, half)
            gate = P.pooled_median_ci({m: [learned[m][a] for a in learned_arms] for m in meshes},
                                      {m: base[m] for m in meshes}, draws, level)
            abl = {name: P.pooled_median_ci({m: [ablation[name][m]] for m in meshes}, {m: base[m] for m in meshes}, draws, level)
                   for name in ABLATIONS}
            ref = P.pooled_median_ci({m: [reference[m]] for m in meshes}, {m: base[m] for m in meshes}, draws, level)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "ablations": abl, "reference": ref}
            ctx.metrics[f"median_ratio_vs_baseline_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_baseline_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, learned / standard walk {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %; ablations "
                  + ", ".join(f"{n} {_f(abl[n]['median'])}" for n in ABLATIONS))
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control or a short tier says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control of the standard walk, the pooled worst-seed median of "
                                       "the learned pick and its joint CI, the ablations (reported)")


def _differs(rows: List[Dict[str, str]], arm: str, ref: str, views: List[int]) -> int:
    """Views whose hit checksum for `arm` differs from `ref` (reported only, plan section 2)."""
    a = {int(r["view"]): r["hit_checksum"] for r in rows if r["arm"] == arm}
    b = {int(r["view"]): r["hit_checksum"] for r in rows if r["arm"] == ref}
    return sum(1 for v in views if a.get(v) != b.get(v))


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
        # A PASS is unearned when a tier's constant or camera-distance ablation is at least as fast as the learned order
        # (its pooled ratio is at most the learned ratio): the learned arm then wins nothing a rule without a network does.
        unearned = [unit for unit, u in units.items()
                    if min(u["ablations"]["constant"]["median"], u["ablations"]["distance"]["median"])
                    <= u["gate"]["median"]]
        label = result.verdict
        if result.verdict == "PASS" and unearned:
            label = f"PASS (unearned: an ablation is at least as fast in {', '.join(unearned)})"
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {label}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | learned / standard walk (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", "## Ablations (reported, never gated): pooled ratio to the standard walk, with CI", "",
                  "| tier | constant child order | CI upper | camera-distance child order | CI upper | tinybvh reference "
                  "(reported) | CI upper |", "|---|---:|---:|---:|---:|---:|---:|"]
        for unit, u in units.items():
            a = u["ablations"]
            r = u["reference"]
            lines.append(f"| {unit} | {_f(a['constant']['median'])} | {_f(a['constant']['ci_upper'])} | "
                         f"{_f(a['distance']['median'])} | {_f(a['distance']['ci_upper'])} | {_f(r['median'])} | "
                         f"{_f(r['ci_upper'])} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). {CFG['rays']} rays per view, order seed "
                  f"{CFG['order_seed']}.", "", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | worst-seed ratio | constant | camera distance | tinybvh | order flips (per seed) | "
                  "lowest flip share on a view (per seed) | hits (baseline) | views whose hits differ (per seed) | "
                  "network time per view, s (per seed) |",
                  "|---|---|---:|---:|---:|---:|---:|---|---|---:|---|---|"]
        for m, s in per_mesh.items():
            flips = ", ".join(f"{a}: {n}" for a, n in s["order_flips"].items())
            shares = ", ".join(f"{a}: {100.0 * min(v):.2f} %" for a, v in s["flip_share_per_view"].items())
            differs = ", ".join(f"{a}: {n}" for a, n in s["checksum_differs"].items())
            infer = ", ".join(f"{k}: {v:.5f}" for k, v in s["inference_s_per_view"].items())
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {_f(s['worst_seed_ratio'])} | "
                         f"{_f(s['ablation_ratio']['constant'])} | {_f(s['ablation_ratio']['distance'])} | "
                         f"{_f(s['reference_ratio'])} | {flips} | {shares} | "
                         f"{s['hits_baseline']} | {differs} | {infer} |")
        lines += ["", "## What this does not say", "",
                  "- The standard walk is the denominator: the usual near-first tree walk. A faster engine walk would change it.",
                  "- The network sees the camera position only (idea 100's features), and it was trained on visibility, not on "
                  "pick hits. The order it sets is a bet on which child holds the hit; the ablations say whether it beats a rule.",
                  "- The child order is set per camera view; the pixels of one view share it. The gain is claimed for these views only.",
                  "- Each ray is timed hot: one view's rays back to back, the tree in cache. It is a floor on a real pick, not a "
                  "ceiling.",
                  "- Correctness is reported, not gated: the walk is exact, so any difference in a hit is a tie or a bug to read.",
                  "- The renderer check is about the GL context the hidden window uses; the timing itself is CPU only.",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a verdict.",
                  ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        note = DECLARED + ("" if label == result.verdict else f"; {label}")
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values()),
                                           *(m["path"] for mm in CFG["models"].values() for m in mm.values() if m["path"])]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds of 512 rays.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG95["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG95["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), hints_stage(), pick_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
