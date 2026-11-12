"""
Idea 93 - idea 92's GPU draw question decided by one pooled statistic: the kept mesh of idea 89's network arm against the
kept mesh of its exact back-face arm, N = 512 draws per GL_TIME_ELAPSED query on the RTX 3080, on idea 89's far cap views.
Plan: .ignore/implementation/plan_pooled_gpu_draw.md. Idea 92's flow (pinned, loaded by path) does the pins, inputs and
draw stages with this idea's config (order seed 20261123: fresh timing); this idea adds no build and its own scoring.

    pins       sha256 of idea 92's flow and core, idea 92's tool and everything idea 92 pins (configs/pooled.json)
    tool       idea 92's tool is on disk and matches its pin (no rebuild: a rebuild changes it), then its --self-check
    inputs     idea 92's stage: idea 89's full verdict and state, the 35 gated meshes not demoted, masks, far cap views
    check      before the draw: every mesh shares one direction set (the joint bootstrap), idea 89's hole meshes are read
    draw       idea 92's stage: per mesh, cheapest first, the tool with --draws 512 on the RTX 3080, header and rows checked
    score      per mesh: per-direction sums of each arm; the pooled A/A control (INCOMPLETE when it fails); the pooled
               median of the worst-seed net / back-face ratio with its joint whole-direction CI; reported figures
    summary    the gate (GateSpec, one row) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import hashlib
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

import pooled_core as P  # noqa: E402  (this idea's pure rules: the gate, the pooled statistic and control)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "pooled.json").read_text(encoding="utf-8"))


def _load_idea92():
    """Idea 92's flow under a private name, its CFG pointed at this idea's config so its stages read this recipe. A pin
    mismatch of the file is not an import error (--list and --describe-gate still work): the pins stage, which runs
    first, ends the run on it."""
    import importlib.util
    path = fc.REPO / CFG["idea92_flow"]
    name = "idea92_flow"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    module = sys.modules[name]
    module.CFG = CFG
    return module


F92 = _load_idea92()
G, K, BAR = F92.G, F92.K, F92.BAR
TOOL = fc.REPO / CFG["tool"]

GATE = P.GATE
DECLARED = P.DECLARED
GATE_SPEC = P.GATE_SPEC


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def source_scores_path() -> Path:
    """Idea 89's scores.json, as its state.json records it (stages.score.outputs.scores)."""
    state = json.loads((fc.REPO / CFG["source_output"] / "state.json").read_text(encoding="utf-8"))
    return Path(state["stages"]["score"]["outputs"]["scores"])


def hole_meshes(scores_path: Path, limit: float, meshes: List[str]) -> List[str]:
    """Those of `meshes` whose worst-view hole share (worst seed), recorded by idea 89, is above `limit`; reported only.
    Idea 89's demoted meshes are not drawn here and are left out."""
    gated = json.loads(scores_path.read_text(encoding="utf-8"))["gated"]
    return sorted(m for m in meshes if m in gated and float(gated[m]["gate"]["worst_view_hole_share"]) > limit)


# -- stages ---------------------------------------------------------------------------------------------------------

def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not on disk; build idea 92's tool (playground/92_gpu_draw_batched/cpp/"
                             "build_tool.bat) and check that it still matches its pin")
        digest = hashlib.sha256(TOOL.read_bytes()).hexdigest()
        if digest != CFG["pins"][CFG["tool"]]:
            raise Incomplete(f"{CFG['tool']}: sha256 {digest} is not idea 92's recorded tool; this idea times that tool")
        fc.run([TOOL, "--self-check"], log=ctx.stage_dir / "self_check.log")
        return {"tool": CFG["tool"], "self_check_log": (ctx.stage_dir / "self_check.log").relative_to(ctx.root).as_posix()}
    return Stage("tool", F92.guarded(fn), "idea 92's tool on disk at its pin, then its --self-check (no rebuild)")


def check_stage() -> Stage:
    def fn(ctx: Context):
        order = list(ctx.out["order"])
        ids = np.unique(np.asarray(ctx.out["meshes"][order[0]]["direction_id"], np.int64))
        differ = [m for m in order
                  if not np.array_equal(np.unique(np.asarray(ctx.out["meshes"][m]["direction_id"], np.int64)), ids)]
        if differ:
            raise Incomplete(f"the joint bootstrap needs one shared direction set; these meshes differ from {order[0]}'s: "
                             + ", ".join(differ))
        try:
            path = source_scores_path()
            holes = hole_meshes(path, float(CFG["hole_limit"]), order)
        except (OSError, KeyError, ValueError) as exc:
            raise Incomplete(f"idea 89's scores (for the reported hole meshes) cannot be read: {exc}") from exc
        print(f"  {len(order)} meshes share {ids.size} directions; {len(holes)} over idea 89's hole limit")
        return {"direction_ids": [int(v) for v in ids], "hole_meshes": holes, "source_scores": str(path)}
    return Stage("check", F92.guarded(fn), "before the draw: one shared direction set, idea 89's hole meshes read")


def mesh_sums(rows: List[Dict[str, Any]], views: List[int], directions: np.ndarray, ids: np.ndarray,
              seeds: List[int]) -> Dict[str, Any]:
    """Per-direction sums of each arm's per-view median ns per draw, over the shared direction ids."""
    arms = ["full", "full_b", "backface"] + [G.net_arm(s) for s in seeds]
    return {arm: P.direction_sums(G.series(rows, arm, views), directions, ids) for arm in arms}


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        if ctx.mode == "full" and len(order) < P.UNITS_EXPECTED:
            raise Incomplete(f"{len(order)} meshes drawn, fewer than the gate's {P.UNITS_EXPECTED}; INCOMPLETE")
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info, draw = ctx.out["meshes"][mesh], ctx.out["drawn"][mesh]
            _, rows = G.read_draw_csv(ctx.root / draw["draw"])
            directions = np.asarray(info["direction_id"], np.int64)
            views = info["cap_far_rows"]
            sums[mesh] = mesh_sums(rows, views, directions, ids, seeds)
            per_mesh[mesh] = F92.score_mesh(mesh, rows, [], views, directions, seeds,
                                            float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"]))
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(num_arms: List[str], den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [sums[m][a] for a in num_arms] for m in meshes},
                                      {m: sums[m][den_arm] for m in meshes}, draws, level)

        nets = [G.net_arm(s) for s in seeds]
        control = P.pooled_control({m: sums[m]["full_b"] for m in order}, {m: sums[m]["full"] for m in order}, draws,
                                   level, float(CFG["aa_ratio_max"]), float(CFG["aa_half_width_max"]))
        gate = pooled(nets, "backface", order)
        holes = list(ctx.out["hole_meshes"])
        kept = [m for m in order if m not in holes]
        reported = {"net_vs_full": pooled(nets, "full", order), "backface_vs_full": pooled(["backface"], "full", order),
                    "net_vs_backface_without_holes": pooled(nets, "backface", kept) if kept else None}
        out = {"control": control, "gate": gate, "reported": reported, "hole_meshes": holes, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        ctx.metrics["median_ratio_vs_backface"] = round(float(gate["median"]), 9)
        ctx.metrics["ci_upper_vs_backface"] = round(float(gate["ci_upper"]), 9)
        ctx.metrics["aa_pooled_ratio"] = round(float(control["median"]), 9)
        ctx.metrics["aa_pooled_half_width"] = round(float(control["half_width"]), 9)
        print(f"  pooled net/back-face {_f(gate['median'])} (CI upper {_f(gate['ci_upper'])}), "
              f"pooled A/A {_f(control['median'])} half-width {100.0 * control['half_width']:.3f} %")
        # Every figure above is kept either way; a failing pooled control says nothing about the arms and blocks.
        if control["fails"]:
            raise Incomplete(f"pooled A/A control failed (BLOCKED): median {_f(control['median'])}, half-width "
                             f"{100.0 * control['half_width']:.3f} % (limits {100.0 * CFG['aa_ratio_max']:.2f} % from 1, "
                             f"{100.0 * CFG['aa_half_width_max']:.2f} %)")
        return {"scores": str(path)}
    return Stage("score", F92.guarded(fn),
                 "per-direction sums, the pooled A/A control, the pooled worst-seed median and its joint CI")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        gate, control, rep = scores["gate"], scores["control"], scores["reported"]
        if not (np.isfinite(gate["median"]) and np.isfinite(gate["ci_upper"])):
            raise fc.StepFailed("the pooled statistic is not finite; no verdict is read from it")
        row = {"unit": P.POOLED_UNIT, "median_ratio_vs_backface": gate["median"], "ci_upper_vs_backface": gate["ci_upper"]}
        result = GATE_SPEC.evaluate([row], expected=1)
        order = list(ctx.out["order"])
        holes = set(scores["hole_meshes"])
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict} ({result.detail}).", "",
                 "| pooled statistic over the meshes | median | CI lower | CI upper | half-width |",
                 "|---|---:|---:|---:|---:|",
                 f"| net / back-face, worst seed per mesh (gated) | {_f(gate['median'])} | {_f(gate['ci_lower'])} | "
                 f"{_f(gate['ci_upper'])} | {100.0 * gate['half_width']:.3f} % |",
                 f"| A/A full_b / full (control) | {_f(control['median'])} | {_f(control['ci_lower'])} | "
                 f"{_f(control['ci_upper'])} | {100.0 * control['half_width']:.3f} % |"]
        for key, label in (("net_vs_full", "net / full, worst seed (reported)"),
                           ("backface_vs_full", "back-face / full (reported)"),
                           ("net_vs_backface_without_holes", f"net / back-face without the {len(holes)} hole meshes (reported)")):
            r = rep.get(key)
            if r:
                lines.append(f"| {label} | {_f(r['median'])} | {_f(r['ci_lower'])} | {_f(r['ci_upper'])} | "
                             f"{100.0 * r['half_width']:.3f} % |")
        lines += ["", f"{gate['meshes']} meshes; CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly "
                  f"across the meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). N = {CFG['draws']} draws per query, "
                  f"order seed {CFG['order_seed']}.", "",
                  "## Per mesh (reported, never gated)", "",
                  "| mesh | triangles | net/back-face (worst seed) | CI upper | A/A ratio | A/A half-width | over idea 89's hole limit |",
                  "|---|---:|---:|---:|---:|---:|---|"]
        for m in order:
            s = scores["per_mesh"][m]
            lines.append(f"| {m} | {ctx.out['meshes'][m]['triangles']} | {_f(s['gate']['ratio_vs_backface'])} | "
                         f"{_f(s['gate']['ci_upper_vs_backface'])} | {_f(s['control']['ratio'])} | "
                         f"{100.0 * s['control']['half_width']:.3f} % | {'yes' if m in holes else 'no'} |")
        below = sum(1 for m in order if scores["per_mesh"][m]["gate"]["ratio_vs_backface"] < 1.0)
        lines += ["", f"Meshes with a worst-seed ratio below 1: {below} of {len(order)}.", "",
                  "## What this does not say", "",
                  "- A pooled median says the typical mesh draws faster; it does not say every mesh does.",
                  f"- Idea 89's hole limit (10 %) is not gated here; {len(holes)} meshes are over it: "
                  + (", ".join(sorted(holes)) or "none") + ". A claim built on this idea names them.",
                  "- Idea 92's reported median was seen before this gate: a confirmation on fresh timing, not a blind test.",
                  "- As idea 92: one laptop and GPU model, the default material, a fixed 1024 x 1024 target, hot buffers.",
                  f"- Quick runs measure the cheapest gated mesh with one seed and {CFG['quick_repeats']} timed rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", F92.guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one pooled row)")


PARAMS = Params(
    common=dict(config=CFG, warmup=int(CFG["warmup"]), first_only=False),
    # Full: every gated mesh of idea 89 that is not demoted, all three seeds, 20 timed rounds of N = 512 draws.
    full=dict(repeats=int(CFG["repeats"]), seeds=list(CFG["seeds"]), expected_units=None),
    # Quick: the cheapest gated mesh, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(repeats=int(CFG["quick_repeats"]), seeds=list(CFG["quick_seeds"]), first_only=True, expected_units=1),
)

PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=PARAMS,
    stages=[F92.pins_stage(), tool_stage(), F92.inputs_stage(), check_stage(), F92.draw_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
