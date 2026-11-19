"""
Idea 97 - the per-view pick cost: idea 96's GPU gain with the CPU work of the pick counted. Per size tier, on idea 96's 9
merged meshes, (CPU time per view to find the entry from the camera pose and bind its kept mesh + the network kept mesh's
GPU draw time) against the full mesh's GPU draw time. The GPU draw times are idea 96's pinned rows; only the pick is timed,
by idea 97's tool (build-variants/x97, a copy of idea 92's with the GPU timer query replaced by a CPU timing).
Plan: .ignore/implementation/plan_occlusion_pick_cost.md.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 87's gpu_core (G: tool arguments, CSV reader,
header and row checks, series), idea 93's mesh_sums and pooled_core (P), idea 56's bootstrap draws (K), idea 73's CI
constants (BAR), idea 95's configs/size_tiers.json (the bucket geometry and image size, as idea 96 drew).

    source      the pins (idea 96's code, config, state.json and draw CSVs) and idea 96's recorded outputs
    tool        idea 97's tool at its pin, then --self-check
    pick        per mesh, cheapest first: the tool with --picks 512 on the views idea 96 drew; header and rows checked
    score       per tier: the pooled A/A control of the composite and the pooled worst-seed median with its joint CI
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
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

import pick_core as Q  # noqa: E402  (this idea's gate and composite sums)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "pick_cost.json").read_text(encoding="utf-8"))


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
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json, as idea 96 drew with it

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


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode, read: every pinned file checked (idea 96's code and config, its state.json
    and draw CSVs, the merged meshes and poses the tool reads, and idea 96's own pins, which cover idea 95's run and
    masks), then idea 96's inputs, check and draw outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root']}/state.json"
        run96 = F96.CFG["source_runs"][ctx.mode]
        pins = {**CFG["pins"], state_rel: run["state_sha256"], **run["draw_pins"], **run["input_pins"], **F96.CFG["pins"],
                f"{run96['root']}/state.json": run96["state_sha256"], **run96["mask_pins"]}
        problems = _pin_problems(pins)
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        stages = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("source", "inputs", "check", "draw") if s not in stages]
        if missing:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks its stages {missing}")
        out = {"merged": stages["source"]["outputs"]["merged"], "meshes": stages["inputs"]["outputs"]["meshes"],
               "order": stages["inputs"]["outputs"]["order"], "direction_ids": stages["check"]["outputs"]["direction_ids"],
               "hole_shares": stages["check"]["outputs"]["hole_shares"], "drawn": stages["draw"]["outputs"]["drawn"]}
        if sorted(out["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 drew {sorted(out['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        print(f"  idea 96's {ctx.mode} run: {len(out['order'])} meshes drawn, {len(run['draw_pins'])} draw files pinned")
        return out
    return Stage("source", guarded(fn), "the pins and idea 96's recorded outputs (inputs, check, draw), read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/97_occlusion_pick_cost/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/pick_cost.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "idea 97's tool at its pin, then its --self-check")


def pick_mesh(ctx: Context, mesh: str, info: Dict[str, Any], folder: Path) -> Dict[str, Any]:
    """One run of the tool on one mesh, on the views idea 96 drew, with idea 96's arms; header and rows checked."""
    folder.mkdir(parents=True, exist_ok=True)
    rows_file = F92.write_rows(folder / "view_rows.txt", info["cap_far_rows"])
    prefix = folder / "run"
    arms: List[str] = ["--arm", "backface=backface"]
    for s in ctx.p["seeds"]:
        arms += ["--arm", f"net_seed{int(s)}=net:{info['masks'][str(s)]}"]
    args = [TOOL, *info["mesh_args"],
            *G.tool_arguments(rig_centre=info["rig_centre"], distances=info["distances"],
                              directions=CFG95["directions"], max_group=CFG95["max_group"], margin=CFG95["margin"],
                              poses=info["poses"], view_rows=rows_file, out=prefix, width=CFG95["width"],
                              height=CFG95["height"], fovy=info["fovy"], warmup=int(CFG["warmup"]),
                              repeats=ctx.p["repeats"], order_seed=int(CFG["order_seed"]), arms=arms),
            "--picks", str(int(CFG["picks"]))]
    proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
    if proc.returncode == 3:
        raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
    pick_path, upload_path = Path(f"{prefix}_pick.csv"), Path(f"{prefix}_upload.csv")
    if not (pick_path.is_file() and upload_path.is_file()):
        raise fc.StepFailed(f"{mesh}: the tool wrote no {pick_path.name} or no {upload_path.name} (exit {proc.returncode})")
    header, rows = G.read_draw_csv(pick_path)
    problem = G.renderer_problem(header, CFG["renderer_required"])
    if problem:
        raise Incomplete(f"{mesh}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
    problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                 repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
    if header.get("picks") != str(int(CFG["picks"])):
        problems.append(f"picks {header.get('picks')!r}, expected {CFG['picks']}")
    if problems:
        raise fc.StepFailed(f"{mesh}: pick.csv header: " + "; ".join(problems))
    G.check_rows(rows, info["cap_far_rows"], G.arm_names(ctx.p["seeds"]))
    return {"dir": folder.relative_to(ctx.root).as_posix(), "pick": pick_path.relative_to(ctx.root).as_posix(),
            "upload": upload_path.relative_to(ctx.root).as_posix(), "header": dict(header)}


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
    return Stage("pick", guarded(fn), "per mesh, cheapest first: the tool with --picks 512 on idea 96's views, header and "
                                      "rows checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        arms = G.arm_names(seeds)
        nets = [G.net_arm(s) for s in seeds]
        problems: List[str] = []
        gpu: Dict[str, Dict[str, np.ndarray]] = {}
        both: Dict[str, Dict[str, np.ndarray]] = {}
        picks: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            views, directions = info["cap_far_rows"], np.asarray(info["direction_id"], np.int64)
            _, draw_rows = G.read_draw_csv(source_root(ctx) / ctx.out["drawn"][mesh]["draw"])
            _, pick_rows = G.read_draw_csv(ctx.root / ctx.out["picked"][mesh]["pick"])
            # Idea 92's tool and this one keep every uploaded slot resident and never check for GPU out-of-memory (idea
            # 95's audit S1); the limit keeps the resident set as idea 96 drew it. Resident bytes: the last upload of each (entry, arm) slot.
            with open(ctx.root / ctx.out["picked"][mesh]["upload"], encoding="utf-8", newline="") as f:
                slots = {(r["entry"], r["arm"]): int(r["kept_triangles"]) for r in csv.DictReader(f)}
            vram_gb = sum(slots.values()) * float(CFG["bytes_per_triangle"]) / 1e9
            if vram_gb > float(CFG["vram_limit_gb"]):
                problems.append(f"{mesh}: {vram_gb:.2f} GB of kept meshes resident, above {CFG['vram_limit_gb']} GB")
            # The composite rests on the pick rows describing the views and entries idea 96 drew (audit S1).
            drawn_at = {(int(r["view"]), r["arm"]): (int(r["entry"]), int(r["kept_triangles"])) for r in draw_rows}
            picked_at = {(int(r["view"]), r["arm"]): (int(r["entry"]), int(r["kept_triangles"])) for r in pick_rows}
            if drawn_at != picked_at:
                differ = sorted(k for k in set(drawn_at) | set(picked_at) if drawn_at.get(k) != picked_at.get(k))
                raise fc.StepFailed(f"{mesh}: the pick rows differ from idea 96's draw rows in (view, arm) entry or kept "
                                    f"triangles at {differ[:5]} ({len(differ)} in all)")
            gpu[mesh] = F93.mesh_sums(draw_rows, views, directions, ids, seeds)
            pick = F93.mesh_sums(pick_rows, views, directions, ids, seeds)
            picks[mesh] = pick
            both[mesh] = Q.composite(gpu[mesh], pick, arms)
            pick_net = float(np.mean([G.series(pick_rows, a, views).mean() for a in nets]))
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"], "resident_gb": vram_gb,
                              "pick_ns_mean_net": pick_net,
                              "gpu_ns_mean_net": float(np.mean([G.series(draw_rows, a, views).mean() for a in nets])),
                              "gpu_ns_mean_full": float(G.series(draw_rows, "full", views).mean()),
                              "worst_seed_ratio": max(float(both[mesh][a].sum() / gpu[mesh]["full"].sum())
                                                      for a in nets)}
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
            # The composite A/A: the two full uploads, each with its own pick time (round 49 item 5).
            control = P.pooled_control({m: both[m]["full_b"] for m in meshes}, {m: both[m]["full"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(both, nets, gpu, "full", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate,
                           "reported": {"gpu_net_vs_full": pooled(gpu, nets, gpu, "full", meshes),
                                        "backface_vs_full": pooled(both, ["backface"], gpu, "full", meshes),
                                        "net_vs_backface": pooled(both, nets, both, "backface", meshes),
                                        "pick_share_of_full": pooled(picks, nets, gpu, "full", meshes),
                                        "pick_aa": P.pooled_control({m: picks[m]["full_b"] for m in meshes},
                                                                    {m: picks[m]["full"] for m in meshes}, draws, level,
                                                                    limit, half)}}
            ctx.metrics[f"median_ratio_vs_full_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_full_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled (pick + net GPU) / full GPU {_f(gate['median'])} (CI upper "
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
        out = {"units": units, "per_mesh": per_mesh, "hole_shares": ctx.out["hole_shares"]}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier or another GPU says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control of the composite, the pooled worst-seed median "
                                       "and its joint CI; reported figures")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh, shares = scores["units"], scores["per_mesh"], scores["hole_shares"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_full": u["gate"]["median"], "ci_upper_vs_full": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | (pick + net GPU) / full GPU (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). {CFG['picks']} picks per sample, order "
                  f"seed {CFG['order_seed']}; GPU rows: idea 96's.", "", "## Per tier, reported with the gate", "",
                  "| tier | net GPU / full GPU (no pick) | (pick + back-face GPU) / full GPU | (pick + net) / (pick + "
                  "back-face) | pick / full GPU | pick-only A/A | pick-only A/A half-width |", "|---|---:|---:|---:|---:|---:|---:|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {_f(r['gpu_net_vs_full']['median'])} | {_f(r['backface_vs_full']['median'])} | "
                         f"{_f(r['net_vs_backface']['median'])} | {_f(r['pick_share_of_full']['median'])} | "
                         f"{_f(r['pick_aa']['median'])} | {100.0 * r['pick_aa']['half_width']:.3f} % |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | pick ns per view (net, mean) | net GPU ns per draw (mean) | full GPU ns per "
                  "draw (mean) | worst-seed ratio | idea 89's worst hole share |", "|---|---|---:|---:|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['pick_ns_mean_net']:.1f} | "
                         f"{s['gpu_ns_mean_net']:.1f} | {s['gpu_ns_mean_full']:.1f} | {_f(s['worst_seed_ratio'])} | "
                         f"{_f(shares.get(m))} |")
        lines += ["", "## What this does not say", "",
                  "- The pick and the draw are added, as if the CPU and the GPU never overlapped; a real frame overlaps them.",
                  "- The full mesh pays no pick in the gate's denominator, though binding it costs something too.",
                  "- The pick is timed hot: one view 512 times back to back, the bucket in cache, the branch predictor "
                  "trained, the vertex array bound and unbound with no other GL state between, every mesh uploaded once. "
                  "It is a floor on a real frame's pick, not a ceiling (audit S2); the NVIDIA driver's threaded "
                  "optimisation setting, not recorded, can make a bind an enqueue.",
                  "- One draw per frame per mesh; a pick per frame. The GPU rows are idea 96's (one laptop, RTX 3080 Laptop).",
                  "- Holes are reported as raw data, not a caveat (owner round 45).",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are "
                  "never a verdict.", ""]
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
                                           *(k for r in CFG["source_runs"].values() for k in r["draw_pins"]),
                                           *(k for r in CFG["source_runs"].values() for k in r["input_pins"])]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds of 512 picks.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG95["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG95["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), pick_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
