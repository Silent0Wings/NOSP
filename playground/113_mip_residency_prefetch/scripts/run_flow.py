"""
Idea 113 - texture mip residency predicted from the camera path: the synchronous mip upload stall per view, learned residency
against the previous-frame feedback residency, at one byte budget. Per size tier, on idea 96's 9 merged meshes, on idea 89's
held-out far cap views. The camera views are idea 96's; the texture patches and the training path are synthetic (split_*,
fixed seeds); only the synchronous upload stall is timed, by idea 113's tool (build-variants/x113).
Plan: .ignore/implementation/plan_mip_residency_prefetch.md. The gate is PROPOSED and waits for the owner (section 2).

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 93's pooled_core (P), idea 56's bootstrap draws
(K, through idea 92), idea 73's CI constants (BAR), idea 92's write_rows, idea 87's renderer check (G), idea 96's mesh inputs
and direction ids.

    source      the pins and idea 96's recorded inputs, check outputs and direction ids
    tool        idea 113's tool at its pin, then --self-check
    data        per mesh: synthetic texture patches, the held-out need masks, the training pairs from the camera path
    train       per mesh and seed: the one-hidden-layer model (numpy, full-batch gradient descent)
    schedule    per mesh and arm: the residency plan of each view, the uploads CSV, the missed shares (reported)
    stall       per mesh: the tool times each arm's missing uploads per view
    score       per tier: the pooled A/A control and the pooled worst-seed median ratio with its joint CI
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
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

import mip_residency_prefetch_core as Q  # noqa: E402  (this idea's gate, residency plans and model)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "mip_residency_prefetch.json").read_text(encoding="utf-8"))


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

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded
BASE, MIPS = int(CFG["base_side"]), int(CFG["mips"])
SIDES = Q.mip_sides(BASE, MIPS)
BYTES_PER_MIP = Q.mip_bytes(BASE, MIPS)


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


def read_tool_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    """The tool's output: '# key=value' header lines (one key per line) and the CSV rows after them."""
    header: Dict[str, str] = {}
    body: List[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            if "=" in line:
                key, _, value = line[1:].strip().partition("=")
                header[key.strip()] = value.strip()
        elif line.strip():
            body.append(line)
    return header, list(csv.DictReader(body))


def header_problems(header: Dict[str, str], *, order_seed: int, warmup: int, repeats: int, allow_battery: bool) -> List[str]:
    problems: List[str] = []
    want = {"order_seed": str(order_seed), "warmup": str(warmup), "repeats": str(repeats),
            "allow_battery": "1" if allow_battery else "0"}
    for key, value in want.items():
        if header.get(key) != value:
            problems.append(f"{key} {header.get(key)!r}, expected {value!r}")
    if not allow_battery:
        for key in ("power_start", "power_end"):
            if header.get(key) != "1":
                problems.append(f"{key} {header.get(key)!r}, expected AC power (1)")
    return problems


def read_poses(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """Positions and forwards of idea 96's poses, one row per view row.
    TODO(main session): the column names of idea 95's poses.csv (costs stage) are not confirmed here. The reader expects
    px,py,pz and fx,fy,fz and stops INCOMPLETE until they are checked against the file."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    try:
        pos = np.asarray([[float(r["px"]), float(r["py"]), float(r["pz"])] for r in rows], np.float64)
        fwd = np.asarray([[float(r["fx"]), float(r["fy"]), float(r["fz"])] for r in rows], np.float64)
    except KeyError as missing:
        raise Incomplete(f"{path.name} has no column {missing}; TODO(main session) confirm idea 95's pose columns") from None
    return pos, fwd


def _rel(ctx: Context, path: Path) -> str:
    return path.relative_to(ctx.root).as_posix()


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode, read: every pinned file checked (idea 96's code and config, its state.json
    and the pinned inputs), then idea 96's inputs, check outputs and direction ids taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        run96 = F96.CFG["source_runs"][ctx.mode]
        pins = {**CFG["pins"], f"{run['root']}/state.json": run["state_sha256"],
                **F96.CFG["pins"], f"{run96['root']}/state.json": run96["state_sha256"]}
        problems = _pin_problems(pins)
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        state_rel = f"{run96['root']}/state.json"
        stages = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "check") if s not in stages]
        if missing:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks its stages {missing}")
        out = {"meshes": stages["inputs"]["outputs"]["meshes"], "order": stages["inputs"]["outputs"]["order"],
               "direction_ids": stages["check"]["outputs"]["direction_ids"]}
        if sorted(out["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 drew {sorted(out['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        print(f"  idea 96's {ctx.mode} run: {len(out['order'])} meshes")
        return out
    return Stage("source", guarded(fn), "the pins and idea 96's recorded inputs and direction ids, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/113_mip_residency_prefetch/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/mip_residency_prefetch.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "idea 113's tool at its pin, then its --self-check")


def data_stage() -> Stage:
    """Per mesh: the synthetic texture patches (fixed seed per mesh), the need masks of idea 96's held-out views, and the
    training pairs from the synthetic camera path. Written to data.npz for the later stages."""
    def fn(ctx: Context):
        out: Dict[str, str] = {}
        for index, mesh in enumerate(ctx.out["order"]):
            info = ctx.out["meshes"][mesh]
            rig = np.asarray(info["rig_centre"], np.float64)
            # TODO(main session): confirm that the shell radius is the largest of idea 96's distances.
            radius = float(max(info["distances"]))
            lo_share, hi_share = CFG["patch_size_range"]
            tex = Q.split_textures(int(CFG["texture_seed"]) + index, int(CFG["textures"]), rig - radius, rig + radius,
                                   [lo_share * radius, hi_share * radius])
            pose_path = Path(info["poses"])
            pose_path = pose_path if pose_path.is_absolute() else fc.REPO / pose_path
            pos_all, fwd_all = read_poses(pose_path)
            views = [int(v) for v in info["cap_far_rows"]]
            pos, fwd = pos_all[views], fwd_all[views]
            wanted = Q.wanted_mips(pos, fwd, tex["centres"], tex["sizes"], float(info["fovy"]), int(CFG["height"]), BASE, MIPS)
            need = Q.need_masks(wanted, MIPS)
            pos_t, fwd_t = Q.split_camera_path(int(CFG["path_seed"]), int(CFG["train_views"]), rig, radius)
            wanted_t = Q.wanted_mips(pos_t, fwd_t, tex["centres"], tex["sizes"], float(info["fovy"]), int(CFG["height"]),
                                     BASE, MIPS)
            train_x, train_y = Q.training_pairs(pos_t, fwd_t, Q.need_masks(wanted_t, MIPS), rig, radius)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "data.npz"
            np.savez_compressed(path, need=need, views=np.asarray(views, np.int64),
                                direction_index=np.asarray([ctx.out["direction_ids"].index(d) for d in info["direction_id"]],
                                                           np.int64),
                                pos=pos, fwd=fwd, rig=rig, radius=np.float64(radius), train_x=train_x, train_y=train_y)
            out[mesh] = _rel(ctx, path)
            print(f"  {mesh}: {len(views)} held-out views, {int(need.sum())} needed mips, {train_x.shape[0]} training pairs")
        return {"data": out}
    return Stage("data", guarded(fn), "per mesh: synthetic textures, the held-out need masks, the training pairs from the path")


def train_stage() -> Stage:
    def fn(ctx: Context):
        out: Dict[str, Dict[str, Any]] = {}
        for mesh in ctx.out["order"]:
            with np.load(ctx.root / ctx.out["data"][mesh]) as z:
                x, y = z["train_x"], z["train_y"]
            out[mesh] = {}
            for seed in ctx.p["seeds"]:
                model, losses = Q.train_model(x, y, int(seed), int(CFG["hidden"]), int(CFG["epochs"]), float(CFG["lr"]))
                path = ctx.stage_dir / mesh / f"model_seed{int(seed)}.npz"
                np.savez_compressed(path, **model, losses=np.asarray(losses, np.float64))
                out[mesh][str(int(seed))] = {"path": _rel(ctx, path), "loss_first": losses[0], "loss_last": losses[-1]}
                print(f"  {mesh} seed {int(seed)}: loss {losses[0]:.3f} -> {losses[-1]:.3f}")
        return {"models": out}
    return Stage("train", guarded(fn), "per mesh and seed: the one-hidden-layer model, numpy, full-batch gradient descent")


def schedule_stage() -> Stage:
    """Per mesh and arm, each held-out view's residency plan (the baseline from the previous view's needs, the learned arms
    from the model's scores at the previous pose), the missing uploads, and the missed shares (reported, never gated)."""
    def fn(ctx: Context):
        budget = float(CFG["budget_share"]) * float(CFG["textures"]) * float(BYTES_PER_MIP.sum())
        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            with np.load(ctx.root / ctx.out["data"][mesh]) as z:
                need, views = z["need"], z["views"]
                pos, fwd, rig, radius = z["pos"], z["fwd"], z["rig"], float(z["radius"])
            n_views, n_tex, n_mip = need.shape
            scores: Dict[str, np.ndarray] = {"baseline": np.zeros(need.shape, np.float64)}
            scores["baseline"][1:] = need[:-1].astype(np.float64)
            features = Q.pose_features(pos[:-1], fwd[:-1], rig, radius)
            for seed in ctx.p["seeds"]:
                with np.load(ctx.root / ctx.out["models"][mesh][str(int(seed))]["path"]) as z:
                    model = {k: z[k] for k in ("w1", "b1", "w2", "b2")}
                probs = Q.predict(model, features)
                learned = np.zeros(need.shape, np.float64)
                learned[1:] = probs.reshape(n_views - 1, n_tex, n_mip)
                scores[f"learned_seed{int(seed)}"] = learned
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            stats: Dict[str, Any] = {}
            uploads_paths: Dict[str, str] = {}
            for arm, score in scores.items():
                rows: List[Tuple[int, int, int, int]] = []
                needed = missed = 0
                prefetch = 0.0
                prev_resident = np.zeros((n_tex, n_mip), bool)
                for v in range(n_views):
                    resident = Q.plan_residency(score[v], BYTES_PER_MIP, budget)
                    miss = Q.missing_uploads(need[v], resident)
                    needed += int(need[v].sum())
                    missed += int(miss.sum())
                    prefetch += float(((resident & ~prev_resident) * BYTES_PER_MIP[None, :]).sum())
                    prev_resident = resident
                    for t, m in zip(*np.nonzero(miss)):
                        rows.append((int(views[v]), int(t), int(m), int(SIDES[m])))
                path = folder / f"uploads_{arm}.csv"
                with open(path, "w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(["view", "tex", "mip", "side"])
                    writer.writerows(rows)
                uploads_paths[arm] = _rel(ctx, path)
                stats[arm] = {"needed": needed, "missed": missed,
                              "missed_share": (missed / needed) if needed else 0.0,
                              "uploads": len(rows), "prefetch_bytes_per_view": prefetch / max(n_views, 1)}
            out[mesh] = {"uploads": uploads_paths, "stats": stats}
            first = f"learned_seed{int(ctx.p['seeds'][0])}"
            print(f"  {mesh}: missed share baseline {_f(stats['baseline']['missed_share'])}, {first} "
                  f"{_f(stats[first]['missed_share'])}")
        return {"schedule": out, "budget_bytes": budget}
    return Stage("schedule", guarded(fn), "per mesh and arm: residency plans per view, uploads CSV, missed shares (reported)")


def stall_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            views = [int(v) for v in ctx.out["meshes"][mesh]["cap_far_rows"]]
            rows_file = F92.write_rows(folder / "view_rows.txt", views)
            uploads = ctx.out["schedule"][mesh]["uploads"]
            arms = ["--arm", f"baseline={ctx.root / uploads['baseline']}",
                    "--arm", f"baseline_b={ctx.root / uploads['baseline']}"]
            for seed in seeds:
                arms += ["--arm", f"learned_seed{seed}={ctx.root / uploads[f'learned_seed{seed}']}"]
            prefix = folder / "run"
            args = [TOOL, "--view-rows", str(rows_file), "--textures", str(int(CFG["textures"])), "--mips", str(MIPS),
                    "--base-side", str(BASE), "--width", str(int(CFG["width"])), "--height", str(int(CFG["height"])),
                    "--warmup", str(int(CFG["warmup"])), "--repeats", str(int(ctx.p["repeats"])),
                    "--order-seed", str(int(CFG["order_seed"])), "--out", str(prefix), *arms]
            if CFG["allow_battery"]:
                args.append("--allow-battery")
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
            stall_path = Path(f"{prefix}_stall.csv")
            if not stall_path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {stall_path.name} (exit {proc.returncode})")
            header, rows = read_tool_csv(stall_path)
            problem = G.renderer_problem(header, CFG["renderer_required"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
            problems = header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                       repeats=int(ctx.p["repeats"]), allow_battery=bool(CFG["allow_battery"]))
            if problems:
                raise fc.StepFailed(f"{mesh}: stall.csv header: " + "; ".join(problems))
            names = ["baseline", "baseline_b", *[f"learned_seed{s}" for s in seeds]]
            seen = {(int(r["view"]), r["arm"]) for r in rows}
            if len(rows) != len(views) * len(names) or seen != {(v, a) for v in views for a in names}:
                raise fc.StepFailed(f"{mesh}: stall.csv does not hold one row per (view, arm)")
            out[mesh] = {"stall": _rel(ctx, stall_path), "dir": _rel(ctx, folder)}
            print(f"  {mesh}: stall timed on {len(views)} views, {len(names)} arms")
        return {"stall": out}
    return Stage("stall", guarded(fn), "per mesh: the tool times each arm's missing uploads per view, header and rows checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        names = ["baseline", "baseline_b", *[f"learned_seed{s}" for s in seeds]]
        learned = [f"learned_seed{s}" for s in seeds]
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        headers: Dict[str, Dict[str, str]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            views = [int(v) for v in info["cap_far_rows"]]
            dir_index = np.asarray(
                [ctx.out["direction_ids"].index(d) for d in info["direction_id"]], np.int64)
            header, rows = read_tool_csv(ctx.root / ctx.out["stall"][mesh]["stall"])
            headers[mesh] = header
            per_arm: Dict[str, Dict[int, float]] = {a: {} for a in names}
            for r in rows:
                per_arm[r["arm"]][int(r["view"])] = float(r["stall_ns_median"])
            sums[mesh] = {}
            for a in names:
                vals = np.asarray([per_arm[a][v] for v in views], np.float64)
                sums[mesh][a] = Q.direction_sums(vals, dir_index, len(ids))
            stats = ctx.out["schedule"][mesh]["stats"]
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"],
                              "missed_share": {a: stats[a]["missed_share"] for a in names},
                              "prefetch_bytes_per_view": {a: stats[a]["prefetch_bytes_per_view"] for a in names},
                              "stall_ns_mean": {a: float(np.mean(list(per_arm[a].values()))) for a in names}}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL
        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        problems: List[str] = []
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            # The A/A control: the baseline timed twice, the same statistic on both sides.
            control = P.pooled_control({m: sums[m]["baseline_b"] for m in meshes}, {m: sums[m]["baseline"] for m in meshes},
                                       draws, level, limit, half)
            gate = P.pooled_median_ci({m: [sums[m][a] for a in learned] for m in meshes},
                                      {m: sums[m]["baseline"] for m in meshes}, draws, level)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate,
                           "missed_share_mean": {a: float(np.mean([per_mesh[m]["missed_share"][a] for m in meshes]))
                                                 for a in names}}
            ctx.metrics[f"median_ratio_vs_baseline_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_baseline_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled learned / baseline stall {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        for mesh in order:
            renderer = G.renderer_problem(headers[mesh], CFG["renderer_required"])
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
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the pooled worst-seed median and its joint CI")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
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
                 "| tier | meshes | learned / baseline stall (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Order seed {CFG['order_seed']}, "
                  f"{ctx.p['repeats']} timed rounds.", "", "## Per tier, reported with the gate", "",
                  "| tier | missed share baseline | missed share learned (mean over seeds) | budget bytes |",
                  "|---|---:|---:|---:|"]
        for unit, u in units.items():
            ms = u["missed_share_mean"]
            learned_mean = float(np.mean([ms[k] for k in ms if k.startswith("learned_seed")]))
            lines.append(f"| {unit} | {_f(ms['baseline'])} | {_f(learned_mean)} | {float(ctx.out['budget_bytes']):.0f} |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | stall ns per view (mean, baseline) | prefetch bytes per view (baseline) | "
                  "missed share baseline |", "|---|---|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['stall_ns_mean']['baseline']:.1f} | "
                         f"{s['prefetch_bytes_per_view']['baseline']:.0f} | {_f(s['missed_share']['baseline'])} |")
        lines += ["", "## What this does not say", "",
                  "- The gate counts synchronous uploads only; prefetch uploads are asynchronous in a real engine and are "
                  "reported as bytes, not timed.",
                  "- The textures are synthetic and the visibility test is a centre test; one needed mip per texture.",
                  "- The learned arm sees pose v-1 and the baseline sees need v-1; neither extrapolates the camera.",
                  "- Upload timing is hot (one pool, no disk, no decode): a floor on a real stall, not a frame time.",
                  "- Image quality and missed texels are reported only.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of the pinned files are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values())]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), data_stage(), train_stage(), schedule_stage(), stall_stage(), score_stage(),
          summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
