"""
Idea 116 - a collision broad phase with learned pair pruning per region. Per size tier, on idea 96's 9 merged meshes, the CPU
time per frame of the learned broad phase (region lookup, then sort-and-sweep over the bodies in kept regions) against
sort-and-sweep over all bodies, on held-out synthetic body motion (the test scenes), with the pooled A/A control of the
baseline. Missed overlapping pairs are reported only. Plan: .ignore/implementation/plan_broadphase_pair_pruning.md.
Status: PLANNED, implementation only; the gate is PROPOSED and not yet confirmed by the owner.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85, 89,
92 and 93); nothing of theirs is rebound or edited. Idea 100's node_core is loaded by path for build_tree and Tree (the tree
over idea 79's groups). Used from them: idea 93's pooled_core (P), idea 56's bootstrap draws (K), idea 73's CI constants (BAR),
idea 95's Z (tier names, group names, tier shortfalls) and F95.guarded.

    source    the pins and idea 96's recorded inputs (its state.json), read, not re-run
    tool      the tool at its pin, then --self-check
    tree      per mesh: idea 100's build_tree over idea 79's group centroids, the tree cut at region_depth, the regions file
    motion    per mesh: the test scenes' bodies file (split_motion, fixed seeds)
    train     per mesh and seed: the region network on the train scenes; keep probabilities for the calib and test scenes
    tau       per mesh and seed: the keep threshold on the calib scenes (choose_tau), taus.json
    timing    per mesh: the tool on the test scenes (sap, sap_b, one learned arm per seed); header, rows and region parity checked
    score     per tier: idea 93's pooled statistic with sort-and-sweep as the denominator, the pooled A/A control, reported figures
    summary   the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import importlib.util
import json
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
NODE = _load("idea100_node_core", CFG["node_core"])

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded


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


def mesh_scenes(ctx: Context, mesh: str, split: str) -> np.ndarray:
    """(scenes, frames, bodies, 6) boxes of one split on one mesh's root box (split_motion, seeded per split and scene)."""
    tree = ctx.out["trees"][mesh]
    lo, hi = np.asarray(tree["bounds_min"], np.float64), np.asarray(tree["bounds_max"], np.float64)
    half = float(CFG["half_frac"]) * float(tree["diagonal"])
    speed = float(CFG["speed_frac"]) * float(tree["diagonal"])
    frames = int(ctx.p["frames"][split])
    return np.stack([Q.split_motion(split, s, lo, hi, int(CFG["bodies"]), frames, half, speed)
                     for s in range(int(ctx.p["scenes"][split]))])


def region_of_scene(scene: np.ndarray, tree: Dict[str, Any]) -> Tuple[np.ndarray, np.ndarray]:
    """Region ids (frames, bodies) and centres (frames, bodies, 3) of one scene, against the mesh's region boxes."""
    cen = Q.body_centres(scene)
    rmin, rmax = np.asarray(tree["region_min"], np.float64), np.asarray(tree["region_max"], np.float64)
    reg = np.stack([Q.region_ids(cen[t], rmin, rmax) for t in range(cen.shape[0])])
    return reg, cen


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode, read: every pinned file checked (idea 96's code and config, its state.json,
    idea 100's node_core, idea 93's pooled core), then idea 96's inputs taken as they are (tiers, triangle counts)."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root']}/state.json"
        pins = {**CFG["pins"], state_rel: run["state_sha256"]}
        problems = _pin_problems(pins)
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        stages = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"]
        if "inputs" not in stages:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks its inputs stage")
        meshes = stages["inputs"]["outputs"]["meshes"]
        order = stages["inputs"]["outputs"]["order"]
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 has {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes, {len(pins)} pinned files")
        return {"meshes": meshes, "order": order}
    return Stage("source", guarded(fn), "the pins and idea 96's recorded inputs (its state.json), read, not re-run")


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
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "the tool at its pin, then its --self-check")


def group_table(mesh: str) -> Tuple[np.ndarray, np.ndarray]:
    """Group centroids (G, 3) and triangle counts (G,) of idea 79's groups for one mesh.
    TODO(main session): read idea 95's prepare folder (07_prepare/<mesh>/groups.*, the file plan 116 section 3.2 takes from
    idea 100's plan 3.1). Its name and columns are not read yet, so the stage ends INCOMPLETE until this is wired."""
    if not CFG["groups_file"]:
        raise Incomplete("configs/broadphase_pair_pruning.json groups_file is empty: idea 79's group table is not wired yet "
                         "(TODO(main session), plan 116 section 3.2)")
    path = fc.REPO / CFG["groups_file"].format(mesh=mesh)
    if not path.is_file():
        raise Incomplete(f"{mesh}: {path.relative_to(fc.REPO).as_posix()} is missing")
    raise Incomplete(f"{mesh}: reading {path.name} is not wired yet (TODO(main session))")


def tree_stage() -> Stage:
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            centroids, triangles = group_table(mesh)
            tree = NODE.build_tree(centroids, triangles)
            cut = Q.tree_cut(tree.left, tree.right, int(CFG["region_depth"]))
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            path = Q.write_regions(folder / "regions.bin", tree.box_min[cut], tree.box_max[cut])
            lo, hi = tree.box_min[0], tree.box_max[0]
            out[mesh] = {"regions": path.relative_to(ctx.root).as_posix(), "count": int(cut.size),
                         "region_min": tree.box_min[cut].tolist(), "region_max": tree.box_max[cut].tolist(),
                         "extent": np.linalg.norm(tree.box_max[cut] - tree.box_min[cut], axis=1).tolist(),
                         "bounds_min": lo.tolist(), "bounds_max": hi.tolist(),
                         "diagonal": float(np.linalg.norm(hi - lo)), "tier": ctx.out["meshes"][mesh]["tier"]}
            print(f"  {mesh}: {cut.size} regions from {len(tree.group)} tree nodes")
        return {"trees": out}
    return Stage("tree", guarded(fn), "per mesh: idea 100's tree over idea 79's groups, the tree cut, the regions file")


def motion_stage() -> Stage:
    def fn(ctx: Context):
        files: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            test = mesh_scenes(ctx, mesh, "test")
            path = Q.write_bodies(folder / "bodies_test.bin", test)
            files[mesh] = {"bodies_test": path.relative_to(ctx.root).as_posix()}
            print(f"  {mesh}: {test.shape[0]} test scenes of {test.shape[1]} frames, {test.shape[2]} bodies")
        return {"motion": files}
    return Stage("motion", guarded(fn), "per mesh: the test scenes' bodies file (split_motion, fixed seeds)")


def train_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        test_rel: Dict[str, Dict[str, str]] = {}
        calib_rel: Dict[str, Dict[str, str]] = {}
        for mesh in ctx.out["order"]:
            tree = ctx.out["trees"][mesh]
            extent = np.asarray(tree["extent"], np.float64)
            regions = int(tree["count"])
            train = mesh_scenes(ctx, mesh, "train")
            features, labels = [], []
            for scene in train:
                reg, cen = region_of_scene(scene, tree)
                pairs = [Q.overlap_pairs(scene[t]) for t in range(scene.shape[0])]
                features.append(Q.region_features(reg, cen, extent).reshape(-1, len(Q.FEATURES)))
                labels.append(Q.region_labels(reg, pairs, regions).reshape(-1))
            X, y = np.concatenate(features), np.concatenate(labels)
            if int(y.sum()) == 0:
                raise Incomplete(f"{mesh}: no region holds an overlapping pair in the train scenes; the network is not trained")
            folder = ctx.stage_dir / mesh
            test_rel[mesh], calib_rel[mesh] = {}, {}
            calib, test = mesh_scenes(ctx, mesh, "calib"), mesh_scenes(ctx, mesh, "test")
            for seed in seeds:
                model = Q.fit_logistic(X, y, seed, epochs=int(CFG["epochs"]), lr=float(CFG["lr"]), l2=float(CFG["l2"]))
                for split, scenes in (("calib", calib), ("test", test)):
                    probs = np.zeros((scenes.shape[0], scenes.shape[1], regions), np.float32)
                    for s, scene in enumerate(scenes):
                        reg, cen = region_of_scene(scene, tree)
                        feats = Q.region_features(reg, cen, extent).reshape(-1, len(Q.FEATURES))
                        probs[s] = Q.predict(model, feats).reshape(scene.shape[0], regions)
                    if split == "test":
                        path = Q.write_probs(folder / f"probs_test_seed{seed}.bin", probs)
                        test_rel[mesh][str(seed)] = path.relative_to(ctx.root).as_posix()
                    else:
                        path = folder / f"probs_calib_seed{seed}.npy"
                        np.save(path, probs)
                        calib_rel[mesh][str(seed)] = path.relative_to(ctx.root).as_posix()
                print(f"  {mesh} seed {seed}: {int(y.sum())} positive region-frames of {y.size}")
        return {"networks": {"probs_test": test_rel, "probs_calib": calib_rel}}
    return Stage("train", guarded(fn), "per mesh and seed: the region network on the train scenes; keep probabilities for "
                                       "the calib and test scenes")


def tau_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        taus: Dict[str, Dict[str, float]] = {}
        for mesh in ctx.out["order"]:
            tree = ctx.out["trees"][mesh]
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
            for seed in seeds:
                probs = np.load(ctx.root / ctx.out["networks"]["probs_calib"][mesh][str(seed)]).reshape(scenes * frames, regions)
                try:
                    tau = Q.choose_tau(probs, body_region, pair_frame, pair_i, pair_j, float(CFG["hole_budget"]))
                except ValueError as exc:
                    raise Incomplete(f"{mesh} seed {seed}: {exc}")
                taus[mesh][str(seed)] = tau
                print(f"  {mesh} seed {seed}: tau {tau:.6g} over {pair_frame.size} calib overlapping pairs")
        path = ctx.stage_dir / "taus.json"
        path.write_text(json.dumps(taus, indent=1), encoding="utf-8")
        return {"taus": taus, "taus_file": path.relative_to(ctx.root).as_posix()}
    return Stage("tau", guarded(fn), "per mesh and seed: the keep threshold on the calib scenes (missed share at most "
                                     f"{CFG['hole_budget']})")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        scenes, frames = int(ctx.p["scenes"]["test"]), int(ctx.p["frames"]["test"])
        warmup, repeats = int(CFG["warmup"]), int(ctx.p["repeats"])
        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            tree = ctx.out["trees"][mesh]
            folder = ctx.stage_dir / mesh
            csv_path = folder / "run_broadphase.csv"
            dump_path = folder / "region_dump.bin"
            args: List[Any] = [TOOL, "--regions", ctx.root / tree["regions"],
                               "--bodies", ctx.root / ctx.out["motion"][mesh]["bodies_test"],
                               "--warmup", str(warmup), "--repeats", str(repeats),
                               "--order-seed", str(int(CFG["order_seed"])), "--out", folder / "run",
                               "--dump-regions", dump_path,
                               "--arm", "sap=sap", "--arm", "sap_b=sap"]
            arms = ["sap", "sap_b"]
            for seed in seeds:
                tau = ctx.out["taus"][mesh][str(seed)]
                probs_rel = ctx.out["networks"]["probs_test"][mesh][str(seed)]
                args += ["--probs", f"seed{seed}={ctx.root / probs_rel}",
                         "--arm", f"learned_seed{seed}=learned:seed{seed}:{tau!r}"]
                arms.append(f"learned_seed{seed}")
            proc = fc.run([str(a) for a in args], log=folder / "tool.log")
            if not (csv_path.is_file() and dump_path.is_file()):
                raise fc.StepFailed(f"{mesh}: the tool wrote no {csv_path.name} or no {dump_path.name} (exit {proc.returncode})")
            header, rows = Q.read_rows(csv_path)
            problems = Q.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=warmup, repeats=repeats,
                                         scenes=scenes, frames=frames, bodies=int(CFG["bodies"]),
                                         regions=int(tree["count"]))
            if problems:
                raise fc.StepFailed(f"{mesh}: csv header: " + "; ".join(problems))
            try:
                Q.check_rows(rows, scenes, frames, arms)
            except ValueError as exc:
                raise fc.StepFailed(f"{mesh}: {exc}")
            # The tool's region of every body equals the flow's region_ids, exactly (plan 3.2).
            test = mesh_scenes(ctx, mesh, "test")
            expected = np.stack([region_of_scene(test[s], tree)[0] for s in range(scenes)])
            got = Q.read_dump(dump_path)
            if got.shape != expected.shape or not np.array_equal(got, expected):
                raise fc.StepFailed(f"{mesh}: the tool's region ids differ from region_ids in "
                                    f"{int(np.sum(got != expected)) if got.shape == expected.shape else 'shape'} entries")
            out[mesh] = {"csv": csv_path.relative_to(ctx.root).as_posix(), "header": dict(header)}
            print(f"  {mesh}: {len(rows)} rows, region ids equal region_ids")
        return {"timing": out}
    return Stage("timing", guarded(fn), "per mesh: the tool on the test scenes (sap, sap_b, one learned arm per seed); "
                                        "header, rows and region parity checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        scenes = int(ctx.p["scenes"]["test"])
        frames = int(ctx.p["frames"]["test"])
        order = list(ctx.out["order"])
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        learned = [f"learned_seed{s}" for s in seeds]
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            header, rows = Q.read_rows(ctx.root / ctx.out["timing"][mesh]["csv"])
            host = header.get("host_cpu", "")
            if not CFG["cpu_required"]:
                problems.append(f"{mesh}: cpu_required is empty; the timing host is not named (host CPU {host!r})")
            elif CFG["cpu_required"] not in host:
                problems.append(f"{mesh}: host CPU {host!r} is not {CFG['cpu_required']!r}")
            arms = ["sap", "sap_b"] + learned
            sums[mesh] = {a: Q.column_sums(rows, a, "cpu_ns_median", scenes) for a in arms}
            cand = {a: Q.column_sums(rows, a, "candidates", scenes) for a in arms}
            kept = {a: Q.column_sums(rows, a, "kept_bodies", scenes) for a in arms}
            reported = {a: Q.column_sums(rows, a, "reported_pairs", scenes) for a in arms}
            truth = Q.column_sums(rows, "sap", "true_pairs", scenes)
            bodies = int(header["bodies"])
            per_mesh[mesh] = {
                "tier": ctx.out["trees"][mesh]["tier"], "regions": int(ctx.out["trees"][mesh]["count"]),
                "worst_seed_ratio": max(float(sums[mesh][a].sum() / sums[mesh]["sap"].sum()) for a in learned),
                "candidate_ratio": max(float(cand[a].sum() / cand["sap"].sum()) for a in learned),
                "missed_share": max(float(1.0 - reported[a].sum() / truth.sum()) for a in learned) if truth.sum() > 0 else float("nan"),
                "kept_share": max(float(kept[a].sum() / (scenes * frames * bodies)) for a in learned),
            }
        draws = K.split_bootstrap_draws(scenes, BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL
        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["trees"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m]["sap_b"] for m in meshes}, {m: sums[m]["sap"] for m in meshes},
                                       draws, level, limit, half)
            gate = P.pooled_median_ci({m: [sums[m][a] for a in learned] for m in meshes},
                                      {m: sums[m]["sap"] for m in meshes}, draws, level)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate}
            ctx.metrics[f"median_ratio_vs_sap_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_sap_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled learned / sweep {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["trees"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier or another CPU says nothing about the arms.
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
            rows.append({"unit": unit, "median_ratio_vs_sap": u["gate"]["median"],
                         "ci_upper_vs_sap": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | learned / sort-and-sweep CPU (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the test scenes resampled jointly across the tier's meshes "
                  f"({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Order seed {CFG['order_seed']}, "
                  f"{CFG['bodies']} bodies per scene.", "", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | regions | worst-seed ratio | candidate pairs ratio | missed overlapping share | kept bodies "
                  "share |", "|---|---|---:|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {s['tier']} | {s['regions']} | {_f(s['worst_seed_ratio'])} | "
                         f"{_f(s['candidate_ratio'])} | {_f(s['missed_share'])} | {_f(s['kept_share'])} |")
        lines += ["", "## What this does not say", "",
                  "- The network runs offline; its inference is not in the timed loop (plan 116 section 5).",
                  "- The baseline is one-axis sort-and-sweep; a uniform grid or a dynamic BVH is not in this gate.",
                  "- The motion is synthetic (three attractors); a real scene needs its own data.",
                  "- Frames inside a scene are correlated; the bootstrap resamples 16 scenes per tier, so the CI is optimistic.",
                  "- Missed overlapping pairs are reported as raw data; the threshold budget is set on the calib scenes.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values())]}),
    # Full: idea 96's 9 merged meshes, three seeds, 16 test scenes of 100 frames, 20 timed rounds.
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
