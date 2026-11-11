"""
Idea 90 - idea 75's per-view root split, with a tinybvh BVH8_CPU under each side, against one plain BVH8_CPU over the whole
mesh: does the split still pay once the tree is already the 8-wide one of idea 86?
Plan: .ignore/implementation/plan_root_split_wide_tree.md.

    build     the pins, the tool's build (cpp/build_tool.bat) and the tool's --self-check
    picks     per mesh, idea 81's picks_stage: idea 76's kNN lookup on idea 75's recorded matrices, checked against its ratio
    time      per mesh, cheapest first: the tool on the cap views with their picks, every arm, header and correctness checks
    score     per mesh: split8 / plain8 with its CI, the A/A control (plain8_b / plain8), the reported pairs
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
# Appended, not inserted: idea 81's and idea 86's folders hold a run_flow.py too, and this idea's own must win.
for _p in (_playground / "86_wide_bvh_cpu" / "scripts", _playground / "81_root_bvh_time_wider" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.append(str(_p))

import wide_core as W  # noqa: E402  (idea 86: generic readers and checks)
import sweep_core as S  # noqa: E402  (idea 81, pinned; it loads idea 80's and idea 78's flows by path)
import split_core as SP  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

F80, T, R, K, BAR = S.F80, S.T, S.R, S.K, S.BAR

TOOL = fc.REPO / "build-variants" / "x90" / "bin" / "nosp_x90_split_timer.exe"
TOOL_PIN = "build-variants/x90/bin/nosp_x90_split_timer.exe"
BUILD_BAT = IDEA / "cpp" / "build_tool.bat"
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "split.json").read_text(encoding="utf-8"))
MESHES = tuple(CFG["meshes"])

# Plan section 2, copied verbatim (one line of the plan).
GATE = ("for at least 8 of idea 72's 9 meshes (bunny, dragon_res4, dragon_res3, high_depth_complexity, ellipsoid_cluster, "
        "suzane_lvl_1, curved_torus, elongated_diagonal, crytek_sponza), on the held-out unseen directions (cap_holdout): "
        "pooled median traversal time of idea 75's per-view root split with a tinybvh BVH8_CPU under each side / pooled "
        "median traversal time of a plain tinybvh BVH8_CPU over the whole mesh < 1, and the upper end of its 95 % bootstrap "
        "CI over whole directions < 1, with every arm traced from its own tree object and two arms of one tree never timed "
        "back to back. An A/A control of two separately built plain BVH8_CPU trees must have a CI half-width of at most "
        "0.5 % and a ratio within 0.25 % of 1 on every mesh; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.")

# The gate's opening words, up to and including the mesh list. The unit is named "meshes" (not "mesh") because the
# phrase says "9 meshes": spec_consistency_errors looks for the unit word in the phrase.
QUANTIFIER_PHRASE = ("for at least 8 of idea 72's 9 meshes (bunny, dragon_res4, dragon_res3, high_depth_complexity, "
                     "ellipsoid_cluster, suzane_lvl_1, curved_torus, elongated_diagonal, crytek_sponza)")
ROW_KEYS = ("ratio_vs_plain8", "ci_upper_vs_plain8")
GATE_SPEC = GateSpec(
    quantifier="at_least", at_least=8, unit="meshes",
    criteria=(Criterion("ratio_vs_plain8", "<", 1.0), Criterion("ci_upper_vs_plain8", "<", 1.0)),
    quantifier_phrase=QUANTIFIER_PHRASE,
    min_units=9,
    model_scored=False,
    baseline="a plain tinybvh BVH8_CPU over the whole mesh, timed in the same rounds on the same cap views and rays, "
             "with its A/A control of two separately built copies",
    notes="tinybvh's BVH8_CPU under a per-view root split (idea 75's picks, idea 76's kNN lookup) against one plain "
          "BVH8_CPU at 64 rays per side, one thread, every arm traced from its own tree object; the A/A control is checked "
          "before the gate; the reported pairs are never gated")
DECLARED = "Gate declared before any code or run (plan_root_split_wide_tree.md section 2)"


# -- pure rules (tested without binaries) ------------------------------------------------------------------------------

def ordered_meshes(names) -> List[str]:
    """Cheapest first: by the mesh's triangle count, then by name."""
    return sorted(names, key=lambda m: (CFG["meshes"][m]["triangles"], m))


def control_problems(name: str, score: Mapping[str, Any], half_width_max: float, ratio_max: float) -> List[str]:
    """What is wrong with the A/A control (plain8_b over plain8): its CI must be narrow and its ratio within `ratio_max` of 1."""
    c = score["controls"]["plain8_b"]
    label = f"{name} (plain8_b copies)"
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
    ns = SP.by_arm(rows, cap.tolist(), "median_ns")
    draws = K.split_bootstrap_draws(len(np.unique(directions)), BAR.CI_RESAMPLES, BAR.CI_SEED)

    def ci(num: np.ndarray, den: np.ndarray) -> Dict[str, float]:
        point, lower, upper = K.ratio_ci(num, den, directions, draws, BAR.CI_LEVEL)
        return {"ratio": float(point), "ci_lower": float(lower), "ci_upper": float(upper),
                "half_width": T.half_width(float(lower), float(upper))}

    gated = ci(ns[SP.GATED_PAIR[0]], ns[SP.GATED_PAIR[1]])
    score: Dict[str, Any] = {
        "mesh": mesh, "rays": int(timing["rays"]), "views": int(len(cap)), "repeats": int(timing["repeats"]),
        "ratio_vs_plain8": gated["ratio"], "ci_lower_vs_plain8": gated["ci_lower"], "ci_upper_vs_plain8": gated["ci_upper"],
        "controls": {"plain8_b": ci(ns[SP.AA_PAIR[0]], ns[SP.AA_PAIR[1]])},
        "reported": {SP.pair_key(n, d): ci(ns[n], ns[d]) for n, d in SP.REPORTED_PAIRS},
        "hits": {arm: int(sum(r["hits"] for r in rows if r["arm"] == arm)) for arm in SP.ARMS},
        "rejected_share": float(timing["rejected_share"]), "distinct_planes": int(timing["distinct_planes"]),
    }
    score["control_problems"] = control_problems(mesh, score, half_width_max, ratio_max)
    return score


def side_file(out: Path, suffix: str) -> Path:
    """The tool's side files: `<stem>_<suffix>.csv` beside the --out file (idea 86's convention: timing.csv gives
    timing_trees.csv)."""
    return out.with_name(f"{out.stem}_{suffix}.csv")


# -- stages ------------------------------------------------------------------------------------------------------------

def build_stage() -> Stage:
    def fn(ctx: Context):
        # The tool's own pin is checked after the build: the file does not exist before it.
        before = {k: v for k, v in CFG["pins"].items() if k != TOOL_PIN}
        S.check_pins(before)
        for mesh in ordered_meshes(ctx.p["units"]):
            S.mesh_args(CFG["meshes"][mesh])  # a missing or changed mesh stops here, not halfway through the timing
        proc = fc.run(["cmd", "/c", str(BUILD_BAT)], log=ctx.stage_dir / "build.log", ok_codes=(0, 2))
        if proc.returncode == 2 or not TOOL.is_file():
            raise Incomplete(f"{TOOL.name} is missing: the toolchain is not there or the build failed (see build.log)")
        try:
            digests = S.check_pins(CFG["pins"])  # Incomplete until the tool's sha256 is pinned in configs/split.json
        except fc.StepFailed as exc:  # the build relinked the tool (audit S2): a re-pin, not a broken run
            raise Incomplete(f"the tool was rebuilt and no longer matches its pin; re-pin it: {exc}") from exc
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
    info = ctx.out["picked"][mesh]
    z = np.load(ctx.root / info["dir"] / "picks.npz")
    picks_cap = np.asarray(z["cap"], np.int64)
    picks = np.asarray(z["picks"], np.int64)
    rejected = np.asarray(z["rejected"], bool)
    if not np.array_equal(picks_cap, cap):
        raise fc.StepFailed(f"{mesh}: the recorded picks are not on the cap views")
    folder = ctx.stage_dir / mesh
    folder.mkdir(parents=True, exist_ok=True)
    views_file = folder / "views.csv"
    views_file.write_text(SP.views_text(cap.tolist(), picks.tolist(), rejected.tolist()), encoding="utf-8")
    out = folder / "timing.csv"
    t0 = time.time()
    proc = fc.run([TOOL, "--poses", info["poses"], "--views", views_file, "--out", out, *S.mesh_args(entry),
                   "--rays", rays, "--bucket", CFG["bucket"], "--bins", CFG["bins"], "--ct", CFG["ct"], "--ci", CFG["ci"],
                   "--warmup", CFG["warmup"], "--repeats", repeats, "--order-seed", seed],
                  log=folder / "tool.log", ok_codes=(0, 3))
    if proc.returncode == 3:
        raise Incomplete(f"{mesh}: not on AC power; plug in and re-run")
    seconds = time.time() - t0
    header = W.read_header(out)
    problems = S.R.header_problems(header, seed)  # power at both ends, the order rule, the seed, adjacent_same_tree 0
    rays_bad = W.rays_problem(header, rays)
    if rays_bad:
        problems.append(rays_bad)
    if problems:
        raise fc.StepFailed(f"{mesh}: timing.csv header: " + "; ".join(problems))
    rows = W.read_timing(out)
    try:
        SP.by_arm(rows, cap.tolist(), "median_ns")  # every view has every arm exactly once
    except ValueError as exc:
        raise fc.StepFailed(f"{mesh}: timing.csv is not what the views file asked for: {exc}") from exc
    # Correctness, outside timing: sah must be clean, and the other arms within owner round 33's rule.
    wrong = W.sah_is_clean(rows) + W.mismatch_problems(rows, rays * rays)
    if wrong:
        raise fc.StepFailed(f"{mesh}: {len(wrong)} correctness problem(s), first: {wrong[0]}")
    view_bad = SP.views_problems(SP.read_views(side_file(out, "views")), cap.tolist(), picks.tolist(), rejected.tolist())
    if view_bad:
        raise fc.StepFailed(f"{mesh}: {side_file(out, 'views').name}: {len(view_bad)} problem(s), first: {view_bad[0]}")
    tree_bad = SP.trees_problems(SP.read_trees(side_file(out, "trees")), [p for p, r in zip(picks, rejected) if not r])
    if tree_bad:
        raise fc.StepFailed(f"{mesh}: {side_file(out, 'trees').name}: " + "; ".join(tree_bad))
    ctx.metrics[f"seconds_{mesh}"] = round(seconds, 1)
    print(f"  {mesh}: {seconds:.1f} s, {len(rows)} timed rows, {int(rejected.sum())} rejected of {len(cap)} views")
    return {"dir": folder.relative_to(ctx.root).as_posix(), "seconds": round(seconds, 1), "repeats": repeats,
            "views": int(len(cap)), "rays": rays, "seed": seed, "mesh": mesh, "mismatches": W.mismatch_counts(rows),
            "rejected_share": SP.rejected_share(rejected), "distinct_planes": SP.distinct_planes(picks, rejected)}


def time_stage() -> Stage:
    def fn(ctx: Context):
        repeats = int(ctx.p["repeats"])
        return {"measured": {m: time_mesh(ctx, m, repeats) for m in ordered_meshes(ctx.p["units"])}}
    return Stage("time", fn, "per mesh, cheapest first: disk check, the tool on the views file, header and correctness checks")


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
            ctx.metrics[f"aa_ratio_{mesh}"] = round(float(s["controls"]["plain8_b"]["ratio"]), 9)
            ctx.metrics[f"aa_half_width_{mesh}"] = round(float(s["controls"]["plain8_b"]["half_width"]), 9)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
        # Every failing mesh is listed; the figures above are kept either way.
        problems = [p for s in scores.values() for p in s["control_problems"]]
        if problems:
            raise Incomplete("; ".join(problems))
        return {"scores": str(path)}
    return Stage("score", fn, "per mesh: split8 / plain8 with its CI, the reported pairs, and the A/A control (plain8_b / plain8)")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        result = GATE_SPEC.evaluate([gate_row(m, scores[m]) for m in scores], expected=int(ctx.p["expected_units"]))
        cheapest = ordered_meshes(scores)
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"The gated pair is the split with a BVH8_CPU under each side over one plain BVH8_CPU, at {CFG['rays']} rays "
                 "per side. Below 1 is better. The A/A control reads plain8_b over plain8, with the half-width of its CI.", "",
                 "| mesh | split8/plain8 | CI upper | A/A plain8_b/plain8 | A/A half-width | gate |", "|---|---:|---:|---:|---:|---|"]
        for m in cheapest:
            s = scores[m]
            ok = "pass" if GATE_SPEC.unit_passes(gate_row(m, s)) else "fail"
            c = s["controls"]["plain8_b"]
            lines.append(f"| {m} | {s['ratio_vs_plain8']:.4f} | {s['ci_upper_vs_plain8']:.4f} | {c['ratio']:.4f} | "
                         f"{100.0 * c['half_width']:.3f} % | {ok} |")

        lines += ["", "## Reported, not gated", "",
                  "Each ratio carries the upper end of its 95 % CI in brackets. `split8/sah` is the split against our default "
                  "tree; `plain8/sah` is the plain BVH8_CPU against it. The rejected share and the distinct planes are the picks "
                  "as the flow recorded them.", "",
                  "| mesh | split8/sah | plain8/sah | rejected view share | distinct planes |", "|---|---:|---:|---:|---:|"]
        for m in cheapest:
            s = scores[m]
            cells = [_pair(s["reported"][SP.pair_key(n, d)]) for n, d in SP.REPORTED_PAIRS]
            lines.append(f"| {m} | " + " | ".join(cells) + f" | {100.0 * s['rejected_share']:.1f} % | {s['distinct_planes']} |")

        lines += ["", "## Trees: bytes and build time (reported, not gated)", "",
                  "Build time is the median of 3 builds for sah, plain8 and plain8_b, one build for the others, in milliseconds. "
                  "plain8_c is the copy rejected views trace; plane trees are one per distinct non-rejected plane's side.", "",
                  "| mesh | tree | bytes | build ms |", "|---|---|---:|---:|"]
        for m in cheapest:
            trees = SP.read_trees(side_file(ctx.root / ctx.out["measured"][m]["dir"] / "timing.csv", "trees"))
            builds = SP.build_ms(trees)
            for t in trees:
                build = builds[t["tree"]]
                cell = "-" if build is None else f"{build:.2f}"
                if t["tree"] in SP.FIXED_TREES:
                    lines.append(f"| {m} | {t['tree']} | {t['bytes']} | {cell} |")
            planes = [t for t in trees if t["tree"] not in SP.FIXED_TREES]
            if planes:
                total_bytes = sum(t["bytes"] for t in planes)
                lines.append(f"| {m} | plane trees ({len(planes)}) | {total_bytes} | - |")

        lines += ["", "## Rays whose closest hit differs from sah (reported; owner round 33)", "",
                  "At most 1 ray in 10,000 per arm and mesh, and 1 per view, is allowed: BVH8_CPU's triangle test is not "
                  "watertight on shared edges.", "", "| mesh | rays traced per arm | " + " | ".join(SP.ARMS[1:]) + " |",
                  "|---|---:|" + "---:|" * (len(SP.ARMS) - 1)]
        for m in cheapest:
            info = ctx.out["measured"][m]
            counts = info.get("mismatches", {})
            lines.append(f"| {m} | {info['views'] * info['rays'] * info['rays']} | "
                         + " | ".join(str(counts.get(a, 0)) for a in SP.ARMS[1:]) + " |")
        lines += ["", "## What this does not say", "",
                  "- A view whose pick is rejected traces a plain BVH8 copy, so it adds a ratio near 1 by construction; the "
                  "rejected share above says how many views that is (crytek_sponza has the most).",
                  "- A PASS shows the split still helps a BVH8_CPU in these rounds, on these views, on this laptop. It does not "
                  "show that no other plane would help.",
                  "- The picks are idea 75's, chosen for bvh-index under the root, not for BVH8. A FAIL does not show that no "
                  "plane would pay.",
                  "- Both sides of the split are traced for every ray, the near hit pruning the far side. A production tracer "
                  "would test the far side's box first, so this is an upper bound on the split's cost.",
                  "- A renderer traces a tree once per frame. This flow times shuffled rounds after a warm-up, not that case.",
                  "- Traversal only, one thread, one laptop (Ryzen 9 5900HS, AVX2), CPU only.",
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
    stages=[build_stage(), S.picks_stage(CFG), time_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
