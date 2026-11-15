"""
Idea 115 - gameplay raycasts that reuse idea 103's subtree skip: per size tier, the CPU time of 512 line-of-sight queries
per view (a segment from the view's camera to a seeded target on the mesh) walked through idea 103's BVH8_CPU (a copy with
a segment end, nosp_x115_gameplay_ray_skip), with idea 103's network's disabled subtrees skipped, against the same walk with
no node skipped. Idea 103's trees, group keep probabilities and taus are its finished run's (pinned, never retrained here).
Plan: .ignore/implementation/plan_gameplay_ray_skip.md.

How the reuse works. Idea 103's flow is loaded by path under a private name (it loads idea 96's flow, which loads idea 95's,
which loads ideas 79, 85, 89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 103's source stage
(idea 96's and idea 95's recorded outputs, pinned), its read_groups, read_poses, write_rows, _read_trace, bind,
measured_dir and _num; idea 103's ray_core (the trace columns, the trace checks and the hole share); idea 93's pooled_core
(P); idea 56's bootstrap draws (K); idea 73's CI constants (BAR); idea 95's configs/size_tiers.json (through idea 103's CFG95).

    source      idea 103's source stage: the pins, idea 96's and idea 95's recorded outputs, read, not re-run
    run103      idea 103's finished run of the same mode: its state.json pinned, its tree and train outputs read
    tool        idea 115's tool at its pin, then --self-check
    targets     per mesh, the seeded targets (512 full, 16 quick; split_targets over idea 79's group centroids), written as CSV
    timing      per mesh: the tool on the cap views, arms full, full_b, gameplay_seed<S> and the two ablations per seed
                (distance, constant: reported only); header and rows checked
    score       per mesh, the network-must-decide guard (INCOMPLETE on a degenerate learned arm); per tier: the pooled A/A
                control, the pooled worst-seed median and its joint CI, the ablations and the holes (reported)
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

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

import gameplay_ray_skip_core as Q  # noqa: E402  (this idea's gate, arms, targets, removal rule and guard)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "gameplay_ray_skip.json").read_text(encoding="utf-8"))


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


F103 = _load("idea103_flow", CFG["idea103_flow"])
F96 = F103.F96
F95, F93, F92, G, Z = F96.F95, F96.F93, F96.F92, F96.G, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR
R103 = F103.Q  # idea 103's ray_core: the trace columns, their checks and the hole share
CFG95 = F103.CFG95  # idea 95's configs/size_tiers.json, as idea 103 drew with it
MS = F103.MS

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _num(v: Any) -> str:
    return f"{float(v):.17g}"


def write_targets(path: Path, points: np.ndarray) -> Path:
    """The targets as CSV, one 'x,y,z' line each, %.9g (round-trips float32, which the tool reads)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{x:.9g},{y:.9g},{z:.9g}" for x, y, z in np.asarray(points, np.float64).reshape(-1, 3)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def read_probs(path: Path, views: int, groups: int) -> np.ndarray:
    """(views, groups) float32 keep probabilities as the tool reads them (raw little-endian float32, row-major)."""
    p = np.fromfile(path, dtype="<f4")
    if p.size != views * groups:
        raise fc.StepFailed(f"{path.name} holds {p.size} values, expected {views} x {groups}")
    return p.reshape(views, groups).astype(np.float64)


def write_probs(path: Path, probs: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.asarray(probs, "<f4").tofile(path)
    return path


# -- stages ---------------------------------------------------------------------------------------------------------

def run103_stage() -> Stage:
    """Idea 103's finished run of the same mode, read: its state.json pinned, its tree and train outputs taken as they
    are (the trees, the group keep probabilities of the cap views and the taus). Nothing is retrained here."""
    def fn(ctx: Context):
        run = CFG["idea103_runs"][ctx.mode]
        state_rel = f"{run['root']}/state.json"
        state_path = fc.REPO / state_rel
        if not run["state_sha256"]:
            raise Incomplete(f"configs/gameplay_ray_skip.json idea103_runs.{ctx.mode}.state_sha256 is empty; pin "
                             f"{state_rel} ({fc.sha256_file(state_path) if state_path.is_file() else 'missing'})")
        if not state_path.is_file() or fc.sha256_file(state_path) != run["state_sha256"]:
            raise fc.StepFailed(f"{state_rel} is missing or not the pinned digest {run['state_sha256']}")
        stages = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("tree", "train") if s not in stages]
        if missing:
            raise Incomplete(f"idea 103's {ctx.mode} run lacks its stages {missing}; it must finish first")
        trees = stages["tree"]["outputs"]["trees"]
        trained = stages["train"]["outputs"]["trained"]
        order = list(ctx.out["order"])
        absent = [m for m in order if m not in trees or m not in trained]
        if absent:
            raise fc.StepFailed(f"idea 103's {ctx.mode} run has no tree or no trained network for {absent}")
        root = fc.REPO / run["root"]
        groups = {m: int(trees[m]["groups"]) for m in order}
        probs = {m: {str(s): str(root / trained[m][str(s)]["probs"]) for s in ctx.p["seeds"]} for m in order}
        taus = {m: {str(s): float(trained[m][str(s)]["tau"]) for s in ctx.p["seeds"]} for m in order}
        print(f"  idea 103's {ctx.mode} run: trees and {len(ctx.p['seeds'])} seeds per mesh read, not retrained")
        return {"groups": groups, "probs": probs, "tau": taus, "run103": run["root"]}
    return Stage("run103", guarded(fn), "idea 103's recorded tree and train outputs (probabilities and taus), read, not "
                                        "retrained")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/115_gameplay_ray_skip/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/gameplay_ray_skip.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "idea 115's tool at its pin, then its --self-check")


def targets_stage() -> Stage:
    """Per mesh: the seeded targets, drawn from idea 79's group centroids (idea 103's read_groups) by split_targets."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            _, centroid, _ = F103.read_groups(fc.REPO / info["groups"])
            points = Q.split_targets(centroid, int(ctx.p["queries"]), int(CFG["target_seed"]))
            path = write_targets(ctx.stage_dir / m / "targets.csv", points)
            out[m] = {"file": _rel(ctx, path), "count": int(points.shape[0]), "groups": int(centroid.shape[0])}
            print(f"  {m}: {out[m]['count']} targets from {out[m]['groups']} groups")
        return {"targets": out}
    return Stage("targets", guarded(fn), "per mesh: the seeded targets (512 full, 16 quick; split_targets over idea 79's group centroids)")


def _network_removal(probs: np.ndarray, tau: float, removable: np.ndarray) -> np.ndarray:
    """(V, G) 0/1: the groups the network's skip arm removes on each view (below tau and removable, as the tool applies it)."""
    rows = [Q.removed_groups(row, tau) for row in probs]
    return np.stack(rows).astype(np.int64) * removable.astype(np.int64)[None, :]


def timing_stage() -> Stage:
    """Per mesh: idea 115's tool on the held-out far cap views with the arms full, full_b, one gameplay arm per seed (its
    --probs and --tau, from idea 103's run) and the two ablations per seed (written here, reported only). Header and rows
    checked; a missing or extra row is a StepFailed."""
    def fn(ctx: Context):
        F103.bind(ctx)
        seeds = [int(s) for s in ctx.p["seeds"]]
        arms = Q.all_arm_names(seeds)
        # Pre-build checklist item 7: the output-only part of the network-must-decide guard runs before any timing, on every
        # mesh first (the full guard, with the traced counts, stays in the score stage).
        early: List[str] = []
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            removable, _, _ = F103.read_groups(fc.REPO / info["groups"])
            groups_count = int(ctx.out["targets"][m]["groups"])
            for s in seeds:
                probs = read_probs(Path(ctx.out["probs"][m][str(s)]), len(info["cap_far_rows"]), groups_count)
                removed = _network_removal(probs, float(ctx.out["tau"][m][str(s)]), removable)
                early += [f"{m} {Q.gameplay_arm(s)}: {t}" for t in Q.removal_problems(removed)]
        if early:
            raise Incomplete("BLOCKED: degenerate (before timing): " + "; ".join(early))
        timed: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{m}: {problem}")
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            views = [int(v) for v in info["cap_far_rows"]]
            groups_count = int(ctx.out["targets"][m]["groups"])
            rows_file = F103.write_rows(folder / "view_rows.txt", views)
            prefix = folder / "run"
            args: List[Any] = [TOOL, *[str(a) for a in info["mesh_args"]],
                               "--max-group", str(int(CFG95["max_group"])),
                               "--poses", str(MS.measured_dir(m) / "poses.csv"),
                               "--view-rows", str(rows_file),
                               "--targets", str(ctx.root / ctx.out["targets"][m]["file"]),
                               "--out", str(prefix),
                               "--warmup", str(int(CFG["warmup"])),
                               "--repeats", str(ctx.p["repeats"]),
                               "--order-seed", str(int(CFG["order_seed"]))]
            # The ablations need the network's removal per view and the camera of each view (distance) or the mean (constant).
            removable, centroid, _ = F103.read_groups(fc.REPO / info["groups"])
            cams = F103.read_poses(MS.measured_dir(m) / "poses.csv")[np.asarray(views, np.int64)]
            for s in seeds:
                arm = Q.gameplay_arm(s)
                tau = float(ctx.out["tau"][m][str(s)])
                probs = read_probs(Path(ctx.out["probs"][m][str(s)]), len(views), groups_count)
                args += ["--probs", f"{arm}={ctx.out['probs'][m][str(s)]}", "--tau", f"{arm}={_num(tau)}"]
                net_removed = _network_removal(probs, tau, removable)
                dist = Q.distance_probs(centroid, cams, net_removed, removable)
                const = Q.constant_probs(probs)
                for kind, values, kind_tau in (("distance", dist, 0.5), ("constant", const, tau)):
                    name = Q.ablation_arm(kind, s)
                    path = write_probs(folder / f"{name}.f32", values)
                    args += ["--probs", f"{name}={path}", "--tau", f"{name}={_num(kind_tau)}"]
            if CFG["allow_battery"]:
                args.append("--allow-battery")
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
            trace_path = Path(f"{prefix}_trace.csv")
            if not trace_path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {trace_path.name} (exit {proc.returncode})")
            header, rows = F103._read_trace(trace_path)
            problems = Q.tool_header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                              repeats=ctx.p["repeats"], queries=int(ctx.p["queries"]),
                                              passes=int(CFG["passes_per_sample"]),
                                              allow_battery=bool(CFG["allow_battery"]))
            problems += R103.trace_problems(rows, views, arms, int(ctx.p["queries"]))
            # Parity (audit S2 of idea 103, kept): the custom walk against tinybvh's own Intersect, within 1e-4 of the rays.
            mism = header.get("walk_mismatches")
            if mism is None or not str(mism).isdigit():
                problems.append(f"the tool's header has no walk_mismatches count ({mism!r})")
            elif int(mism) > 1e-4 * len(views) * int(ctx.p["queries"]):
                problems.append(f"the custom walk differs from tinybvh's Intersect on {mism} queries "
                                f"(over 1e-4 of {len(views) * int(ctx.p['queries'])})")
            if header.get("groups") != str(groups_count):
                problems.append(f"groups {header.get('groups')!r}, idea 79's groups.csv has {groups_count}")
            if problems:
                raise fc.StepFailed(f"{m}: trace.csv: " + "; ".join(problems))
            timed[m] = {"dir": _rel(ctx, folder), "trace": _rel(ctx, trace_path), "header": dict(header),
                        "views": len(views), "rows": len(rows)}
            print(f"  {m}: traced on {timed[m]['views']} views, {len(arms)} arms")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "per mesh: the tool on the cap views, arms full, full_b, gameplay_seed<S> and the "
                                        "ablations; header and rows checked")


def score_stage() -> Stage:
    """Per mesh: the network-must-decide guard (INCOMPLETE, never a verdict, on a degenerate learned arm). Per tier: the
    pooled A/A control (full_b / full), the pooled worst-seed median sum(gameplay) / sum(full) with its joint CI, the two
    ablations (reported) and the nodes visited and the holes (reported)."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        skips = [Q.gameplay_arm(s) for s in seeds]
        ablations = [Q.ablation_arm(k, s) for s in seeds for k in Q.ABLATIONS]
        arms = Q.all_arm_names(seeds)
        problems: List[str] = []
        degenerate: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for m in order:
            info, timed = ctx.out["meshes"][m], ctx.out["timed"][m]
            views, directions = info["cap_far_rows"], np.asarray(info["direction_id"], np.int64)
            _, rows = F103._read_trace(ctx.root / timed["trace"])
            sums[m] = {a: P.direction_sums(R103.trace_series(rows, a, views, "ns_median"), directions, ids) for a in arms}
            # The network must decide something (owner, round 51, item 3): the learned arm's removal on each view, the subtrees
            # it skips and its blocked answers against the full arm's.
            removable, _, _ = F103.read_groups(fc.REPO / info["groups"])
            groups_count = int(ctx.out["targets"][m]["groups"])
            hits_full = R103.trace_series(rows, Q.ARM_FULL, views, "hits")
            for s in seeds:
                arm = Q.gameplay_arm(s)
                tau = float(ctx.out["tau"][m][str(s)])
                probs = read_probs(Path(ctx.out["probs"][m][str(s)]), len(views), groups_count)
                found = Q.learned_arm_problems(_network_removal(probs, tau, removable),
                                               R103.trace_series(rows, arm, views, "blocks_off"),
                                               R103.trace_series(rows, arm, views, "hits"), hits_full)
                degenerate += [f"{m} {arm}: {text}" for text in found]
            per_mesh[m] = {"tier": info["tier"], "triangles": info["triangles"],
                           "nodes_full": float(np.mean(R103.trace_series(rows, Q.ARM_FULL, views, "nodes_visited"))),
                           "nodes_skip": {a: float(np.mean(R103.trace_series(rows, a, views, "nodes_visited")))
                                          for a in skips},
                           "holes": {a: R103.hole_share(rows, a, views) for a in skips + ablations},
                           "removed_share": {a: float(R103.trace_series(rows, a, views, "removed_tris").mean())
                                             / float(info["triangles"]) for a in skips + ablations},
                           "hit_share_vs_full": {a: float(R103.trace_series(rows, a, views, "hits").sum())
                                                 / max(1.0, float(hits_full.sum())) for a in skips + ablations},
                           "worst_seed_ratio": max(float(sums[m][a].sum() / sums[m][Q.ARM_FULL].sum()) for a in skips)}
        if degenerate:
            raise Incomplete("BLOCKED: degenerate learned arm (the network decided nothing useful): " + "; ".join(degenerate))
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(num: Dict[str, Dict[str, np.ndarray]], num_arms: List[str], meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [num[m][a] for a in num_arms] for m in meshes},
                                      {m: sums[m]["full"] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m]["full_b"] for m in meshes}, {m: sums[m]["full"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(sums, skips, meshes)
            abl = {a: pooled(sums, [a], meshes) for a in ablations}
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "ablations": abl}
            ctx.metrics[f"median_ratio_vs_full_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_full_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled gameplay / full {_f(gate['median'])} (CI upper "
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
        # Every figure above is kept either way; a failing control or a short tier says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "the network-must-decide guard per mesh; per tier: the pooled A/A control, the pooled "
                                       "worst-seed median and its joint CI, the ablations and the holes (reported)")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_full": u["gate"]["median"], "ci_upper_vs_full": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        # A PASS is unearned when an ablation (constant or distance, which make no real choice) is at least as fast as the
        # learned arm on some tier: the gain then comes from the walk, not from the network. Reported beside the decision.
        unearned = [f"{unit} {a} (pooled {_f(v['median'])} <= gate {_f(u['gate']['median'])})"
                    for unit, u in units.items() for a, v in u["ablations"].items()
                    if np.isfinite(v["median"]) and v["median"] <= u["gate"]["median"]]
        verdict_line = f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail})."
        if result.verdict == "PASS" and unearned:
            verdict_line += " PASS UNEARNED: an ablation is at least as fast as the learned arm on " + "; ".join(unearned) + "."
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 verdict_line, "",
                 "| tier | meshes | gameplay / full (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |",
                 "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", "## Ablations (reported, never gated)", "",
                  "The network replaced by a constant (its mean keep probability per group, the same on every view) or by a "
                  "distance rule (the farthest removable groups removed, as many as the network removes on each view). Pooled "
                  "per tier, the same statistic as the gate. constant_seedS averages the network's keep probabilities over the "
                  "held-out cap views (reported only).", "",
                  "| tier | arm | pooled ratio vs full | CI lower | CI upper |", "|---|---|---:|---:|---:|"]
        for unit, u in units.items():
            for a, v in u["ablations"].items():
                lines.append(f"| {unit} | {a} | {_f(v['median'])} | {_f(v['ci_lower'])} | {_f(v['ci_upper'])} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). {ctx.p['queries']} queries per view, target seed "
                  f"{CFG['target_seed']}, order seed {CFG['order_seed']}; the trees and probabilities are idea 103's.", "",
                  "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | nodes per pass, full | nodes per pass, gameplay (per seed) | line-of-sight "
                  "holes (per arm) | removed triangles (share, per gameplay seed) | worst-seed ratio |",
                  "|---|---|---:|---:|---|---|---|---:|"]
        for m, s in per_mesh.items():
            nodes = ", ".join(f"{s['nodes_skip'][a]:.0f}" for a in s["nodes_skip"])
            holes = ", ".join(f"{a} {s['holes'][a]:.4%}" for a in s["holes"])
            removed = ", ".join(f"{s['removed_share'][a]:.4%}" for a in s["removed_share"] if a.startswith("gameplay"))
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['nodes_full']:.0f} | {nodes} | {holes} | {removed} | "
                         f"{_f(s['worst_seed_ratio'])} |")
        lines += ["", "Degenerate learned arms: none, or the score stage would have ended INCOMPLETE (the guard is checked "
                  "per mesh and seed there).", "",
                  "## What this does not say", "",
                  "- The baseline is the closest-hit walk (owner, round 51: the declared gate is kept). An any-hit walk with "
                  "early exit is the usual engine technique for a line-of-sight query and would be faster for both arms.",
                  "- The skip comes from idea 103's network, trained on the render's primary rays. A blocked segment behind a "
                  "skipped subtree is a hole: the answer changes and is reported, not gated.",
                  "- The targets are seeded points on the mesh, not real gameplay positions; the timing is one CPU thread on "
                  "the laptop, with no GPU involved.",
                  f"- Quick runs use idea 103's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a "
                  "verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        note = DECLARED + ("; " + verdict_line if unearned and result.verdict == "PASS" else "")
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95, config103=F103.CFG,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["idea103_runs"].values())]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds of 512 queries per view.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"]), queries=int(CFG["queries"])),
    # Quick: idea 96's quick pair (29 groups), one seed, 3 timed rounds, 16 queries per view (the quick pair has too few
    # groups for 512 targets). It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"]), queries=int(CFG["quick_queries"])),
)

STAGES = [F103.source_stage(), run103_stage(), tool_stage(), targets_stage(), timing_stage(), score_stage(),
          summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
