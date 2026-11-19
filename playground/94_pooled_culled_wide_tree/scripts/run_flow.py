"""
Idea 94 - idea 91's BVH8_CPU question decided by one pooled statistic: the traversal time of a tinybvh BVH8_CPU over the
kept mesh of idea 89's network arm against one BVH8_CPU over the full mesh, on idea 89's far cap views. Plan:
.ignore/implementation/plan_pooled_culled_wide_tree.md. Idea 91's flow (pinned, loaded by path) does the pins, inputs and
time stages with this idea's config (order seed 20261124: fresh timing); idea 93's pooled_core (pinned, by path) gives
the statistic; this idea adds no build.

    pins       sha256 of idea 91's flow, core and config, idea 93's core and everything idea 91 pins (configs/pooled_wide.json)
    tool       idea 91's tool is on disk and matches its pin (no rebuild), then its --self-check
    inputs     idea 91's stage: idea 89's full verdict, state and scores; the 35 gated meshes; masks, far cap views, holes
    check      before the timing: every mesh shares one direction set (the joint bootstrap)
    time       idea 91's stage: per mesh, cheapest first, the tool; header, rows and full8's correctness check (round 33)
    score      per mesh: per-direction sums of each arm; the pooled A/A control (INCOMPLETE when it fails); the pooled
               median of the worst-seed net8 / full8 ratio with its joint whole-direction CI; reported figures
    summary    the gate (GateSpec, one row) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import wide_pooled_core as W  # noqa: E402  (this idea's gate)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "pooled_wide.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str):
    """Another idea's file under a private name. A pin mismatch is not an import error (--list and --describe-gate still
    work): the pins stage, which runs first, ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


F91 = _load("idea91_flow", CFG["idea91_flow"])
F91.CFG = CFG  # idea 91's stages read this idea's recipe (order seed, pins) at call time
P = _load("idea93_pooled_core", CFG["idea93_pooled_core"])
C, G, K, BAR = F91.C, F91.G, F91.K, F91.BAR
TOOL = fc.REPO / CFG["tool"]

GATE = W.GATE
DECLARED = W.DECLARED
GATE_SPEC = W.GATE_SPEC


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


# -- stages ---------------------------------------------------------------------------------------------------------

def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not on disk; build idea 91's tool (playground/91_culled_buckets_wide_tree/"
                             "cpp/build_tool.bat) and check that it still matches its pin")
        digest = hashlib.sha256(TOOL.read_bytes()).hexdigest()
        if digest != CFG["pins"][CFG["tool"]]:
            raise Incomplete(f"{CFG['tool']}: sha256 {digest} is not idea 91's recorded tool; this idea times that tool")
        fc.run([TOOL, "--self-check"], log=ctx.stage_dir / "self_check.log")
        return {"tool": CFG["tool"], "self_check_log": (ctx.stage_dir / "self_check.log").relative_to(ctx.root).as_posix()}
    return Stage("tool", F91.guarded(fn), "idea 91's tool on disk at its pin, then its --self-check (no rebuild)")


def check_stage() -> Stage:
    def fn(ctx: Context):
        order = list(ctx.out["order"])
        if ctx.mode == "full" and len(order) < W.UNITS_EXPECTED:
            raise Incomplete(f"{len(order)} meshes selected, fewer than the gate's {W.UNITS_EXPECTED}; INCOMPLETE")
        ids = np.unique(np.asarray(ctx.out["meshes"][order[0]]["direction_id"], np.int64))
        differ = [m for m in order
                  if not np.array_equal(np.unique(np.asarray(ctx.out["meshes"][m]["direction_id"], np.int64)), ids)]
        if differ:
            raise Incomplete(f"the joint bootstrap needs one shared direction set; these meshes differ from {order[0]}'s: "
                             + ", ".join(differ))
        if ids.size != int(CFG["shared_directions"]):
            raise Incomplete(f"the meshes share {ids.size} cap directions, not the plan's {CFG['shared_directions']}")
        print(f"  {len(order)} meshes share {ids.size} directions")
        return {"direction_ids": [int(v) for v in ids]}
    return Stage("check", F91.guarded(fn), "before the timing: at least 35 meshes in full mode, one shared direction set")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        arms = ["full8", "full8_b", "back8"] + [C.net_arm(s) for s in seeds]
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        holes: Dict[str, float] = {}
        for mesh in order:
            info, measured = ctx.out["meshes"][mesh], ctx.out["measured"][mesh]
            rows = C.read_time_csv(ctx.root / measured["time"])
            directions = np.asarray(info["direction_id"], np.int64)
            views = info["cap_far_rows"]
            sums[mesh] = {a: P.direction_sums(G.series(rows, a, views), directions, ids) for a in arms}
            per_mesh[mesh] = F91.score_mesh(mesh, rows, views, directions, seeds,
                                            float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"]))
            holes[mesh] = float(C.worst_hole_share(info["holes"], seeds))
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(num_arms: List[str], den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [sums[m][a] for a in num_arms] for m in meshes},
                                      {m: sums[m][den_arm] for m in meshes}, draws, level)

        nets = [C.net_arm(s) for s in seeds]
        control = P.pooled_control({m: sums[m]["full8_b"] for m in order}, {m: sums[m]["full8"] for m in order}, draws,
                                   level, float(CFG["aa_ratio_max"]), float(CFG["aa_half_width_max"]))
        gate = pooled(nets, "full8", order)
        if ctx.mode == "full" and int(gate["meshes"]) < W.UNITS_EXPECTED:
            raise Incomplete(f"{gate['meshes']} meshes scored, fewer than the gate's {W.UNITS_EXPECTED}; INCOMPLETE")
        over = sorted(m for m in order if not holes[m] <= float(CFG["hole_limit"]))
        kept = [m for m in order if m not in over]
        reported = {"back8_vs_full8": pooled(["back8"], "full8", order), "net8_vs_back8": pooled(nets, "back8", order),
                    "net8_vs_full8_without_holes": pooled(nets, "full8", kept) if kept else None}
        out = {"control": control, "gate": gate, "reported": reported, "holes": holes, "hole_meshes": over,
               "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        ctx.metrics["median_ratio_vs_full8"] = round(float(gate["median"]), 9)
        ctx.metrics["ci_upper_vs_full8"] = round(float(gate["ci_upper"]), 9)
        ctx.metrics["aa_pooled_ratio"] = round(float(control["median"]), 9)
        ctx.metrics["aa_pooled_half_width"] = round(float(control["half_width"]), 9)
        print(f"  pooled net8/full8 {_f(gate['median'])} (CI upper {_f(gate['ci_upper'])}), "
              f"pooled A/A {_f(control['median'])} half-width {100.0 * control['half_width']:.3f} %")
        # Every figure above is kept either way; a failing pooled control says nothing about the arms and blocks.
        if control["fails"]:
            raise Incomplete(f"pooled A/A control failed (BLOCKED): median {_f(control['median'])}, half-width "
                             f"{100.0 * control['half_width']:.3f} % (limits {100.0 * CFG['aa_ratio_max']:.2f} % from 1, "
                             f"{100.0 * CFG['aa_half_width_max']:.2f} %)")
        return {"scores": str(path)}
    return Stage("score", F91.guarded(fn),
                 "per-direction sums, the pooled A/A control, the pooled worst-seed median and its joint CI")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        gate, control, rep = scores["gate"], scores["control"], scores["reported"]
        if not (np.isfinite(gate["median"]) and np.isfinite(gate["ci_upper"])):
            raise fc.StepFailed("the pooled statistic is not finite; no verdict is read from it")
        row = {"unit": W.POOLED_UNIT, "median_ratio_vs_full8": gate["median"], "ci_upper_vs_full8": gate["ci_upper"]}
        result = GATE_SPEC.evaluate([row], expected=1)
        order = list(ctx.out["order"])
        over = set(scores["hole_meshes"])
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict} ({result.detail}).", "",
                 "| pooled statistic over the meshes | median | CI lower | CI upper | half-width |",
                 "|---|---:|---:|---:|---:|",
                 f"| net8 / full8, worst seed per mesh (gated) | {_f(gate['median'])} | {_f(gate['ci_lower'])} | "
                 f"{_f(gate['ci_upper'])} | {100.0 * gate['half_width']:.3f} % |",
                 f"| A/A full8_b / full8 (control) | {_f(control['median'])} | {_f(control['ci_lower'])} | "
                 f"{_f(control['ci_upper'])} | {100.0 * control['half_width']:.3f} % |"]
        for key, label in (("back8_vs_full8", "back8 / full8 (reported)"),
                           ("net8_vs_back8", "net8 / back8, worst seed (reported)"),
                           ("net8_vs_full8_without_holes", f"net8 / full8 without the {len(over)} hole meshes (reported)")):
            r = rep.get(key)
            if r:
                lines.append(f"| {label} | {_f(r['median'])} | {_f(r['ci_lower'])} | {_f(r['ci_upper'])} | "
                             f"{100.0 * r['half_width']:.3f} % |")
        lines += ["", f"{gate['meshes']} meshes; CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly "
                  f"across the meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). {CFG['rays']} x {CFG['rays']} rays, "
                  f"order seed {CFG['order_seed']}.", "",
                  "## Per mesh (reported, never gated)", "",
                  "| mesh | triangles | net8/full8 (worst seed) | CI upper | A/A ratio | A/A half-width | back8/full8 | hole share (worst seed) |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for m in order:
            s = scores["per_mesh"][m]
            lines.append(f"| {m} | {ctx.out['meshes'][m]['triangles']} | {_f(s['gate']['ratio_vs_full8'])} | "
                         f"{_f(s['gate']['ci_upper_vs_full8'])} | {_f(s['control']['ratio'])} | "
                         f"{100.0 * s['control']['half_width']:.3f} % | {_f(s['back8_vs_full8']['ratio'])} | "
                         f"{_f(scores['holes'][m])} |")
        below = sum(1 for m in order if scores["per_mesh"][m]["gate"]["ratio_vs_full8"] < 1.0)
        lines += ["", f"Meshes with a worst-seed ratio below 1: {below} of {len(order)}.", "",
                  "## What this does not say", "",
                  "- A pooled median says the typical mesh traces faster; it does not say every mesh does.",
                  f"- Idea 89's hole limit (10 %) is not gated here; {len(over)} meshes are over it: "
                  + (", ".join(sorted(over)) or "none") + ". A claim built on this idea names them.",
                  "- Idea 91's reported median was seen before this gate: a confirmation on fresh timing, not a blind test.",
                  "- As idea 91: one laptop, one thread, AVX2; kept meshes are built per ball offline, tree switching is not timed.",
                  f"- Quick runs time the cheapest gated mesh with one seed and {CFG['quick_repeats']} timed rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", F91.guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one pooled row)")


PARAMS = Params(
    common=dict(config=CFG, warmup=int(CFG["warmup"]), first_only=False),
    # Full: idea 89's 35 gated meshes, all three seeds, 50 timed rounds.
    full=dict(repeats=int(CFG["repeats"]), seeds=list(CFG["seeds"]), expected_units=int(CFG["expected_units"])),
    # Quick: the cheapest gated mesh, one seed, 5 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(repeats=int(CFG["quick_repeats"]), seeds=list(CFG["quick_seeds"]), first_only=True, expected_units=1),
)

PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=PARAMS,
    stages=[F91.pins_stage(), tool_stage(), F91.inputs_stage(), check_stage(), F91.time_stage(), score_stage(),
            summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
