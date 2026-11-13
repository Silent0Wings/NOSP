"""
Idea 110 - learned batching of tree nodes per camera region: the GPU draw time of the visible groups drawn in batches (one
draw call per batch) with a camera-conditioned cut of idea 100's tree, against fixed-depth batching of the same groups. Per
size tier, on idea 96's 9 merged meshes, on idea 96's held-out far cap views. Visibility is idea 100's labels for both arms;
only the batching differs. Plan: .ignore/implementation/plan_learned_node_batching.md.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85, 89,
92 and 93); idea 100's node_core is loaded by path for build_tree and camera_features. Used from them: idea 87's gpu_core (G:
tool arguments, CSV reader, header checks, series), idea 93's pooled_core (P), idea 56's bootstrap draws (K), idea 73's CI
constants (BAR), idea 92's write_rows (F92), idea 95's configs/size_tiers.json (CFG95, as idea 96 drew with it).

    source      the pins (idea 96's code, config, state.json and the merged meshes and poses), idea 96's recorded inputs and check
    tool        idea 110's tool at its pin, then --self-check
    tree        per mesh, idea 100's build_tree over idea 79's groups (TODO(main session): the groups reader)
    train       per seed, the batching network on the cut labels (train_cli pinned; empty ends the run INCOMPLETE)
    batches     per mesh and seed: the learned batch ids from the ONNX network, and the fixed-depth ids, as int32 files
    timing      per mesh: the tool with arms fixed, fixed_b (A/A) and learned_seedS
    score       per tier: the pooled A/A control and the pooled worst-seed median of learned / fixed with its joint CI
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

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

import learned_node_batching_core as C  # noqa: E402  (this idea's gate, batching rules and sums)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "learned_node_batching.json").read_text(encoding="utf-8"))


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
N100 = _load("idea100_nodes", CFG["idea100_nodes"])
F95, F93, F92, G, Z = F96.F95, F96.F93, F96.F92, F96.G, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json, as idea 96 drew with it

GATE = C.GATE
DECLARED = C.DECLARED
GATE_SPEC = C.GATE_SPEC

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


def read_groups(path: Path) -> "tuple[np.ndarray, np.ndarray]":
    """(centroids (G, 3), triangles (G,)) of one mesh's idea 79 groups. TODO(main session): the prepare file's name and columns
    (playground/79_view_culled_imposter_buckets/cpp/src/nosp_x79_buckets.cpp, prepare mode). Until it is wired the tree stage
    ends INCOMPLETE."""
    raise Incomplete(f"the groups reader is not wired yet (TODO(main session)); {path.name} is not read")


def read_visible(mesh: str) -> np.ndarray:
    """(V, G) bool: idea 100's visible-group labels for the poses of `mesh` (its tool's --mode labels output, the rows of its
    train split for training and cap_far_rows for the held-out views). TODO(main session): idea 100's label folder and file
    names. Until it is wired the train and batches stages end INCOMPLETE."""
    raise Incomplete(f"idea 100's labels are not read yet (TODO(main session)); {mesh} has no visibility labels")


def view_cameras(info: Dict[str, Any]) -> np.ndarray:
    """(V, 3) camera positions of the held-out views (cap_far_rows). TODO(main session): the key idea 96's inputs use for these
    positions; the key below is a placeholder that ends the batches stage INCOMPLETE when absent."""
    if "view_cameras" not in info:
        raise Incomplete("the held-out view camera positions are not wired yet (TODO(main session): idea 96's key)")
    return np.asarray(info["view_cameras"], np.float64).reshape(-1, 3)


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode, read: every pinned file checked (idea 96's code and config, its state.json,
    its merged meshes and poses, and idea 96's own pins), then idea 96's inputs and check outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root']}/state.json"
        run96 = F96.CFG["source_runs"][ctx.mode]
        pins = {**CFG["pins"], state_rel: run["state_sha256"], **run["input_pins"], **F96.CFG["pins"],
                f"{run96['root']}/state.json": run96["state_sha256"], **run96["mask_pins"]}
        problems = _pin_problems(pins)
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        stages = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("source", "inputs", "check") if s not in stages]
        if missing:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks its stages {missing}")
        out = {"merged": stages["source"]["outputs"]["merged"], "meshes": stages["inputs"]["outputs"]["meshes"],
               "order": stages["inputs"]["outputs"]["order"], "direction_ids": stages["check"]["outputs"]["direction_ids"],
               "hole_shares": stages["check"]["outputs"]["hole_shares"]}
        if sorted(out["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 has {sorted(out['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        print(f"  idea 96's {ctx.mode} run: {len(out['order'])} meshes read")
        return out
    return Stage("source", guarded(fn), "the pins and idea 96's recorded inputs and check, read, not re-run")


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
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "idea 110's tool at its pin, then its --self-check")


def tree_stage() -> Stage:
    """Idea 100's build_tree per mesh over idea 79's groups, saved as an npz (left, right, group, triangles)."""
    def fn(ctx: Context):
        if not CFG["groups_file"]:
            raise Incomplete("configs/learned_node_batching.json groups_file is empty (TODO(main session): idea 79's prepare file)")
        trees: Dict[str, str] = {}
        for mesh in ctx.out["order"]:
            centroids, tris = read_groups(fc.REPO / CFG["groups_file"].format(mesh=mesh, mode=ctx.mode))
            tree = N100.build_tree(centroids, tris)
            path = ctx.stage_dir / f"{mesh}_tree.npz"
            np.savez(path, left=tree.left, right=tree.right, group=tree.group, triangles=tree.triangles)
            trees[mesh] = path.relative_to(ctx.root).as_posix()
            print(f"  {mesh}: tree over {int(np.count_nonzero(tree.group >= 0))} groups, {tree.left.size} nodes")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "idea 100's build_tree per mesh over idea 79's groups (npz per mesh)")


def train_stage() -> Stage:
    """The batching network, per seed, on the cut labels of the training poses. The trainer command is pinned in the config
    (train_cli, empty ends the run INCOMPLETE); the command gets the training pairs as an npz and writes an ONNX file with
    input "camera" (batch, 5) and output "batch_prob" (batch, N)."""
    def fn(ctx: Context):
        if not CFG["train_cli"]:
            raise Incomplete("configs/learned_node_batching.json train_cli is empty (TODO(main session): pin the trainer command)")
        cams, cuts = [], []
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            tree = np.load(ctx.root / ctx.out["trees"][mesh])
            vis = read_visible(mesh)
            cuts.append(C.cut_labels(vis, tree["left"], tree["right"], tree["group"], int(CFG["max_batch"])))
            cams.append(N100.camera_features(info["train_cameras"], info["rig_centre"], info["unit_radius"]))
        pairs = ctx.stage_dir / "train_pairs.npz"
        np.savez(pairs, camera=np.concatenate(cams), cut=np.concatenate(cuts).astype(np.uint8))
        models: Dict[str, str] = {}
        for seed in CFG["train_seeds"]:
            onnx = ctx.stage_dir / f"batch_net_seed{int(seed)}.onnx"
            fc.run([sys.executable, *CFG["train_cli"], "--pairs", str(pairs), "--seed", str(int(seed)), "--out", str(onnx)],
                   log=ctx.stage_dir / f"train_seed{int(seed)}.log")
            if not onnx.is_file():
                raise fc.StepFailed(f"the trainer wrote no {onnx.name} for seed {seed}")
            models[str(int(seed))] = onnx.relative_to(ctx.root).as_posix()
        return {"models": models, "pairs": pairs.relative_to(ctx.root).as_posix()}
    return Stage("train", guarded(fn), "the batching network per seed on the cut labels (ONNX), trainer pinned")


def batches_stage() -> Stage:
    """Per mesh: the held-out views' learned batch ids (ONNX inference at each camera position, timed and reported) and the
    fixed-depth ids, both as int32 (views, G) files for the tool. Visibility and materials are shared by both arms."""
    def fn(ctx: Context):
        import onnxruntime as ort  # the engine's onnxruntime (the same library idea 100's flow uses for its masks)

        sessions = {s: ort.InferenceSession(str(fc.REPO / ctx.out["models"][s])) for s in ctx.out["models"]}
        out: Dict[str, Dict[str, str]] = {}
        stats: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            tree = np.load(ctx.root / ctx.out["trees"][mesh])
            left, right, group = tree["left"], tree["right"], tree["group"]
            vis = read_visible(mesh)
            if vis.shape[0] != len(info["cap_far_rows"]):
                raise fc.StepFailed(f"{mesh}: {vis.shape[0]} visibility rows for {len(info['cap_far_rows'])} held-out views")
            G_ = vis.shape[1]
            material = C.split_materials(G_, int(CFG["materials"]), int(CFG["materials_seed"]))
            feats = N100.camera_features(view_cameras(info), info["rig_centre"], info["unit_radius"])
            fixed_node = C.ancestors_at_depth(left, right, group, int(CFG["fixed_depth"]))
            cover_fixed = np.broadcast_to(fixed_node, vis.shape)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            files = {}
            ids_fixed = C.batch_ids(vis, cover_fixed, material)
            files["fixed"] = folder / "batches_fixed.bin"
            np.ascontiguousarray(ids_fixed, np.int32).tofile(files["fixed"])
            stats[mesh] = {"fixed_draw_calls_mean": float(C.draw_calls(ids_fixed).mean())}
            for seed, sess in sessions.items():
                t0 = time.perf_counter()
                prob = sess.run(None, {"camera": feats})[0]
                infer_ms = (time.perf_counter() - t0) * 1e3 / max(1, feats.shape[0])
                cover = C.learned_cover(prob, float(CFG["tau"]), left, right, group)
                ids = C.batch_ids(vis, cover, material)
                name = f"learned_seed{int(seed)}"
                files[name] = folder / f"batches_{name}.bin"
                np.ascontiguousarray(ids, np.int32).tofile(files[name])
                stats[mesh][f"{name}_draw_calls_mean"] = float(C.draw_calls(ids).mean())
                stats[mesh][f"{name}_inference_ms_per_view"] = float(infer_ms)
            out[mesh] = {k: v.relative_to(ctx.root).as_posix() for k, v in files.items()}
            print(f"  {mesh}: batch files for {feats.shape[0]} views, arms {sorted(files)}")
        return {"batches": out, "stats": stats}
    return Stage("batches", guarded(fn), "the learned and fixed-depth batch files per mesh and seed (int32, (views, G))")


def time_mesh(ctx: Context, mesh: str, info: Dict[str, Any], batches: Dict[str, str], folder: Path) -> Dict[str, Any]:
    """One run of the tool on one mesh, on the held-out views, with the batch arms; header and rows checked."""
    folder.mkdir(parents=True, exist_ok=True)
    rows_file = F92.write_rows(folder / "view_rows.txt", info["cap_far_rows"])
    prefix = folder / "run"
    arms: List[str] = []
    names = ["fixed", "fixed_b"] + [f"learned_seed{int(s)}" for s in ctx.p["seeds"]]
    for name in names:
        src = "fixed" if name == "fixed_b" else name
        arms += ["--arm", f"{name}=batches:{ctx.root / batches[src]}"]
    args = [TOOL, *info["mesh_args"],
            *G.tool_arguments(rig_centre=info["rig_centre"], distances=info["distances"],
                              directions=CFG95["directions"], max_group=CFG95["max_group"], margin=CFG95["margin"],
                              poses=info["poses"], view_rows=rows_file, out=prefix, width=CFG95["width"],
                              height=CFG95["height"], fovy=info["fovy"], warmup=int(CFG["warmup"]),
                              repeats=ctx.p["repeats"], order_seed=int(CFG["order_seed"]), arms=arms),
            "--views", str(len(info["cap_far_rows"])), "--groups", str(int(info["groups"]))]
    proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
    if proc.returncode == 3:
        raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
    draw_path = Path(f"{prefix}_draw.csv")
    if not draw_path.is_file():
        raise fc.StepFailed(f"{mesh}: the tool wrote no {draw_path.name} (exit {proc.returncode})")
    header, rows = G.read_draw_csv(draw_path)
    problem = G.renderer_problem(header, CFG["renderer_required"])
    if problem:
        raise Incomplete(f"{mesh}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
    problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                 repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
    if problems:
        raise fc.StepFailed(f"{mesh}: draw.csv header: " + "; ".join(problems))
    bad = C.rows_complete(((int(r["view"]), r["arm"]) for r in rows), range(len(info["cap_far_rows"])), names)
    if bad:
        raise fc.StepFailed(f"{mesh}: draw.csv rows: " + "; ".join(bad))
    return {"dir": folder.relative_to(ctx.root).as_posix(), "draw": draw_path.relative_to(ctx.root).as_posix(),
            "header": dict(header)}


def timing_stage() -> Stage:
    def fn(ctx: Context):
        timed: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}")
            timed[mesh] = time_mesh(ctx, mesh, ctx.out["meshes"][mesh], ctx.out["batches"][mesh],
                                    ctx.stage_dir / mesh)
            print(f"  {mesh}: draws timed on {len(ctx.out['meshes'][mesh]['cap_far_rows'])} views")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "per mesh: the tool with arms fixed, fixed_b and learned_seedS, header and rows checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        nets = [f"learned_seed{s}" for s in seeds]
        arms = ["fixed", "fixed_b"] + nets
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            views, directions = info["cap_far_rows"], np.asarray(info["direction_id"], np.int64)
            _, rows = G.read_draw_csv(ctx.root / ctx.out["timed"][mesh]["draw"])
            sums[mesh] = {a: C.direction_sums(G.series(rows, a, views), directions, ids) for a in arms}
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"],
                              "gpu_ns_mean_fixed": float(G.series(rows, "fixed", views).mean()),
                              "gpu_ns_mean_learned": float(np.mean([G.series(rows, a, views).mean() for a in nets])),
                              "draw_calls_fixed": float(ctx.out["stats"][mesh]["fixed_draw_calls_mean"]),
                              "draw_calls_learned": float(np.mean([ctx.out["stats"][mesh][f"{a}_draw_calls_mean"]
                                                                   for a in nets])),
                              "worst_seed_ratio": max(float(sums[mesh][a].sum() / sums[mesh]["fixed"].sum()) for a in nets)}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(num: Dict[str, Dict[str, np.ndarray]], num_arms: List[str], den: Dict[str, Dict[str, np.ndarray]],
                   den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [num[m][a] for a in num_arms] for m in meshes},
                                      {m: den[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m]["fixed_b"] for m in meshes}, {m: sums[m]["fixed"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(sums, nets, sums, "fixed", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate}
            ctx.metrics[f"median_ratio_vs_fixed_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_fixed_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, learned / fixed {_f(gate['median'])} (CI upper {_f(gate['ci_upper'])}), "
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
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the pooled worst-seed median of learned / fixed and "
                                       "its joint CI; reported figures")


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
                 "| tier | meshes | learned / fixed (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |",
                 "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Visibility from idea 100's labels for both "
                  f"arms; materials synthetic (seed {CFG['materials_seed']}); fixed depth {CFG['fixed_depth']}; tau "
                  f"{CFG['tau']}; order seed {CFG['order_seed']}.", "", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | draw calls fixed (mean) | draw calls learned (mean) | GPU ns per view fixed "
                  "(mean) | GPU ns per view learned (mean) | worst-seed ratio |", "|---|---|---:|---:|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['draw_calls_fixed']:.1f} | "
                         f"{s['draw_calls_learned']:.1f} | {s['gpu_ns_mean_fixed']:.1f} | {s['gpu_ns_mean_learned']:.1f} | "
                         f"{_f(s['worst_seed_ratio'])} |")
        lines += ["", "## What this does not say", "",
                  "- Visibility is idea 100's label set for both arms and is not timed; a frame also pays to find it.",
                  "- The materials are synthetic; the driver's cost per state change is only approximated.",
                  "- The learned cut is trained on the reference cut rule, not on GPU time, and sees only the camera.",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a verdict.",
                  "- Image quality and correctness are reported only (the gate does not read them).", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values()),
                                           *(k for r in CFG["source_runs"].values() for k in r["input_pins"])]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=C.UNITS_EXPECTED,
              seeds=list(CFG["train_seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG95["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), train_stage(), batches_stage(), timing_stage(), score_stage(),
          summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
