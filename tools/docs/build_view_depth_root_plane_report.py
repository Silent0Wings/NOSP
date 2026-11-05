#!/usr/bin/env python3
"""Regenerate view_depth_root_plane_report.md from its per-pose CSV.

The CTest `bunny_view_depth_headroom` rewrites `view_depth_root_plane_report.csv` on
every run, but the report used to be hand-assembled and kept quoting pre-fix numbers
(`view-depth-report-md-restatement`). Every number and every verdict sentence here is
computed from the CSV, so the prose cannot drift from the data.

    python tools/docs/build_view_depth_root_plane_report.py          # rewrite the report
    python tools/docs/build_view_depth_root_plane_report.py --check  # exit 1 if it differs

Exit 0 on success, 1 when --check finds a difference, 2 on a bad or inconsistent CSV.
"""
from __future__ import annotations

import argparse
import csv
import statistics
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = REPO_ROOT / ".ignore" / "benchmark_results"
DEFAULT_CSV = EVIDENCE / "view_depth_root_plane_report.csv"
DEFAULT_MD = EVIDENCE / "view_depth_root_plane_report.md"

# (csv key, section heading name, short name, expected pose count)
MESHES = (
    ("bunny", "Stanford Bunny", "Bunny", 48),
    ("elongated_diagonal", "Elongated diagonal beam", "Elongated", 16),
    ("high_depth_complexity", "Stacked plates, high depth complexity", "Stacked plates", 16),
)
FAMILIES = (
    ("depth", "depth (uniform view)"),
    ("depthlog", "depthlog (log view)"),
    ("median", "median axis (t = 0.5)"),
    ("tuned", "tuned axis (best world axis)"),
    ("unconstrained", "unconstrained SAH"),
)
CT, CI = 1.0, 1.2
CANDIDATES_PER_POSE = 19


class BadCsv(Exception):
    pass


def num(value: float) -> str:
    """Thousands grouped with a space, one decimal, as the report's tables always had."""
    return f"{value:,.1f}".replace(",", " ")


def pct(value: float) -> str:
    # U+2212 keeps the sign aligned with the rest of the repo's reports. A value that
    # rounds to zero prints unsigned, so a tie cannot read as a win or a loss.
    text = f"{abs(value):.3f}"
    if float(text) == 0.0:
        return f"{text} %"
    return f"{'+' if value > 0 else chr(0x2212)}{text} %"


def ratio_pct(value: float) -> str:
    """Signed one-decimal percentage for a ratio of means (positive = costs more)."""
    return f"{'+' if value > 0 else chr(0x2212)}{abs(value):.1f} %"


def values(rows: list[dict], key: str) -> list[float]:
    return [float(r[key]) for r in rows]


def mean(rows: list[dict], key: str) -> float:
    return statistics.fmean(values(rows, key))


def summary(rows: list[dict], key: str, with_range: bool = True) -> str:
    v = values(rows, key)
    text = f"mean {pct(statistics.fmean(v))}, median {pct(statistics.median(v))}"
    if with_range:
        text += f", [{pct(min(v))}, {pct(max(v))}]"
    return text


def wins(rows: list[dict], key: str) -> int:
    return sum(1 for x in values(rows, key) if x > 0.0)


def top_quartile(rows: list[dict]) -> tuple[float, list[dict]]:
    """The test's rule: the threshold is the n/4-th largest depth complexity, ties kept."""
    ordered = sorted(values(rows, "depth_complexity"), reverse=True)
    threshold = ordered[len(rows) // 4 - 1]
    return threshold, [r for r in rows if float(r["depth_complexity"]) >= threshold]


def load(path: Path) -> dict[str, list[dict]]:
    try:
        with path.open(newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    except OSError as exc:
        raise BadCsv(f"cannot read {path}: {exc}") from exc
    by_mesh = {}
    for key, name, _, poses in MESHES:
        subset = [r for r in rows if r["mesh"] == key]
        if len(subset) != poses:
            raise BadCsv(f"{key}: expected {poses} poses, found {len(subset)}")
        by_mesh[key] = subset
    # The tables below rest on these: box / tri / cost of a family are one tree, and
    # the depth family's quoted winner is its cheapest candidate.
    for key, subset in by_mesh.items():
        for r in subset:
            for fam, _ in FAMILIES:
                cost = CT * float(r[f"{fam}_box"]) + CI * float(r[f"{fam}_tri"])
                if abs(cost - float(r[f"{fam}_bestcost"])) > 0.5:
                    raise BadCsv(f"{key} pose {r['pose_index']}: {fam} cost is not its box and tri")
            if abs(float(r["depth_bestcost"]) - float(r["depth_cost_min"])) > 0.5:
                raise BadCsv(f"{key} pose {r['pose_index']}: depth winner is not the cheapest")
    return by_mesh


# Every cell of the "vs the best world-axis root" matrix: subset x metric x statistic.
def tuned_cells(rows: list[dict]) -> list[tuple[str, str, str, float]]:
    _, top = top_quartile(rows)
    cells = []
    for subset_name, subset in ((f"all {len(rows)}", rows), (f"top quartile ({len(top)})", top)):
        for metric_name, key in (("box tests", "red_box_vs_tuned"), ("composite cost", "red_cost_vs_tuned")):
            v = values(subset, key)
            cells.append((subset_name, metric_name, "mean", statistics.fmean(v)))
            cells.append((subset_name, metric_name, "median", statistics.median(v)))
    return cells


def section_methodology(data: dict[str, list[dict]]) -> list[str]:
    out = [
        "## 1. Methodology",
        "",
        "| Item | Value |",
        "| --- | --- |",
        "| Harness | `tests/spatial/test_bunny_view_depth_headroom.cpp`, CTest `bunny_view_depth_headroom` |",
        "| Builder (all forced roots) | `SplitConstrainedBuilder::BuildWithSplit`: identical binned-SAH recursion below the root; only the root plane varies |",
        "| Builder (unconstrained reference) | `SplitConstrainedBuilder::BuildDefaultSAH`: root chosen freely by SAH, one build per pose |",
        "| Traversal kernel | `TraceRaySet` (counted path) for every family |",
        f"| Cost model | `Ct*boxTests + Ci*triTests`, Ct = {CT}, Ci = {CI} (`BuildConfig` defaults) |",
        "| Winner selection | one winner per family and pose, the candidate with the lowest composite cost (the labeler's rule, since `winner-selection-convention-diverges-from-labeler`). Box and tri columns are that same tree's counts, so a box figure prices the cost winner |",
        "| Families | `depth` = 19 uniform t of `kViewDepthSweep` over the outer clamp [0.05, 0.95]; `depthlog` = same 19 candidates, log-spaced inside `ComputeViewDepthBand`; `median` = 3 world axes at t = 0.5; `tuned` = best world axis = 3 axes x 19 offsets = 57 candidates; `unconstrained` = free SAH root |",
        "| Degenerate gate | a forced root that leaves one side empty makes the builder fall back to a single-leaf tree; such candidates are rejected from every family before selection |",
        "| Production guard (measured, not gated here) | `MeshSplitter::ValidateSplit` at its default 5 % min-triangle ratio, evaluated on each quoted winner |",
        "| Other family | the production uniform-in-band family and the guarded winners are reported in `bunny_view_depth_headroom.md` (bunny only), not in this CSV |",
        "",
        "### Meshes, poses, rays",
        "",
        "| Mesh | Poses | Rays / pose | Ray footprint | Top-quartile threshold (depth complexity) |",
        "| --- | --- | --- | --- | --- |",
    ]
    footprints = {
        "bunny": ("`external/3d/bunny.obj.txt`", "16 equatorial + 16 helical + 16 polar, `kOrbitRadius` = 0.30", "view size 0.25"),
        "elongated_diagonal": ("`assets/models/elongated_diagonal.obj.txt`", "`MakeAuditCameras` orbit ring, radius = 1.5 x AABB half-diagonal", "view size = 1/1.5"),
        "high_depth_complexity": ("`assets/models/high_depth_complexity.obj.txt`", "same ring", "view size = 1/1.5"),
    }
    for key, _, _, poses in MESHES:
        threshold, top = top_quartile(data[key])
        path, ring, view = footprints[key]
        out.append(f"| {path} | {poses} ({ring}) | 256 (16x16 grid) | {view} | {threshold:.4f}: {len(top)} of {poses} poses |")
    out += [
        "",
        "Depth complexity is the mean triangle intersections per ray, brute force over the whole",
        "triangle array for every pose, before any BVH exists.",
        "",
    ]
    for key, name, short, poses in MESHES:
        rows = data[key]
        degenerate = sum(int(x) for x in values(rows, "degenerate_depth"))
        others = sum(
            int(x)
            for fam in ("depthlog", "median", "tuned")
            for x in values(rows, f"degenerate_{fam}")
        )
        total = poses * CANDIDATES_PER_POSE
        out.append(
            f"- {short}: {degenerate} of {total} uniform `depth` candidates rejected as "
            f"single-leaf ({100.0 * degenerate / total:.1f} %); {others} in the other families."
        )
    return out + [""]


def section_mesh(index: int, key: str, name: str, rows: list[dict]) -> list[str]:
    threshold, top = top_quartile(rows)
    out = [
        f"### 2.{index} {name}: {len(rows)} poses, threshold {threshold:.4f}, top quartile n = {len(top)}",
        "",
        "| Family | mean box tests | mean tri tests | mean composite cost |",
        "| --- | --- | --- | --- |",
    ]
    for fam, label in FAMILIES:
        out.append(
            f"| {label} | {num(mean(rows, fam + '_box'))} | {num(mean(rows, fam + '_tri'))} "
            f"| {num(mean(rows, fam + '_bestcost'))} |"
        )
    out += [
        "",
        "Reduction of the uniform depth family vs baseline (positive = depth better):",
        "",
        "| Subset | Metric | vs median axis | vs tuned axis |",
        "| --- | --- | --- | --- |",
    ]
    for subset_name, subset in ((f"all {len(rows)}", rows), (f"top quartile ({len(top)})", top)):
        for metric, tag in (("box tests", "box"), ("composite cost", "cost")):
            out.append(
                f"| {subset_name} | {metric} | {summary(subset, f'red_{tag}_vs_median')} "
                f"| {summary(subset, f'red_{tag}_vs_tuned')} |"
            )
    out += [
        "",
        f"vs the unconstrained free root (all {len(rows)}): box tests "
        f"{summary(rows, 'red_box_vs_uncon', False)}; composite cost "
        f"{summary(rows, 'red_cost_vs_uncon', False)}.",
        f"Pose wins vs tuned: **{wins(rows, 'red_box_vs_tuned')} / {len(rows)}** on box tests, "
        f"**{wins(rows, 'red_cost_vs_tuned')} / {len(rows)}** on composite cost.",
        "",
    ]
    worst = min(rows, key=lambda r: float(r["red_cost_vs_tuned"]))
    out += [
        f"Worst pose vs tuned: pose {worst['pose_index']}, {pct(float(worst['red_cost_vs_tuned']))} "
        f"composite cost, band t in [{float(worst['band_tmin']):.3f}, {float(worst['band_tmax']):.3f}], "
        f"{worst['degenerate_depth']} of {CANDIDATES_PER_POSE} uniform candidates single-leaf.",
        "",
    ]
    return out


def diagnosis(data: dict[str, list[dict]]) -> list[str]:
    out = [
        "## 3. Diagnosis: bad plane, or does the SAH recursion wash the root out?",
        "",
        "### (a) Spread of the depth family's valid candidates",
        "",
        "Mean over poses of the per-pose min / median / max **composite cost** across the",
        "uniform depth candidates, and the mean per-pose max/min ratio:",
        "",
        "| Mesh | min | median | max | max/min (mean per pose) |",
        "| --- | --- | --- | --- | --- |",
    ]
    spreads = {}
    for key, _, short, _ in MESHES:
        rows = data[key]
        spread = statistics.fmean(float(r["depth_cost_max"]) / float(r["depth_cost_min"]) for r in rows)
        spreads[key] = spread
        out.append(
            f"| {short} | {num(mean(rows, 'depth_cost_min'))} | {num(mean(rows, 'depth_cost_median'))} "
            f"| {num(mean(rows, 'depth_cost_max'))} | **{spread:.3f}** |"
        )
    out += [
        "",
        "### (b) Best-depth vs best-tuned-axis vs unconstrained-SAH, side by side",
        "",
        "Mean **composite cost** (each forced family's cost winner; unconstrained is its single tree):",
        "",
        "| Mesh | best depth | best tuned axis | unconstrained SAH | depth vs tuned (ratio of means) | tuned vs unconstrained (ratio of means) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    gaps = {}
    tuned_vs_free = {}
    for key, _, short, _ in MESHES:
        rows = data[key]
        d, t, u = (mean(rows, f"{f}_bestcost") for f in ("depth", "tuned", "unconstrained"))
        gaps[key] = 100.0 * (d / t - 1.0)
        tuned_vs_free[key] = 100.0 * (t / u - 1.0)
        out.append(
            f"| {short} | {num(d)} | {num(t)} | {num(u)} | depth {ratio_pct(gaps[key])} cost "
            f"| tuned {ratio_pct(tuned_vs_free[key])} cost |"
        )
    out += [
        "",
        "### The production-guard asymmetry",
        "",
        "`ValidateSplit`'s 5 % min-triangle ratio applied to each quoted winner, and the depth",
        "family's reduction vs tuned on the poses whose depth winner passes it:",
        "",
        "| Mesh | depth winners refused | depthlog / median / tuned refused | mean worst-side share (depth, tuned) | composite cost vs tuned, guard-clean poses |",
        "| --- | --- | --- | --- | --- |",
    ]
    for key, _, short, poses in MESHES:
        rows = data[key]
        refused = sum(int(x) for x in values(rows, "guard_depth_cost"))
        log_r = sum(int(x) for x in values(rows, "guard_depthlog_box"))
        med_r = sum(int(x) for x in values(rows, "guard_median_box"))
        tun_r = sum(int(x) for x in values(rows, "guard_tuned_cost"))
        clean = [r for r in rows if int(r["guard_depth_cost"]) == 0]
        clean_text = (
            f"{summary(clean, 'red_cost_vs_tuned', False)} (n = {len(clean)}, wins {wins(clean, 'red_cost_vs_tuned')})"
            if clean
            else "no guard-clean pose"
        )
        out.append(
            f"| {short} (of {poses}) | **{refused}** | {log_r} / {med_r} / {tun_r} "
            f"| {100.0 * mean(rows, 'worst_side_depth_box'):.1f} %, {100.0 * mean(rows, 'worst_side_tuned_box'):.1f} % "
            f"| {clean_text} |"
        )
    out += ["", "### (c) Reading, computed from the tables above", ""]
    for key, _, short, _ in MESHES:
        rows = data[key]
        span = 100.0 * (spreads[key] - 1.0)
        relation = "larger than" if span > abs(gaps[key]) else "not larger than"
        out.append(
            f"- **{short}:** candidates inside the view family span {span:.1f} %, {relation} the "
            f"{abs(gaps[key]):.1f} % gap between the family winners. The best view plane costs "
            f"{ratio_pct(gaps[key])} against the best world axis, which itself costs "
            f"{ratio_pct(tuned_vs_free[key])} against free SAH."
        )
    best_axis_wins = all(v < 0.0 for v in tuned_vs_free.values())
    all_behind = all(v > 0.0 for v in gaps.values())
    out.append("")
    if best_axis_wins:
        out.append(
            "The best world-axis root is cheaper than the free SAH root on all three meshes, so the"
        )
        out.append("forced-root grid is not what holds a family back.")
    if all_behind:
        out.append(
            "The view family's best candidate stays behind the best world axis on all three meshes,"
        )
        out.append("after its own best of the sweep has been taken.")
    out.append("")
    return out


def section_log(data: dict[str, list[dict]]) -> list[str]:
    out = [
        "## 4. Log-spaced t band",
        "",
        "`depthlog`: the same 19 candidates, `t_k = tMin * (tMax/tMin)^(k/18)` inside",
        "`ComputeViewDepthBand`.",
        "",
        "Reduction of best-of-log (positive = log better):",
        "",
        "| Mesh | Subset | Metric | log vs uniform | log vs tuned axis |",
        "| --- | --- | --- | --- | --- |",
    ]
    for key, _, short, _ in MESHES:
        rows = data[key]
        _, top = top_quartile(rows)
        for subset_name, subset in ((f"all {len(rows)}", rows), (f"top {len(top)}", top)):
            for metric, tag in (("box tests", "box"), ("composite cost", "cost")):
                out.append(
                    f"| {short} | {subset_name} | {metric} | {summary(subset, f'red_{tag}_log_vs_uniform')} "
                    f"| {summary(subset, f'red_{tag}_log_vs_tuned', False)} |"
                )
    out += ["", "Where the uniform family's winner sits relative to the band:", "",
            "| Mesh | winners outside the band | mean band | log candidates single-leaf |",
            "| --- | --- | --- | --- |"]
    for key, _, short, poses in MESHES:
        rows = data[key]
        outside = sum(
            1
            for r in rows
            if float(r["depth_t"]) < float(r["band_tmin"]) or float(r["depth_t"]) > float(r["band_tmax"])
        )
        log_degenerate = sum(int(x) for x in values(rows, "degenerate_depthlog"))
        out.append(
            f"| {short} | {outside} of {poses} | t in [{mean(rows, 'band_tmin'):.3f}, "
            f"{mean(rows, 'band_tmax'):.3f}] | {log_degenerate} |"
        )
    log_beats_tuned = [
        short
        for key, _, short, _ in MESHES
        if statistics.fmean(values(data[key], "red_cost_log_vs_tuned")) > 0.0
    ]
    out += [
        "",
        "Mean composite cost of the log band vs the best world axis is positive on: "
        + (", ".join(log_beats_tuned) if log_beats_tuned else "no mesh")
        + ".",
        "",
    ]
    return out


def section_verdict(data: dict[str, list[dict]]) -> list[str]:
    out = [
        "## 5. Verdict",
        "",
        "**Does any view-aligned root plane beat the best world-axis root plane on any real mesh",
        "in this repository?** The best world-axis root plane = the `tuned` family winner.",
        "",
    ]
    positive_total = 0
    cells_total = 0
    for key, _, short, _ in MESHES:
        rows = data[key]
        cells = tuned_cells(rows)
        positive = [c for c in cells if c[3] > 0.0]
        positive_total += len(positive)
        cells_total += len(cells)
        head = "NO" if not positive else f"YES in {len(positive)} of {len(cells)} cells"
        line = (
            f"* **{short}: {head}.** All poses: box tests {summary(rows, 'red_box_vs_tuned', False)}, "
            f"{wins(rows, 'red_box_vs_tuned')}/{len(rows)} pose wins; composite cost "
            f"{summary(rows, 'red_cost_vs_tuned', False)}, {wins(rows, 'red_cost_vs_tuned')}/{len(rows)} pose wins."
        )
        if positive:
            line += " Positive: " + "; ".join(f"{c[0]} {c[1]} {c[2]} {pct(c[3])}" for c in positive) + "."
        out.append(line)
    out.append("")
    if positive_total == 0:
        out += [
            f"**Final answer.** No. All {cells_total} mean and median cells of the matrix are negative:",
            "no view-aligned root plane beats the best world-axis root plane on any of the three",
            "meshes, on box tests or on composite cost.",
        ]
    else:
        out += [
            f"**Final answer.** {positive_total} of {cells_total} mean and median cells are positive;",
            "they are listed per mesh above. Check them against the guard table in section 3.",
        ]
    median_cells = sum(
        1
        for key, _, _, _ in MESHES
        for tag in ("box", "cost")
        if statistics.fmean(values(data[key], f"red_{tag}_vs_median")) > 0.0
    )
    out += [
        f"Against the fixed t = 0.5 median axis, {median_cells} of 6 all-poses means (3 meshes x 2",
        "metrics) favour the view-aligned root.",
        "",
    ]
    return out


def build(data: dict[str, list[dict]]) -> str:
    out = [
        "# Report: view-aligned ROOT planes vs world-axis ROOT planes on real meshes",
        "",
        "> Generated by `tools/docs/build_view_depth_root_plane_report.py` from",
        "> `view_depth_root_plane_report.csv`, which the CTest `bunny_view_depth_headroom` rewrites",
        "> on every run. Do not edit by hand; rerun the script.",
        ">",
        "> Backlog entry `view-depth-report-md-restatement`. An earlier hand-assembled version",
        "> quoted numbers from before the builder fix, including a \"+8.646 % stacked-plates cell\"",
        "> and \"−4.13 % vs the median axis\". Those figures are withdrawn; older tracker entries",
        "> that quote them describe that earlier version (see git history of this file).",
        "",
        "**Sign convention (every percentage in this document):**",
        "reduction = `(baseline - view-aligned) / baseline x 100`. **Positive = view-aligned better.**",
        "Every percentage names the metric it was measured on: *box tests* or *composite cost*.",
        "All numbers are reported, not gated by any CHECK.",
        "",
        "---",
        "",
    ]
    out += section_methodology(data)
    out += [
        "---",
        "",
        "## 2. Per-mesh results",
        "",
        "All means are over poses with a complete, valid family set.",
        "",
    ]
    for i, (key, name, _, _) in enumerate(MESHES, start=1):
        out += section_mesh(i, key, name, data[key])
    out += ["---", ""] + diagnosis(data) + ["---", ""] + section_log(data) + ["---", ""]
    out += section_verdict(data)
    out += [
        "---",
        "",
        "## 6. Reproducing",
        "",
        "```",
        "ctest --test-dir build -C Release -R bunny_view_depth_headroom --output-on-failure",
        "python tools/docs/build_view_depth_root_plane_report.py",
        "```",
        "",
    ]
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--out", type=Path, default=DEFAULT_MD)
    parser.add_argument("--check", action="store_true", help="compare with --out instead of writing it")
    args = parser.parse_args()
    try:
        text = build(load(args.csv))
    except (BadCsv, KeyError, ValueError) as exc:
        print(f"view_depth_report: bad CSV: {exc}", file=sys.stderr)
        return 2
    if args.check:
        current = args.out.read_text(encoding="utf-8").replace("\r\n", "\n") if args.out.exists() else ""
        if current != text:
            print(f"view_depth_report: {args.out} differs from the CSV; rerun this script", file=sys.stderr)
            return 1
        print("view_depth_report: report matches the CSV")
        return 0
    with args.out.open("w", encoding="utf-8", newline="\r\n") as fh:
        fh.write(text)
    print(f"view_depth_report: wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
