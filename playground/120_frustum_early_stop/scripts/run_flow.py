"""
Idea 120 - a frustum test that stops early on tree nodes fully inside the view: the learned early stop against the standard
hierarchical frustum walk, CPU time per view, per size tier, on idea 96's 9 merged meshes. Plan:
.ignore/implementation/plan_frustum_early_stop.md (status PLANNED; the gate is PROPOSED and not confirmed by the owner).

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); idea 100's node_core (the tree over idea 79's groups) and train_nodes (the MLP, the ONNX export, the held-out
split) are loaded by path the same way. Nothing of theirs is rebound or edited. Used from them: idea 96's mesh inputs, idea
93's pooled_core (P), idea 92's bootstrap constants (K, BAR), idea 95's configs/size_tiers.json (the image size) and idea 96's
tier list (Z).

    source      the pins (this idea's files, idea 96's code and config, idea 100's two files, idea 96's state.json and
                input pins), read as they are; idea 96's inputs and check outputs taken as they are
    tool        this idea's tool at its pin, then --self-check
    tree        per mesh: idea 100's build_tree over idea 79's groups, boxes bounded by the triangles of each group
    views       per mesh: the held-out far cap views (planes of the jittered look directions) and the training views
    train       idea 100's train_node_net, 3 seeds, on the training views' INSIDE labels (8 features)
    probs       per seed: the keep probabilities of the held-out views (ONNX, timed per view) and tau_hi (choose_accept_tau)
    timing      per mesh: the tool with arms hier, hier_b (A/A), exact and net_seedS; header and rows checked
    score       per tier: the pooled A/A control of the hierarchical walk and the pooled worst-seed median with its joint CI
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
from typing import Any, Dict, List, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import frustum_early_stop_core as Q  # noqa: E402  (this idea's gate, frustum math, walk and threshold)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "frustum_early_stop.json").read_text(encoding="utf-8"))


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
F95, F93, F92, Z = F96.F95, F96.F93, F96.F92, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json, as idea 96 drew with it
NODES = _load("idea100_nodes", CFG["idea100_nodes"])  # build_tree (plan 3.1 of idea 100)
NET = _load("idea100_train", CFG["idea100_train"])  # train_node_net, predict_keep, split_holdout (idea 100)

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


def read_walk_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    """The tool's CSV: '#' lines are the header (key,value), then the comma header and one row per view and arm."""
    head: Dict[str, str] = {}
    body: List[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            key, _, value = line[1:].strip().partition(",")
            head[key.strip()] = value.strip()
        elif line.strip():
            body.append(line)
    return head, list(csv.DictReader(body))


def arm_names(seeds: List[int]) -> List[str]:
    return ["hier", "hier_b", "exact"] + [f"net_seed{int(s)}" for s in seeds]


# -- inputs this idea reads from idea 95 (TODO: confirmed by the main session before the first run) ---------------------

def read_groups(_info: Dict[str, Any]) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(centroids (G, 3), triangles (G,), group_lo (G, 3), group_hi (G, 3)) of idea 79's groups for one mesh.
    TODO(main session): read idea 95's prepare folder 07_prepare/<mesh>/groups.* (file name as in idea 79's
    nosp_x79_buckets.cpp prepare mode, plan 3.1 of idea 100). The per-group triangle bounds are the boxes the walk tests,
    so they must cover the triangles, not the centroids. Until this is written the tree stage ends INCOMPLETE."""
    raise Incomplete("the group reader is not written yet (TODO(main session): idea 79 prepare groups.* and their triangle "
                     "bounds, read here)")


def view_cameras(info: Dict[str, Any], rows: List[int]) -> np.ndarray:
    """(V, 3) eye positions of the given view rows, in row order, from the mesh's poses file.
    TODO(main session): confirm idea 95's 05_costs/<mesh>/poses.csv layout. This reads columns view, eye_x, eye_y, eye_z."""
    path = fc.REPO / info["poses"]
    if not path.is_file():
        raise fc.StepFailed(f"poses file missing: {info['poses']}")
    with open(path, encoding="utf-8", newline="") as f:
        by_view = {int(r["view"]): (float(r["eye_x"]), float(r["eye_y"]), float(r["eye_z"])) for r in csv.DictReader(f)}
    missing = [v for v in rows if v not in by_view]
    if missing:
        raise fc.StepFailed(f"{len(missing)} view rows have no pose, first {missing[:3]}")
    return np.asarray([by_view[v] for v in rows], np.float64)


def _unit_radius() -> float:
    radius = CFG["unit_radius"]
    if radius is None:
        raise Incomplete("configs/frustum_early_stop.json unit_radius is empty (TODO(main session): idea 95's unit radius "
                         "from its configs/size_tiers.json, the rig's distance scale)")
    return float(radius)


def _planes_for(eyes: np.ndarray, forwards: np.ndarray, aspect: float, unit: float) -> np.ndarray:
    fovy = float(CFG["fovy_deg"])
    return np.stack([Q.frustum_planes(Q.view_proj(e, f, fovy, aspect, CFG["near_units"] * unit, CFG["far_units"] * unit))
                     for e, f in zip(eyes, forwards)])


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode, read: every pinned file checked (this idea's files, idea 96's code and config,
    idea 100's two files, idea 96's state.json and its input pins), then idea 96's inputs and check outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root']}/state.json"
        run96 = F96.CFG["source_runs"][ctx.mode]
        pins = {**CFG["pins"], state_rel: run["state_sha256"], **run96.get("input_pins", {}),
                f"{run96['root']}/state.json": run96["state_sha256"], **F96.CFG["pins"]}
        problems = _pin_problems(pins)
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        stages = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "check") if s not in stages]
        if missing:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks its stages {missing}")
        out = {"meshes": stages["inputs"]["outputs"]["meshes"], "order": stages["inputs"]["outputs"]["order"],
               "direction_ids": stages["check"]["outputs"]["direction_ids"]}
        if sorted(out["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 has {sorted(out['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        print(f"  idea 96's {ctx.mode} run: {len(out['order'])} meshes")
        return out
    return Stage("source", guarded(fn), "the pins and idea 96's recorded inputs and check outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/120_frustum_early_stop/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/frustum_early_stop.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, then its --self-check (the walk on a three-node tree)")


def tree_stage() -> Stage:
    """Per mesh: idea 100's build_tree over the groups' centroids (topology only), then the boxes bounded by the groups'
    triangles bottom-up, written as the tree file the tool reads."""
    def fn(ctx: Context):
        trees: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            centroids, triangles, lo, hi = read_groups(info)
            tree = NODES.build_tree(centroids, triangles)
            box_min, box_max = Q.bound_boxes(tree.left, tree.right, tree.group, lo, hi)
            folder = ctx.stage_dir / mesh
            path = Q.write_tree_bin(folder / "tree.bin", tree.left, tree.right, tree.group, box_min, box_max)
            trees[mesh] = {"tree": path.relative_to(ctx.root).as_posix(), "nodes": int(tree.left.shape[0]),
                           "groups": int(centroids.shape[0])}
            print(f"  {mesh}: {trees[mesh]['nodes']} nodes over {trees[mesh]['groups']} groups")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "per mesh: idea 100's build_tree, boxes bounded by the groups' triangles, tree.bin")


def views_stage() -> Stage:
    """Per mesh: the held-out far cap views (look directions jittered by split_orientations, seed eval) and the training views
    (camera positions by split_train_cameras, look directions jittered with seed train_orient). Planes, features and the
    INSIDE labels of the training views (classify_nodes) go to the stage folder."""
    def fn(ctx: Context):
        unit = _unit_radius()
        aspect = float(CFG95["width"]) / float(CFG95["height"])
        views: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            # The boxes are rebuilt here from the same groups as tree_stage wrote them (plan 3.1), for the labels.
            centroids, triangles, lo, hi = read_groups(info)
            tr = NODES.build_tree(centroids, triangles)
            box_min, box_max = Q.bound_boxes(tr.left, tr.right, tr.group, lo, hi)
            rig = np.asarray(info["rig_centre"], np.float64)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)

            eyes = view_cameras(info, list(info["cap_far_rows"]))
            fwd = Q.split_orientations(Q.look_at_forwards(eyes, rig), CFG["orientation_max_deg"], CFG["eval_seed"])
            eval_planes = _planes_for(eyes, fwd, aspect, unit)
            planes_path = Q.write_planes_bin(folder / "eval_planes.bin", eval_planes)
            eval_features = Q.frustum_features(eyes, fwd, rig, unit)

            cams = Q.split_train_cameras(rig, unit, CFG["train_radius"][0], CFG["train_radius"][1],
                                         int(CFG["train_views_per_mesh"]), CFG["train_seed"])
            tfwd = Q.split_orientations(Q.look_at_forwards(cams, rig), CFG["orientation_max_deg"], CFG["train_orient_seed"])
            train_planes = _planes_for(cams, tfwd, aspect, unit)
            labels = Q.classify_nodes(train_planes, box_min, box_max) == Q.INSIDE
            features = Q.frustum_features(cams, tfwd, rig, unit)
            np.savez_compressed(folder / "train.npz", features=features, labels=labels)
            views[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "planes": planes_path.relative_to(ctx.root).as_posix(),
                           "eval_views": int(eyes.shape[0]), "train_views": int(cams.shape[0]),
                           "eval_features": eval_features.tolist(), "inside_share": float(labels.mean())}
            print(f"  {mesh}: {views[mesh]['eval_views']} eval views, {views[mesh]['train_views']} training views, "
                  f"INSIDE share {views[mesh]['inside_share']:.3f}")
        return {"views": views}
    return Stage("views", guarded(fn), "per mesh: held-out far cap view planes, training views and their INSIDE labels")


def train_stage() -> Stage:
    """idea 100's train_node_net on the training views, one network per seed (plan 3.3). The features are the 8 frustum
    features (N_FEATURES of idea 100's module is 5; see TODO(main session) in the README)."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        nets: Dict[str, Dict[str, Any]] = {}
        for mesh in ctx.out["order"]:
            folder = ctx.root / ctx.out["views"][mesh]["dir"]
            data = np.load(folder / "train.npz")
            for s in seeds:
                res = NET.train_node_net(data["features"], data["labels"], seed=s, cfg=CFG["net"], out_dir=folder)
                nets.setdefault(mesh, {})[str(s)] = {"onnx": Path(res["onnx"]).relative_to(ctx.root).as_posix(),
                                                     "steps_run": res["steps_run"], "val_loss": res["val_loss"]}
                print(f"  {mesh} seed {s}: {res['steps_run']} steps, held-out loss {res['val_loss']:.5f}")
        return {"nets": nets}
    return Stage("train", guarded(fn), "idea 100's train_node_net per seed on the training views' INSIDE labels")


def probs_stage() -> Stage:
    """Per mesh and seed: keep probabilities of the held-out far cap views (float32 (V, N), timed per view), and tau_hi from
    the held-out training rows by choose_accept_tau (budget CFG accept_budget, plan 3.4)."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        probs: Dict[str, Dict[str, Any]] = {}
        for mesh in ctx.out["order"]:
            folder = ctx.root / ctx.out["views"][mesh]["dir"]
            data = np.load(folder / "train.npz")
            features, labels = data["features"], data["labels"]
            eval_features = np.asarray(ctx.out["views"][mesh]["eval_features"], np.float32)
            for s in seeds:
                onnx = ctx.root / ctx.out["nets"][mesh][str(s)]["onnx"]
                t0 = time.perf_counter()
                keep = np.asarray(NET.predict_keep(onnx, eval_features), np.float32)
                ms = 1000.0 * (time.perf_counter() - t0) / max(1, eval_features.shape[0])
                path = folder / f"probs_seed{s}.bin"
                keep.astype("<f4").tofile(path)
                _, held = NET.split_holdout(features.shape[0], s, CFG["net"]["val_fraction"])
                tau = Q.choose_accept_tau(predict(onnx, features[held]), labels[held], float(CFG["accept_budget"]))
                probs.setdefault(mesh, {})[str(s)] = {"probs": path.relative_to(ctx.root).as_posix(), "tau_hi": tau,
                                                      "onnx_ms_per_view": ms}
                print(f"  {mesh} seed {s}: tau_hi {tau:.6g}, ONNX {ms:.4f} ms per view")
        return {"probs": probs}
    return Stage("probs", guarded(fn), "per mesh and seed: held-out keep probabilities (ONNX, timed) and tau_hi")


def predict(onnx: Path, features: np.ndarray) -> np.ndarray:
    return np.asarray(NET.predict_keep(onnx, np.asarray(features, np.float32)), np.float64)


def timing_stage() -> Stage:
    """Per mesh: the tool with arms hier (baseline), hier_b (the same walk, the A/A), exact (exact early stop) and net_seedS
    (learned early stop with tau_hi of seed S). Header and rows checked; missed groups must be 0 (plan 3.5)."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        timed: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            prefix = folder / "run"
            args = [TOOL, "--tree", ctx.root / ctx.out["trees"][mesh]["tree"],
                    "--planes", ctx.root / ctx.out["views"][mesh]["planes"], "--out", prefix,
                    "--warmup", str(int(CFG["warmup"])), "--repeats", str(ctx.p["repeats"]),
                    "--walks", str(int(CFG["walks"])), "--order-seed", str(int(CFG["order_seed"]))]
            for s in seeds:
                args += ["--probs", f"seed{s}={ctx.root / ctx.out['probs'][mesh][str(s)]['probs']}"]
            args += ["--arm", "hier=hier", "--arm", "hier_b=hier", "--arm", "exact=exact"]
            for s in seeds:
                tau = ctx.out["probs"][mesh][str(s)]["tau_hi"]
                args += ["--arm", f"net_seed{s}=learned:seed{s}:{float(tau):.9g}"]
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0,))
            path = Path(f"{prefix}_walk.csv")
            if not path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {path.name} (exit {proc.returncode})")
            head, rows = read_walk_csv(path)
            problems = []
            if head.get("order_seed") != str(int(CFG["order_seed"])):
                problems.append(f"order_seed {head.get('order_seed')!r}")
            if head.get("repeats") != str(ctx.p["repeats"]):
                problems.append(f"repeats {head.get('repeats')!r}")
            if problems:
                raise fc.StepFailed(f"{mesh}: walk.csv header: " + "; ".join(problems))
            views = list(ctx.out["meshes"][mesh]["cap_far_rows"])
            names = arm_names(seeds)
            seen = {(int(r["view"]), r["arm"]) for r in rows}
            if len(rows) != len(views) * len(names) or len(seen) != len(rows):
                raise fc.StepFailed(f"{mesh}: {len(rows)} rows, expected {len(views)} views x {len(names)} arms")
            if any(int(r["missed_groups"]) != 0 for r in rows):
                raise fc.StepFailed(f"{mesh}: an arm dropped a group the hierarchical walk keeps (a walk bug)")
            timed[mesh] = {"walk": path.relative_to(ctx.root).as_posix(), "header": head, "arms": names}
            print(f"  {mesh}: {len(views)} views x {len(names)} arms timed")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "per mesh: the tool's CPU walk timing (hier, hier_b, exact, net per seed), checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        names = arm_names(seeds)
        nets = [f"net_seed{s}" for s in seeds]
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            views = list(info["cap_far_rows"])
            directions = np.asarray(info["direction_id"], np.int64)
            _, rows = read_walk_csv(ctx.root / ctx.out["timed"][mesh]["walk"])
            by = {(int(r["view"]), r["arm"]): r for r in rows}
            sums[mesh] = {}
            for a in names:
                vals = [float(by[(v, a)]["cpu_ns_median"]) for v in views]
                sums[mesh][a] = P.direction_sums(vals, directions, ids)
            extra = {a: float(np.mean([int(by[(v, a)]["extra_groups"]) for v in views])) for a in nets}
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"],
                              "cpu_ns_hier": float(np.mean([float(by[(v, "hier")]["cpu_ns_median"]) for v in views])),
                              "box_tests_hier": float(np.mean([int(by[(v, "hier")]["box_tests"]) for v in views])),
                              "box_tests_net": {a: float(np.mean([int(by[(v, a)]["box_tests"]) for v in views])) for a in nets},
                              "extra_groups_net": extra,
                              "onnx_ms_per_view": {str(s): ctx.out["probs"][mesh][str(s)]["onnx_ms_per_view"] for s in seeds},
                              "worst_seed_ratio": max(float(sums[mesh][a].sum() / sums[mesh]["hier"].sum()) for a in nets)}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(num: Dict[str, Dict[str, np.ndarray]], num_arms: List[str], den_arm: str,
                   meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [num[m][a] for a in num_arms] for m in meshes},
                                      {m: num[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        problems: List[str] = []
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m]["hier_b"] for m in meshes}, {m: sums[m]["hier"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(sums, nets, "hier", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate,
                           "reported": {"exact_vs_hier": pooled(sums, ["exact"], "hier", meshes)}}
            ctx.metrics[f"median_ratio_vs_hier_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_hier_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, learned / hierarchical {_f(gate['median'])} (CI upper "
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
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control of the hierarchical walk, the pooled worst-seed "
                                       "median of the learned early stop and its joint CI")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_hier": u["gate"]["median"],
                         "ci_upper_vs_hier": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | learned / hierarchical CPU (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Order seed {CFG['order_seed']}, "
                  f"{CFG['walks']} walks per sample, {CFG['warmup']} warm-up and {ctx.p['repeats']} timed rounds.", "",
                  "## Per tier, reported with the gate", "",
                  "| tier | exact early stop / hierarchical |", "|---|---:|"]
        for unit, u in units.items():
            lines.append(f"| {unit} | {_f(u['reported']['exact_vs_hier']['median'])} |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | hierarchical CPU ns per view | box tests hier | box tests learned (mean) | "
                  "extra kept groups (mean) | ONNX ms per view (mean) |", "|---|---|---:|---:|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            nets_boxes = float(np.mean(list(s["box_tests_net"].values())))
            nets_extra = float(np.mean(list(s["extra_groups_net"].values())))
            onnx = float(np.mean(list(s["onnx_ms_per_view"].values())))
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['cpu_ns_hier']:.1f} | "
                         f"{s['box_tests_hier']:.1f} | {nets_boxes:.1f} | {nets_extra:.2f} | {onnx:.4f} |")
        lines += ["", "## What this does not say", "",
                  "- The walk is timed hot: one view's walks repeated back to back, the tree in cache, no other work between.",
                  "- The walk is CPU only; no draw is timed here, so the gain is the test cost, not the frame time.",
                  "- Extra kept groups are overdraw on the learned early stop; they are reported, never gated.",
                  "- The tree is built once per mesh; a moving object needs a new tree or a refit (not measured here).",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are "
                  "never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of this idea's pinned files are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values())]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG95["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG95["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), views_stage(), train_stage(), probs_stage(), timing_stage(),
          score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
