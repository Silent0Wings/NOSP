"""
Idea 109 - shadow-caster culling learned from the light view: the GPU time of the shadow-map pass drawing the network's kept
groups against the exact light-frustum culled groups, per size tier, on idea 96's 9 merged meshes, with synthetic light
poses (split_light_poses) and an A/A control. Triangles drawn into shadow maps is the cost cut; the light view replaces the
camera view of ideas 100 and 101.
Plan: .ignore/implementation/plan_shadow_caster_culling.md.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); idea 100's node_core is loaded by path for the tree and the walk. Nothing of theirs is rebound or edited.
Used from them: idea 87's gpu_core (G: CSV reader and header checks), idea 93's pooled_core (P), idea 56's bootstrap draws
(K), idea 73's CI constants (BAR), idea 92's tool timing recipe (the header keys), idea 95's size tiers (Z).

    source      the pins (idea 96's state.json) and idea 96's recorded mesh inputs, read, not re-run
    tool        idea 109's tool at its pin, then --self-check
    tree        per mesh: idea 100's build_tree over idea 79's groups; the triangle-to-group file written for the tool
    poses       per mesh: the train and held-out light poses (split_light_poses), written as CSV
    labels      per mesh: the tool's --mode labels on the train light poses (groups owning a shadow texel)
    train       idea 100's trainer on this idea's labels (TODO(main session): not wired yet)
    masks       per mesh and seed: ONNX keep_prob at the light features, tau by choose_threshold, the walk, the mask rows
    draw        per mesh: the tool's --mode draw on the held-out light poses, arms full, full_b, lightfrustum, net per seed
    score       per tier: the pooled A/A control of the full mesh and the pooled worst-seed median with its joint CI
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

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
from typing import Any, Dict, List, Sequence

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import shadow_caster_culling_core as Q  # noqa: E402  (this idea's gate, light poses, threshold and mask rows)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "shadow_caster_culling.json").read_text(encoding="utf-8"))
LP: Dict[str, Any] = CFG["light_poses"]
NET: Dict[str, Any] = CFG["network"]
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
N100 = _load("idea100_node_core", CFG["idea100_node_core"])  # the tree, build_tree and walk_batch (plan 3.1, 3.5)

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def source_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root"]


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


def _write_csv(path: Path, rows: Sequence[Dict[str, Any]], columns: Sequence[str]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(columns))
        w.writeheader()
        for r in rows:
            w.writerow({c: r[c] for c in columns})


def _read_rows(path: Path) -> List[Dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _geometry(mesh: str, info: Dict[str, Any]) -> tuple:
    """The rig centre (3,) and the unit radius of one mesh, from idea 96's inputs. TODO(main session): idea 96's inputs
    stage may not carry unit_radius; if not, read it from idea 95's prepare output (the rig's radius) and add it there."""
    if "unit_radius" not in info:
        raise Incomplete(f"{mesh}: idea 96's inputs carry no unit_radius; TODO(main session): read it from idea 95's prepare "
                         "output before the poses stage")
    return np.asarray(info["rig_centre"], np.float64).reshape(3), float(info["unit_radius"])


def _groups_for(mesh: str, info: Dict[str, Any]) -> tuple:
    """(centroids (G, 3), triangles (G,), group_of (T,) int32) of idea 79's groups for one mesh.
    TODO(main session): read idea 79's prepare output under idea 95's 07_prepare/<mesh>/ (the groups file and the
    triangle-to-group map), as idea 100's flow does; nothing of it is read here yet."""
    raise Incomplete(f"{mesh}: TODO(main session): idea 79's prepare groups are not read yet (idea 95's 07_prepare/{mesh}/)")


def _tree_for(mesh: str, info: Dict[str, Any]) -> Any:
    """Idea 100's tree over this mesh's groups (deterministic, so the masks stage rebuilds it instead of pickling it)."""
    centroids, triangles, _ = _groups_for(mesh, info)
    return N100.build_tree(centroids, triangles)


def _leaves(tree: Any) -> int:
    return int(np.count_nonzero(tree.group >= 0))


def _infer(onnx_path: Path, feats: np.ndarray) -> tuple:
    """keep_prob (V, N) float64 and the inference time per pose in ms. The ONNX contract is the plan's (3.4): input "light"
    (batch, 5), output "keep_prob" (batch, N). The session is CPU only (onnxruntime, as idea 100's export)."""
    import onnxruntime as ort  # local import: only this stage needs it
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    t0 = time.perf_counter()
    out = sess.run(["keep_prob"], {"light": feats.astype(np.float32)})[0]
    ms = 1000.0 * (time.perf_counter() - t0) / max(1, feats.shape[0])
    return np.asarray(out, np.float64), ms


def _direction_sums(rows: Sequence[Dict[str, str]], arm: str, pose_dir: np.ndarray, n_dirs: int) -> np.ndarray:
    """Per light direction, the sum over its light poses of the arm's GPU median (ns). Every held-out pose must be drawn once."""
    by_pose = {int(r["pose"]): float(r["gpu_ns_median"]) for r in rows if r["arm"] == arm}
    if len(by_pose) != len(pose_dir):
        raise fc.StepFailed(f"arm {arm}: {len(by_pose)} poses drawn, expected {len(pose_dir)}")
    vals = np.asarray([by_pose[p] for p in range(len(pose_dir))], np.float64)
    return np.bincount(pose_dir, weights=vals, minlength=n_dirs).astype(np.float64)


def _seeds(ctx: Context) -> List[int]:
    return [int(s) for s in ctx.p["seeds"]]


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode, read: the pinned files checked, then idea 96's inputs stage taken as it is
    (the merged meshes' arguments, rig centre, field of view and tier)."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root']}/state.json"
        problems = _pin_problems({**CFG["pins"], state_rel: run["state_sha256"]})
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        stages = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"]
        if "inputs" not in stages:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks its inputs stage")
        out = {"meshes": stages["inputs"]["outputs"]["meshes"], "order": stages["inputs"]["outputs"]["order"]}
        if sorted(out["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 has {sorted(out['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        print(f"  idea 96's {ctx.mode} run: {len(out['order'])} meshes, inputs read")
        return out
    return Stage("source", guarded(fn), "the pins and idea 96's recorded inputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/109_shadow_caster_culling/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/shadow_caster_culling.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "idea 109's tool at its pin, then its --self-check")


def tree_stage() -> Stage:
    def fn(ctx: Context):
        groups: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            centroids, triangles, group_of = _groups_for(mesh, info)
            tree = N100.build_tree(centroids, triangles)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "group_of.bin"
            np.asarray(group_of, np.int32).tofile(path)
            groups[mesh] = {"group_of": path.relative_to(ctx.root).as_posix(), "groups": _leaves(tree),
                            "nodes": int(tree.left.shape[0])}
            print(f"  {mesh}: {groups[mesh]['groups']} groups, {groups[mesh]['nodes']} tree nodes")
        return {"groups": groups}
    return Stage("tree", guarded(fn), "per mesh: idea 100's build_tree over idea 79's groups; the triangle-to-group file")


def poses_stage() -> Stage:
    def fn(ctx: Context):
        poses: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            rig, unit = _geometry(mesh, ctx.out["meshes"][mesh])
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            files: Dict[str, str] = {}
            for split, seed in (("train", LP["train_seed"]), ("heldout", LP["heldout_seed"])):
                rows = Q.split_light_poses(rig, unit, LP["shells"], LP["directions"], int(seed), split)
                path = folder / f"{split}_lights.csv"
                _write_csv(path, rows, ["pose", "split", "shell", "direction_id", "x", "y", "z"])
                files[split] = path.relative_to(ctx.root).as_posix()
            poses[mesh] = {"lights": files}
        return {"poses": poses}
    return Stage("poses", guarded(fn), "per mesh: the train and held-out light poses (split_light_poses), as CSV")


def labels_stage() -> Stage:
    def fn(ctx: Context):
        labels: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            rig, _ = _geometry(mesh, info)
            folder = ctx.stage_dir / mesh
            prefix = folder / "labels"
            lights = ctx.root / ctx.out["poses"][mesh]["lights"]["train"]
            count = len(_read_rows(lights))
            groups = ctx.out["groups"][mesh]
            args = [TOOL, "--mode", "labels", *info["mesh_args"], "--group-of", ctx.root / groups["group_of"],
                    "--lights", lights, "--rig", ",".join(f"{v:.9g}" for v in rig), "--fovy", str(info["fovy"]),
                    "--map", str(LP["map_size"]), "--rays", str(CFG["labels"]["rays"]), "--out", prefix]
            fc.run(args, log=folder / "labels.log")
            visible = Path(f"{prefix}_visible.bin")
            if not visible.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {visible.name}")
            want = count * groups["groups"]
            if visible.stat().st_size != want:
                raise fc.StepFailed(f"{mesh}: {visible.name} has {visible.stat().st_size} bytes, expected {want}")
            labels[mesh] = {"visible": visible.relative_to(ctx.root).as_posix(), "poses": count}
        return {"labels": labels}
    return Stage("labels", guarded(fn), "per mesh: the tool's --mode labels on the train light poses (groups owning a texel)")


def train_stage() -> Stage:
    """TODO(main session): idea 100's train_nodes.py takes its labels and arguments from idea 100's own flow; this flow does
    not call it yet. The networks are read from the config's pinned table (mesh, seed, ONNX file, sha256), which is empty
    until the main session trains them."""
    def fn(ctx: Context):
        nets = CFG["networks"]
        missing = [f"{m}/{s}" for m in ctx.out["order"] for s in _seeds(ctx) if str(s) not in nets.get(m, {})]
        if missing:
            raise Incomplete("train: TODO(main session): no trained network pinned for " + ", ".join(missing[:6]) +
                             (" ..." if len(missing) > 6 else ""))
        out: Dict[str, Dict[str, str]] = {}
        for m in ctx.out["order"]:
            out[m] = {}
            for s in _seeds(ctx):
                ent = nets[m][str(s)]
                if fc.sha256_file(fc.REPO / ent["onnx"]) != ent["sha256"]:
                    raise fc.StepFailed(f"{m} seed {s}: {ent['onnx']} does not match its pin")
                out[m][str(s)] = ent["onnx"]
        return {"networks": out}
    return Stage("train", guarded(fn), "idea 100's trainer on this idea's labels (TODO(main session)); pinned networks read")


def masks_stage() -> Stage:
    def fn(ctx: Context):
        masks: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            tree = _tree_for(mesh, info)
            n_groups = _leaves(tree)
            train = _read_rows(ctx.root / ctx.out["poses"][mesh]["lights"]["train"])
            held = _read_rows(ctx.root / ctx.out["poses"][mesh]["lights"]["heldout"])
            rig, unit = _geometry(mesh, info)
            feats_tr = Q.light_features([[float(r["x"]), float(r["y"]), float(r["z"])] for r in train], rig, unit)
            feats_ho = Q.light_features([[float(r["x"]), float(r["y"]), float(r["z"])] for r in held], rig, unit)
            visible = np.fromfile(ctx.root / ctx.out["labels"][mesh]["visible"], np.uint8).reshape(len(train), n_groups)
            folder = ctx.stage_dir / mesh
            masks[mesh] = {}
            for s in _seeds(ctx):
                onnx = fc.REPO / ctx.out["networks"][mesh][str(s)]
                kp_tr, _ = _infer(onnx, feats_tr)
                tau = Q.choose_threshold(kp_tr, visible.astype(bool), tree, float(NET["hole_budget"]), N100.walk_batch)
                kept_tr, _ = N100.walk_batch(kp_tr, tau, tree)
                kp_ho, ms = _infer(onnx, feats_ho)
                kept, tested = N100.walk_batch(kp_ho, tau, tree)
                path = folder / f"heldout_seed{s}_mask.bin"
                Q.shadow_mask_rows(kept).tofile(path)
                masks[mesh][str(s)] = {"mask": path.relative_to(ctx.root).as_posix(), "tau": tau,
                                       "nodes_tested_mean": float(np.mean(tested)), "infer_ms_per_pose": ms,
                                       "hole_share_calibration": Q.hidden_share(kept_tr, visible.astype(bool))}
        return {"masks": masks}
    return Stage("masks", guarded(fn), "per mesh and seed: keep_prob (ONNX), tau by choose_threshold, the walk, the mask rows")


def draw_stage() -> Stage:
    def fn(ctx: Context):
        drawn: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            rig, unit = _geometry(mesh, info)
            groups = ctx.out["groups"][mesh]
            folder = ctx.stage_dir / mesh
            prefix = folder / "run"
            held = ctx.root / ctx.out["poses"][mesh]["lights"]["heldout"]
            arms = ["--arm", "full=full", "--arm", "full_b=full_b", "--arm", "lightfrustum=lightfrustum"]
            for s in _seeds(ctx):
                arms += ["--arm", f"net_seed{s}=net:{ctx.root / ctx.out['masks'][mesh][str(s)]['mask']}"]
            args = [TOOL, "--mode", "draw", *info["mesh_args"], "--group-of", ctx.root / groups["group_of"],
                    "--lights", held, "--rig", ",".join(f"{v:.9g}" for v in rig), "--fovy", str(info["fovy"]),
                    "--map", str(LP["map_size"]), "--near", f"{LP['near_factor'] * unit:.9g}",
                    "--far", f"{LP['far_factor'] * unit:.9g}",
                    "--draws", str(int(DRAW["draws"])), "--warmup", str(int(DRAW["warmup"])),
                    "--repeats", str(ctx.p["repeats"]), "--order-seed", str(int(DRAW["order_seed"])), *arms,
                    "--out", prefix]
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
            shadow = Path(f"{prefix}_shadow.csv")
            if not shadow.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {shadow.name} (exit {proc.returncode})")
            header, _ = G.read_draw_csv(shadow)
            problem = G.renderer_problem(header, CFG["renderer_required"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
            problems = G.header_problems(header, order_seed=int(DRAW["order_seed"]), warmup=int(DRAW["warmup"]),
                                         repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
            if problems:
                raise fc.StepFailed(f"{mesh}: shadow.csv header: " + "; ".join(problems))
            drawn[mesh] = {"shadow": shadow.relative_to(ctx.root).as_posix(), "header": dict(header)}
            print(f"  {mesh}: shadow passes timed on {len(_read_rows(held))} light poses")
        return {"drawn": drawn}
    return Stage("draw", guarded(fn), "per mesh: the tool's --mode draw on the held-out light poses, header and arms checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = _seeds(ctx)
        order = list(ctx.out["order"])
        n_dirs = int(LP["directions"])
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        nets = [f"net_seed{s}" for s in seeds]
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            held = _read_rows(ctx.root / ctx.out["poses"][mesh]["lights"]["heldout"])
            pose_dir = np.asarray([int(r["direction_id"]) for r in held], np.int64)
            _, rows = G.read_draw_csv(ctx.root / ctx.out["drawn"][mesh]["shadow"])
            arms = ["full", "full_b", "lightfrustum", *nets]
            sums[mesh] = {a: _direction_sums(rows, a, pose_dir, n_dirs) for a in arms}
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"],
                              "gpu_ns_mean_full": float(np.mean([float(r["gpu_ns_median"]) for r in rows if r["arm"] == "full"])),
                              "gpu_ns_mean_lightfrustum": float(np.mean([float(r["gpu_ns_median"]) for r in rows
                                                                          if r["arm"] == "lightfrustum"])),
                              "worst_seed_ratio": max(float(sums[mesh][a].sum() / sums[mesh]["lightfrustum"].sum())
                                                      for a in nets)}
        draws = K.split_bootstrap_draws(n_dirs, BAR.CI_RESAMPLES, BAR.CI_SEED)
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
            gate = pooled(nets, "lightfrustum", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate,
                           "reported": {"net_vs_full": pooled(nets, "full", meshes),
                                        "lightfrustum_vs_full": pooled(["lightfrustum"], "full", meshes)}}
            ctx.metrics[f"median_ratio_vs_lightfrustum_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_lightfrustum_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, net / light-frustum {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh, "masks": ctx.out["masks"]}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control of the full mesh, the pooled worst-seed median and "
                                       "its joint CI; reported figures")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh, masks = scores["units"], scores["per_mesh"], scores["masks"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_lightfrustum": u["gate"]["median"],
                         "ci_upper_vs_lightfrustum": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | net / light-frustum (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared light direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Order seed {DRAW['order_seed']}, "
                  f"{DRAW['draws']} draws per query.", "", "## Per tier, reported with the gate", "",
                  "| tier | net / full GPU | light-frustum / full GPU | A/A |", "|---|---:|---:|---:|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {_f(r['net_vs_full']['median'])} | {_f(r['lightfrustum_vs_full']['median'])} | "
                         f"{_f(u['control']['median'])} |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | full GPU ns per pass (mean) | light-frustum GPU ns (mean) | worst-seed ratio | "
                  "hole share (calibration, seed 1337) | nodes tested (seed 1337) | inference ms per pose (seed 1337) |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            first = masks[m][str(_seeds(ctx)[0])]
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['gpu_ns_mean_full']:.1f} | "
                         f"{s['gpu_ns_mean_lightfrustum']:.1f} | {_f(s['worst_seed_ratio'])} | "
                         f"{_f(first['hole_share_calibration'])} | {first['nodes_tested_mean']:.1f} | "
                         f"{first['infer_ms_per_pose']:.4f} |")
        lines += ["", "## What this does not say", "",
                  "- The light poses are synthetic (split_light_poses), not the owner's real light paths.",
                  "- The shadow pass is timed hot: one light, the same mesh bound, no other GL state between passes.",
                  "- The labels come from a 128 x 128 ray grid per light; a thin caster no ray hits is labelled hidden.",
                  "- Image differences (light-visible groups dropped) are reported as raw data, never gated.",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never "
                  "a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                                           for rel in [*CFG["pins"], CFG["tool"],
                                                       *(f"{r['root']}/state.json" for r in CFG["source_runs"].values())]}),
    # Full: idea 96's 9 merged meshes, three seeds, 20 timed rounds of 64 draws per query.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(DRAW["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(DRAW["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), poses_stage(), labels_stage(), train_stage(), masks_stage(),
          draw_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
