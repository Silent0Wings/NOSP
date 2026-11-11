"""
Idea 86 - an 8-wide CPU BVH (tinybvh's BVH8_CPU) against the default SAH tree: does the wide layout beat our default tree,
view-independently, in single-thread traversal time, on every mesh of idea 72's panel?
Plan: .ignore/implementation/plan_wide_bvh_cpu.md.

    build     the pins, the tool's build (cpp/build_tool.bat) and the tool's --self-check
    time      per mesh, cheapest first: the tool on the cap views, every arm, header and correctness checks
    score     per mesh: tb_bvh8 / sah with its CI, the reported pairs, and the A/A control sah_b / sah
    summary   the gate (GateSpec) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
for _p in (_playground / "_shared", Path(__file__).resolve().parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
# Appended, not inserted: idea 81's folder holds a run_flow.py too, and this idea's own must win.
_sweep = _playground / "81_root_bvh_time_wider" / "scripts"
if str(_sweep) not in sys.path:
    sys.path.append(str(_sweep))

import wide_core as W  # noqa: E402
import sweep_core as S  # noqa: E402  (idea 81, pinned; it loads idea 80's and idea 78's flows by path)
import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

F80, T, R, K, BAR = S.F80, S.T, S.R, S.K, S.BAR

TOOL = fc.REPO / "build-variants" / "x86" / "bin" / "nosp_x86_wide_timer.exe"
BUILD_BAT = IDEA / "cpp" / "build_tool.bat"
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "wide.json").read_text(encoding="utf-8"))
MESHES = tuple(CFG["meshes"])

# Plan section 2, copied verbatim (one line of the plan).
GATE = ("for every mesh (bunny, dragon_res4, dragon_res3, high_depth_complexity, ellipsoid_cluster, suzane_lvl_1, "
        "curved_torus, elongated_diagonal, crytek_sponza), on the held-out unseen directions (cap_holdout): pooled median "
        "traversal time of tinybvh's BVH8_CPU / pooled median traversal time of the default SAH tree < 1, and the upper end "
        "of its 95 % bootstrap CI over whole directions < 1, with every arm traced from its own tree object and two arms of "
        "one tree never timed back to back. An A/A control of two separate copies of the default SAH tree must have a CI "
        "half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every mesh; if it does not, the verdict is "
        "INCOMPLETE, recorded BLOCKED.")

QUANTIFIER_PHRASE = ("for every mesh (bunny, dragon_res4, dragon_res3, high_depth_complexity, ellipsoid_cluster, "
                     "suzane_lvl_1, curved_torus, elongated_diagonal, crytek_sponza)")
ROW_KEYS = ("ratio_vs_sah", "ci_upper_vs_sah")
GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("ratio_vs_sah", "<", 1.0), Criterion("ci_upper_vs_sah", "<", 1.0)),
    quantifier_phrase=QUANTIFIER_PHRASE,
    min_units=9,
    model_scored=False,
    baseline="default SAH tree, timed in the same rounds on the same cap views and rays, with its A/A control of two copies",
    notes="tinybvh's BVH8_CPU against the default SAH tree at 64 rays per side, one thread, every arm traced from its own "
          "tree object; the A/A control is checked before the gate; the reported pairs are never gated")
DECLARED = "Gate declared before any code or run (plan_wide_bvh_cpu.md section 2)"


# -- pure rules (tested without binaries) ------------------------------------------------------------------------

def ordered_meshes(names) -> List[str]:
    """Cheapest first: by the mesh's triangle count, then by name."""
    return sorted(names, key=lambda m: (CFG["meshes"][m]["triangles"], m))


def control_problems(name: str, score: Mapping[str, Any], half_width_max: float, ratio_max: float) -> List[str]:
    """What is wrong with the A/A control (sah_b over sah): its CI must be narrow and its ratio within `ratio_max` of 1."""
    c = score["controls"]["sah_b"]
    label = f"{name} (sah_b copies)"
    found = [T.aa_problem(label, c["ci_lower"], c["ci_upper"], half_width_max),
             R.aa_ratio_problem(label, c["ratio"], ratio_max)]
    return [p for p in found if p is not None]


def gate_row(mesh: str, score: Mapping[str, Any]) -> Dict[str, Any]:
    return {"unit": mesh, **{k: score[k] for k in ROW_KEYS}}


def _pair(value: Mapping[str, float]) -> str:
    return f"{value['ratio']:.4f} ({value['ci_upper']:.4f})"


def score_mesh(mesh: str, timing: Mapping[str, Any], root: Path, half_width_max: float, ratio_max: float) -> Dict[str, Any]:
    """Every ratio and CI of one mesh, over whole directions (idea 56's bootstrap), with its A/A control."""
    data = BAR.load_mesh(mesh)
    cap = np.asarray(data.cap_rows, np.int64)
    directions = np.asarray(data.direction_id, np.int64)[cap]
    rows = W.read_timing(root / timing["dir"] / "timing.csv")
    ns = W.by_arm(rows, cap.tolist(), "median_ns")
    draws = K.split_bootstrap_draws(len(np.unique(directions)), BAR.CI_RESAMPLES, BAR.CI_SEED)

    def ci(num: np.ndarray, den: np.ndarray) -> Dict[str, float]:
        point, lower, upper = K.ratio_ci(num, den, directions, draws, BAR.CI_LEVEL)
        return {"ratio": float(point), "ci_lower": float(lower), "ci_upper": float(upper),
                "half_width": T.half_width(float(lower), float(upper))}

    gated = ci(ns[W.GATED_PAIR[0]], ns[W.GATED_PAIR[1]])
    score: Dict[str, Any] = {
        "mesh": mesh, "rays": int(timing["rays"]), "views": int(len(cap)), "repeats": int(timing["repeats"]),
        "ratio_vs_sah": gated["ratio"], "ci_lower_vs_sah": gated["ci_lower"], "ci_upper_vs_sah": gated["ci_upper"],
        "controls": {"sah_b": ci(ns[W.AA_PAIR[0]], ns[W.AA_PAIR[1]])},
        "reported": {W.pair_key(n, d): ci(ns[n], ns[d]) for n, d in W.REPORTED_PAIRS},
        "hits": {arm: int(sum(r["hits"] for r in rows if r["arm"] == arm)) for arm in W.ARMS},
    }
    score["control_problems"] = control_problems(mesh, score, half_width_max, ratio_max)
    return score


# -- stages ------------------------------------------------------------------------------------------------------

def build_stage() -> Stage:
    def fn(ctx: Context):
        digests = S.check_pins(CFG["pins"])
        for mesh in ordered_meshes(ctx.p["units"]):
            S.mesh_args(CFG["meshes"][mesh])  # a missing or changed mesh stops here, not halfway through the timing
        proc = fc.run(["cmd", "/c", str(BUILD_BAT)], log=ctx.stage_dir / "build.log", ok_codes=(0, 2))
        if proc.returncode == 2 or not TOOL.is_file():
            raise Incomplete(f"{TOOL.name} is missing: the toolchain is not there or the build failed (see build.log)")
        fc.run([TOOL, "--self-check"], log=ctx.stage_dir / "self_check.log")
        return {"tool": TOOL.relative_to(fc.REPO).as_posix(), "pin_digests": digests}
    return Stage("build", fn, "the pins, the tool's build (cpp/build_tool.bat), then the tool's --self-check")


def time_mesh(ctx: Context, mesh: str, repeats: int) -> Dict[str, Any]:
    entry = CFG["meshes"][mesh]
    rays, seed = int(CFG["rays"]), int(CFG["order_seed"])
    F80.check_free_space(shutil.disk_usage(ctx.stage_dir).free, float(CFG["min_free_gb"]), mesh)
    data = BAR.load_mesh(mesh)
    cap = np.asarray(data.cap_rows, np.int64)
    if len(cap) != int(CFG["cap_views"]):
        raise fc.StepFailed(f"{mesh}: {len(cap)} cap views, the plan says {CFG['cap_views']}")
    folder = ctx.stage_dir / mesh
    folder.mkdir(parents=True, exist_ok=True)
    rows_file = folder / "view_rows.txt"
    rows_file.write_text(W.view_rows_text(cap.tolist()), encoding="utf-8")
    out = folder / "timing.csv"
    t0 = time.time()
    proc = fc.run([TOOL, "--poses", BAR.PANEL_DIR / mesh / "poses.csv", "--view-rows", rows_file, "--out", out,
                   *S.mesh_args(entry), "--rays", rays, "--bucket", CFG["bucket"], "--bins", CFG["bins"],
                   "--ct", CFG["ct"], "--ci", CFG["ci"], "--warmup", CFG["warmup"], "--repeats", repeats,
                   "--order-seed", seed], log=folder / "tool.log", ok_codes=(0, 3))
    if proc.returncode == 3:
        raise Incomplete(f"{mesh}: not on AC power; plug in and re-run")
    seconds = time.time() - t0
    header = W.read_header(out)
    problems = R.header_problems(header, seed)  # power at both ends, the order rule, the seed, adjacent_same_tree 0
    rays_bad = W.rays_problem(header, rays)
    if rays_bad:
        problems.append(rays_bad)
    if problems:
        raise fc.StepFailed(f"{mesh}: timing.csv header: " + "; ".join(problems))
    rows = W.read_timing(out)
    try:
        W.by_arm(rows, cap.tolist(), "median_ns")  # every view has every arm exactly once
    except ValueError as exc:
        raise fc.StepFailed(f"{mesh}: timing.csv is not what view_rows.txt asked for: {exc}") from exc
    # Correctness, outside timing: sah must be clean, and the other arms within owner round 33's rule.
    wrong = W.sah_is_clean(rows) + W.mismatch_problems(rows, rays * rays)
    if wrong:
        raise fc.StepFailed(f"{mesh}: {len(wrong)} correctness problem(s), first: {wrong[0]}")
    tree_bad = W.trees_problems(W.read_trees(folder / "timing_trees.csv"))
    if tree_bad:
        raise fc.StepFailed(f"{mesh}: timing_trees.csv: " + "; ".join(tree_bad))
    ctx.metrics[f"seconds_{mesh}"] = round(seconds, 1)
    print(f"  {mesh}: {seconds:.1f} s, {len(rows)} timed rows")
    return {"dir": folder.relative_to(ctx.root).as_posix(), "seconds": round(seconds, 1), "repeats": repeats,
            "views": int(len(cap)), "rays": rays, "seed": seed, "mesh": mesh, "mismatches": W.mismatch_counts(rows)}


def time_stage() -> Stage:
    def fn(ctx: Context):
        repeats = int(ctx.p["repeats"])
        return {"measured": {m: time_mesh(ctx, m, repeats) for m in ordered_meshes(ctx.p["units"])}}
    return Stage("time", fn, "per mesh, cheapest first: disk check, the tool on the cap views, header and correctness checks")


def score_stage() -> Stage:
    def fn(ctx: Context):
        S.check_pins(CFG["pins"])  # a resumed run skips `build`
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        scores: Dict[str, Any] = {}
        for mesh in ordered_meshes(ctx.out["measured"]):
            s = score_mesh(mesh, ctx.out["measured"][mesh], ctx.root, half, limit)
            scores[mesh] = s
            for key in ROW_KEYS:
                ctx.metrics[f"{key}_{mesh}"] = round(float(s[key]), 9)
            ctx.metrics[f"aa_ratio_{mesh}"] = round(float(s["controls"]["sah_b"]["ratio"]), 9)
            ctx.metrics[f"aa_half_width_{mesh}"] = round(float(s["controls"]["sah_b"]["half_width"]), 9)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
        # Every failing mesh is listed; the figures above are kept either way.
        problems = [p for s in scores.values() for p in s["control_problems"]]
        if problems:
            raise Incomplete("; ".join(problems))
        return {"scores": str(path)}
    return Stage("score", fn, "per mesh: tb_bvh8 / sah with its CI, the reported pairs, and the A/A control (sah_b / sah)")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        result = GATE_SPEC.evaluate([gate_row(m, scores[m]) for m in scores], expected=int(ctx.p["expected_units"]))
        cheapest = ordered_meshes(scores)
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"The gated pair is tinybvh's BVH8_CPU over the default SAH tree at {CFG['rays']} rays per side. Below 1 is "
                 "better. The A/A control reads sah_b over sah, with the half-width of its CI.", "",
                 "| mesh | tb_bvh8/sah | CI upper | A/A sah_b/sah | A/A half-width | gate |", "|---|---:|---:|---:|---:|---|"]
        for m in cheapest:
            s = scores[m]
            ok = "pass" if GATE_SPEC.unit_passes(gate_row(m, s)) else "fail"
            c = s["controls"]["sah_b"]
            lines.append(f"| {m} | {s['ratio_vs_sah']:.4f} | {s['ci_upper_vs_sah']:.4f} | {c['ratio']:.4f} | "
                         f"{100.0 * c['half_width']:.3f} % | {ok} |")

        lines += ["", "## Reported, not gated", "",
                  "Each ratio carries the upper end of its 95 % CI in brackets. `tb_bvh8/tb_bvh` is the layout gain with "
                  "the code held fixed; `tb_bvh/sah` is how much is code, not layout.", "",
                  "| mesh | tb_bvh8/tb_bvh | tb_bvh/sah | tb_bvh8/plain | plain/sah |", "|---|---:|---:|---:|---:|"]
        for m in cheapest:
            s = scores[m]
            cells = [_pair(s["reported"][W.pair_key(n, d)]) for n, d in W.REPORTED_PAIRS]
            lines.append(f"| {m} | " + " | ".join(cells) + " |")

        lines += ["", "## Trees: bytes and build time (reported, not gated)", "",
                  "Build time is the median of 3 builds, in milliseconds. sah_b is a copy of sah's tree, so it repeats sah's "
                  "build time rather than timing a build of its own.", "", "| mesh | arm | bytes | build ms |", "|---|---|---:|---:|"]
        for m in cheapest:
            trees = W.read_trees(ctx.root / ctx.out["measured"][m]["dir"] / "timing_trees.csv")
            for t in trees:
                build = W.build_ms(trees)[t["arm"]]
                cell = "-" if build is None else f"{build:.2f}"
                lines.append(f"| {m} | {t['arm']} | {t['bytes']} | {cell} |")

        lines += ["", "## Rays whose closest hit differs from the default SAH tree (reported; owner round 33)", "",
                  "At most 1 ray in 10,000 per arm and mesh, and 1 per view, is allowed: BVH8_CPU's triangle test is not "
                  "watertight on shared edges.", "", "| mesh | rays traced per arm | " + " | ".join(W.ARMS[1:]) + " |",
                  "|---|---:|" + "---:|" * (len(W.ARMS) - 1)]
        for m in cheapest:
            info = ctx.out["measured"][m]
            counts = info.get("mismatches", {})
            lines.append(f"| {m} | {info['views'] * info['rays'] * info['rays']} | "
                         + " | ".join(str(counts.get(a, 0)) for a in W.ARMS[1:]) + " |")
        lines += ["", "## What this does not say", "",
                  "- A PASS shows the wide tree is faster in these rounds, on these views, on this laptop. It does not show "
                  "how much of the gap is layout and how much is code, beyond the reported pairs.",
                  "- A renderer traces a tree once per frame. This flow times shuffled rounds after a warm-up, not that case.",
                  "- Traversal only, one thread, one laptop (Ryzen 9 5900HS, AVX2), CPU only. The reported GPU gains of "
                  "compressed wide BVHs are not tested here.",
                  "- Plain bvh-index is timed in the same rounds. Idea 83's recorded 8-tree pick is not compared in this flow.",
                  "- Quick runs time the bunny with 5 rounds and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PARAMS = Params(
    common=dict(config=CFG),
    full=dict(units=list(MESHES), repeats=int(CFG["repeats"]), expected_units=len(MESHES)),
    # Quick: the bunny, 5 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(units=list(CFG["quick_meshes"]), repeats=int(CFG["quick_repeats"]), expected_units=len(CFG["quick_meshes"])),
)

PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=PARAMS,
    stages=[build_stage(), time_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
