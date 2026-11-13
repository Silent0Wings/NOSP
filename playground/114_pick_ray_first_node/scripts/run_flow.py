"""
Idea 114 - mouse picking that tests the likely-hit tree node first. Per size tier, on idea 96's 9 merged meshes, the CPU time
per ray of the learned pick (the view's hinted leaves tested first, then the same near-first tree walk) against the standard
near-first tree walk, both timed by idea 114's tool (build-variants/x114). Learned hints come from idea 100's network, pinned
and run here, not retrained. Plan: .ignore/implementation/plan_pick_ray_first_node.md.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85, 89,
92 and 93); idea 100's node_core.py is loaded by path for build_tree and camera_features. Nothing of theirs is edited. Used
from idea 96: its meshes, cap views and direction ids, idea 93's pooled_core (P), idea 92's write_rows and the bootstrap
draws (K), idea 73's CI constants (BAR), idea 87's CSV reader and checks (G, through idea 96).

    source     the pins and idea 96's recorded inputs (meshes, cap views, direction ids), read, not re-run
    tool       idea 114's tool at its pin, then --self-check
    tree       per mesh, idea 100's build_tree over idea 79's groups, written as the tool's tree file
    hints      per mesh and seed, idea 100's network (ONNX, pinned) at each cap view's camera, the K best leaves per view
    pick       per mesh, the tool on the cap views: the standard walk twice (A/A), then each seed's learned pick
    score      per tier: the pooled A/A control and the pooled worst-seed median of the learned pick with its joint CI
    summary    the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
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

import pick_ray_first_node_core as Q  # noqa: E402  (this idea's gate, hints, pixels and file layouts)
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
N100 = _load("idea100_nodes", CFG["idea100_nodes"])  # build_tree and camera_features of idea 100's node_core.py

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


def read_groups(path: Path) -> tuple:
    """(centroids (G, 3), group_triangles: list of G index arrays) of idea 79's groups for one mesh.
    TODO(main session): the file name and columns of idea 95's 07_prepare/<mesh>/groups.* are not confirmed yet; confirm
    them in playground/79_view_culled_imposter_buckets/cpp/src/nosp_x79_buckets.cpp (prepare mode) before the first run."""
    raise Incomplete(f"TODO(main session): read idea 79's group file {path} (name and columns not confirmed yet)")


def read_view_cameras(poses: Path, rows: List[int]) -> np.ndarray:
    """(V, 3) camera positions of the given pose rows, in order.
    TODO(main session): the pose CSV columns are read by idea 92's pose reader (ReadPosesCsv in the engine); wire that here
    once the column names are confirmed. Until then the hint stage ends INCOMPLETE."""
    raise Incomplete(f"TODO(main session): read the camera positions of rows {rows[:3]}... from {poses}")


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode, read: every pinned file checked (idea 96's code and config, its state.json,
    its merged meshes and poses), then idea 96's inputs and check outputs taken as they are."""
    def fn(ctx: Context):
        run96 = F96.CFG["source_runs"][ctx.mode]
        state_rel = f"{run96['root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG["pins"], state_rel: run96["state_sha256"]}
        if any(not want for want in pins.values()):
            raise Incomplete("configs/pick_ray_first_node.json has empty pins; fill them after idea 96's run is read")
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
            raise fc.StepFailed(f"idea 96 read {sorted(out['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        print(f"  idea 96's {ctx.mode} run: {len(out['order'])} meshes read")
        return out
    return Stage("source", guarded(fn), "the pins and idea 96's recorded inputs and check outputs, read, not re-run")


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
            centroids, group_tris = read_groups(fc.REPO / CFG["groups"][ctx.mode].format(mesh=mesh))
            tree = N100.build_tree(centroids, [len(t) for t in group_tris])
            path = Q.write_tree_file(ctx.stage_dir / mesh / "tree.bin", tree.left, tree.right, tree.group, group_tris)
            trees[mesh] = path.relative_to(ctx.root).as_posix()
            print(f"  {mesh}: tree over {len(group_tris)} groups, {tree.left.shape[0]} nodes")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "per mesh, idea 100's build_tree over idea 79's groups, written as the tool's tree file")


def hints_stage() -> Stage:
    def fn(ctx: Context):
        import onnxruntime as ort  # type: ignore # only this stage needs it

        seeds = [int(s) for s in ctx.p["seeds"]]
        hints: Dict[str, Dict[str, str]] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            if CFG["unit_radius"] is None:
                raise Incomplete("configs/pick_ray_first_node.json unit_radius is null; take it from idea 100's flow")
            tree = Q.read_tree_file(ctx.root / ctx.out["trees"][mesh])
            views = [int(v) for v in info["cap_far_rows"]]
            cameras = read_view_cameras(fc.REPO / info["poses"], views)
            feats = N100.camera_features(cameras, info["rig_centre"], float(CFG["unit_radius"]))
            hints[mesh] = {}
            for s in seeds:
                model = CFG["models"][str(s)]
                if not model["path"] or not model["sha256"]:
                    raise Incomplete(f"configs/pick_ray_first_node.json models[{s}] is not pinned (idea 100's network)")
                if fc.sha256_file(fc.REPO / model["path"]) != model["sha256"]:
                    raise fc.StepFailed(f"{model['path']} does not match its pin")
                sess = ort.InferenceSession(str(fc.REPO / model["path"]), providers=["CPUExecutionProvider"])
                keep = sess.run(["keep_prob"], {"camera": feats})[0]
                # group_of_node: idea 100's tree gives a group id for each leaf; the same ids are in the tree file
                hint = Q.hint_rows(keep, tree["group"], int(CFG["hint_k"]))
                path = Q.write_hint_file(ctx.stage_dir / mesh / f"hint_seed{s}.bin", hint)
                hints[mesh][str(s)] = path.relative_to(ctx.root).as_posix()
        return {"hints": hints}
    return Stage("hints", guarded(fn), "per mesh and seed, idea 100's network (ONNX, pinned, not retrained) at each cap view's "
                                       "camera, the K best leaves per view")


def pick_mesh(ctx: Context, mesh: str, info: Dict[str, Any], folder: Path) -> Dict[str, Any]:
    """One run of the tool on one mesh: the cap views, the shared pixels, the standard walk twice and each seed's hint."""
    folder.mkdir(parents=True, exist_ok=True)
    rows_file = F92.write_rows(folder / "view_rows.txt", info["cap_far_rows"])
    pixels = Q.write_pixels(folder / "pixels.csv",
                            Q.split_pick_pixels(int(CFG["pixel_seed"]), int(CFG["rays"]), CFG95["width"], CFG95["height"]))
    arms = ["baseline=bvh", "baseline_b=bvh"]
    for s in ctx.p["seeds"]:
        arms.append(f"hint_seed{int(s)}=hint:{ctx.root / ctx.out['hints'][mesh][str(int(s))]}")
    prefix = folder / "run"
    args = [TOOL, *Q.tool_arguments(mesh_args=info["mesh_args"], tree=ctx.root / ctx.out["trees"][mesh], poses=info["poses"],
                                    view_rows=rows_file, pixels=pixels, out=prefix, width=CFG95["width"],
                                    height=CFG95["height"], fovy=info["fovy"], warmup=int(CFG["warmup"]),
                                    repeats=ctx.p["repeats"], order_seed=int(CFG["order_seed"]), arms=arms)]
    proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
    if proc.returncode == 3:
        raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
    pick_path = Path(f"{prefix}_pick.csv")
    if not pick_path.is_file():
        raise fc.StepFailed(f"{mesh}: the tool wrote no {pick_path.name} (exit {proc.returncode})")
    header, rows = G.read_draw_csv(pick_path)
    problem = G.renderer_problem(header, CFG["renderer_required"])
    if problem:
        raise Incomplete(f"{mesh}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
    problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                 repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
    if header.get("rays") != str(int(CFG["rays"])):
        problems.append(f"rays {header.get('rays')!r}, expected {CFG['rays']}")
    if problems:
        raise fc.StepFailed(f"{mesh}: pick.csv header: " + "; ".join(problems))
    expected = len(info["cap_far_rows"]) * len(arms)
    if len(rows) != expected:
        raise fc.StepFailed(f"{mesh}: {len(rows)} pick rows, expected {expected} (views x arms)")
    return {"dir": folder.relative_to(ctx.root).as_posix(), "pick": pick_path.relative_to(ctx.root).as_posix(),
            "header": dict(header)}


def pick_stage() -> Stage:
    def fn(ctx: Context):
        picked: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}")
            picked[mesh] = pick_mesh(ctx, mesh, ctx.out["meshes"][mesh], ctx.stage_dir / mesh)
            print(f"  {mesh}: picks timed on {len(ctx.out['meshes'][mesh]['cap_far_rows'])} views")
        return {"picked": picked}
    return Stage("pick", guarded(fn), "per mesh: the tool on the cap views, the standard walk twice and each seed's hint, "
                                      "header and rows checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        hint_arms = [f"hint_seed{s}" for s in seeds]
        base: Dict[str, np.ndarray] = {}
        base_b: Dict[str, np.ndarray] = {}
        learned: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            views = [int(v) for v in info["cap_far_rows"]]
            dirs = np.asarray(info["direction_id"], np.int64)
            _, rows = G.read_draw_csv(ctx.root / ctx.out["picked"][mesh]["pick"])
            base[mesh] = Q.direction_sums(Q.view_values(rows, "baseline", views), dirs, ids)
            base_b[mesh] = Q.direction_sums(Q.view_values(rows, "baseline_b", views), dirs, ids)
            learned[mesh] = {a: Q.direction_sums(Q.view_values(rows, a, views), dirs, ids) for a in hint_arms}
            # Correctness, reported only: views whose checksum of hits differs from the standard walk's.
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"],
                              "worst_seed_ratio": max(float(learned[mesh][a].sum() / base[mesh].sum()) for a in hint_arms),
                              "checksum_differs": {a: _differs(rows, a, "baseline", views) for a in hint_arms}}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        problems: List[str] = []
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: base_b[m] for m in meshes}, {m: base[m] for m in meshes}, draws, level, limit, half)
            gate = P.pooled_median_ci({m: [learned[m][a] for a in hint_arms] for m in meshes},
                                      {m: base[m] for m in meshes}, draws, level)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate}
            ctx.metrics[f"median_ratio_vs_baseline_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_baseline_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, learned / standard walk {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        for mesh in order:
            renderer = G.renderer_problem(ctx.out["picked"][mesh]["header"], CFG["renderer_required"])
            if renderer:
                problems.append(f"{mesh}: {renderer}")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier or another GPU says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control of the standard walk, the pooled worst-seed median of "
                                       "the learned pick and its joint CI; reported figures")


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
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | learned pick / standard walk (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). {CFG['rays']} rays per view, order seed "
                  f"{CFG['order_seed']}.", "", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | worst-seed ratio | views whose hits differ from the standard walk (per seed) |",
                  "|---|---|---:|---:|---|"]
        for m, s in per_mesh.items():
            differs = ", ".join(f"{a}: {n}" for a, n in s["checksum_differs"].items())
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {_f(s['worst_seed_ratio'])} | {differs} |")
        lines += ["", "## What this does not say", "",
                  "- The standard walk is the denominator: the usual near-first tree walk. A faster engine walk would change it.",
                  "- The hint is per camera view; the pixels of one view share it. A pointer far from the hinted leaves gains nothing.",
                  "- Each ray is timed hot: one view's rays back to back, the tree in cache. It is a floor on a real pick, not a "
                  "ceiling.",
                  "- Correctness is reported, not gated: the hinted walk is exact, so any difference is a tie or a bug to read.",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a verdict.",
                  ""]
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
                                           *(m["path"] for m in CFG["models"].values() if m["path"])]}),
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
