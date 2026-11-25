"""
Idea 186: pure helpers for the arm CSVs written by nosp_x186_dsb_gate0. No runs and no binaries.

A pooled improvement is 1 - sum(arm cost) / sum(static cost) over the (scene, face) rows, as in idea 34's Gate 0.
The reported numbers (arms, overfit gaps, builder and selection shares, the time table, the REVIEW note) never decide
the verdict.
"""
from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

ARMS = ("G", "R1", "R2", "C_LEAF", "C_ALL")
CONTROLS = ("C_LEAF", "C_ALL")
REVIEW_MARGIN = 0.01   # a pass whose margin over a control is under 1 point gets a REVIEW note
NUMERIC = ("static_pb_ray", "arm_pb_ray", "static_ps_ray", "arm_ps_ray", "static_pe_ray", "arm_pe_ray",
           "static_pe_cull", "arm_pe_cull")
PART_ORDER = ["scene assembly", "pose generation P_B", "pose generation P_S", "pose generation P_E", "static build",
              "static scoring", "candidate tree builds", "candidate scoring on P_S", "winner rebuild",
              "final scoring on P_B and P_S", "final scoring on P_E", "parity check"]


def read_rows(path: Path) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    with path.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            row: Dict[str, Any] = {"scene": r["scene"], "face": int(r["face"]), "winner": int(r["winner"]),
                                   "ties": int(r["ties"])}
            for k in NUMERIC:
                row[k] = float(r[k])
            out.append(row)
    return out


def read_times(path: Path) -> Dict[str, Dict[str, float]]:
    """part -> {"seconds": total over scenes, "calls": total}."""
    out: Dict[str, Dict[str, float]] = {}
    with path.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            e = out.setdefault(r["part"], {"seconds": 0.0, "calls": 0.0})
            e["seconds"] += float(r["seconds"])
            e["calls"] += float(r["calls"])
    return out


def pooled(rows: List[Dict[str, Any]], arm: str = "arm_pe_ray", static: str = "static_pe_ray") -> float:
    """1 - sum(arm) / sum(static): idea 34's pooling (ratio of sums). NaN when there is nothing to pool."""
    if not rows:
        return float("nan")
    s = sum(r[static] for r in rows)
    a = sum(r[arm] for r in rows)
    if not s > 0.0:
        return float("nan")
    return 1.0 - a / s


def per_scene(rows: List[Dict[str, Any]]) -> Dict[str, float]:
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(r["scene"], []).append(r)
    return {scene: pooled(g) for scene, g in sorted(groups.items())}


def overfit(rows: List[Dict[str, Any]]) -> Dict[str, float]:
    """The arm's own improvement on each pose set: the build set P_B, the select set P_S, the score set P_E."""
    return {"P_B": pooled(rows, "arm_pb_ray", "static_pb_ray"),
            "P_S": pooled(rows, "arm_ps_ray", "static_ps_ray"),
            "P_E": pooled(rows, "arm_pe_ray", "static_pe_ray")}


def review_note(gate_pooled: float, controls: Dict[str, float], passed: bool) -> str:
    """REVIEW only on a pass: G's margin over the best control under 1 point."""
    if not passed or not controls or not math.isfinite(gate_pooled):
        return ""
    best = max(controls, key=lambda k: controls[k])
    margin = gate_pooled - controls[best]
    if margin < REVIEW_MARGIN:
        return (f"REVIEW: the pass margin over {best} is {100.0 * margin:.2f} points, under 1 point; "
                f"a control reaches nearly the same gain, so the gain may not be directional")
    return ""


def _pct(x: float) -> str:
    return "n/a" if not math.isfinite(x) else f"{100.0 * x:.3f} %"


def time_table(times: Dict[str, Dict[str, Dict[str, float]]], wall: Dict[str, float]) -> List[str]:
    """Markdown lines: one row per part, per arm the seconds and the share of that arm's total."""
    arms = list(times)
    totals = {a: sum(e["seconds"] for e in times[a].values()) for a in arms}
    lines = ["## Time by part (wall time on 7 scene threads, reported only; no network, so no inference rows)", "",
             "| part | " + " | ".join(f"{a} seconds (share)" for a in arms) + " |",
             "|---|" + "---:|" * len(arms)]
    parts = [p for p in PART_ORDER if any(p in times[a] for a in arms)]
    parts += sorted({p for a in arms for p in times[a]} - set(parts))
    for p in parts:
        cells = []
        for a in arms:
            s = times[a].get(p, {}).get("seconds", 0.0)
            share = 100.0 * s / totals[a] if totals[a] > 0 else float("nan")
            cells.append(f"{s:.1f} ({share:.1f} %)")
        lines.append(f"| {p} | " + " | ".join(cells) + " |")
    lines.append("| total | " + " | ".join(f"{totals[a]:.1f}" for a in arms) + " |")
    if wall:
        lines += ["", "Stage wall times (this flow's own timer, seconds): " +
                  ", ".join(f"{k} {v:.1f}" for k, v in wall.items()) + "."]
    if "G" in times and totals.get("G", 0) > 0:
        largest = max(times["G"].items(), key=lambda kv: kv[1]["seconds"])
        lines += ["", f"The largest part of arm G is {largest[0]} "
                      f"({100.0 * largest[1]['seconds'] / totals['G']:.1f} % of its total)."]
    return lines


def build_summary(out_dir: Path, csvs: Dict[str, Path], times_csvs: Dict[str, Path], r0_pct: Optional[float],
                  passed: bool, mode: str, wall: Dict[str, float]) -> Dict[str, Any]:
    """Writes summary.md (reported, never gated) and returns the pooled values and the REVIEW note."""
    rows = {arm: read_rows(path) for arm, path in csvs.items()}
    times = {arm: read_times(path) for arm, path in times_csvs.items()}
    pooled_by_arm = {arm: pooled(r) for arm, r in rows.items()}
    controls = {c: pooled_by_arm[c] for c in CONTROLS if c in pooled_by_arm}
    review = review_note(pooled_by_arm.get("G", float("nan")), controls, passed)
    lines = [f"# idea 186 clean Gate 0 ({mode} run)", "",
             "Pooled P_E ray-composite improvement over static SAH, ratio of sums over (scene, face) rows.",
             "Only arm G is gated (5 %). The other rows are reported and never decide.", "",
             "| arm | pooled P_E | worst scene | best scene | overfit P_B | overfit P_S | overfit P_E | rows |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for arm in csvs:
        r = rows[arm]
        ps = per_scene(r)
        ov = overfit(r)
        worst = min(ps.values()) if ps else float("nan")
        best = max(ps.values()) if ps else float("nan")
        lines.append(f"| {arm} | {_pct(pooled_by_arm[arm])} | {_pct(worst)} | {_pct(best)} | {_pct(ov['P_B'])} | "
                     f"{_pct(ov['P_S'])} | {_pct(ov['P_E'])} | {len(r)} |")
    if r0_pct is not None:
        lines += ["", f"R0 (idea 34 as recorded, read only): {r0_pct:.3f} %."]
    if "G" in pooled_by_arm and "R1" in pooled_by_arm:
        lines.append(f"Builder share (G minus R1): {_pct(pooled_by_arm['G'] - pooled_by_arm['R1'])}.")
    if "R1" in pooled_by_arm and r0_pct is not None:
        lines.append(f"Selection share (R1 minus R0): {_pct(pooled_by_arm['R1'] - r0_pct / 100.0)}.")
    if review:
        lines += ["", review]
    lines += ["", "Under arm G, cold regions are split down to the leaf size even where SAH would stop.", ""]
    lines += time_table(times, wall)
    lines += ["", "## What this does not say", "",
              "- Counted work only: no millisecond gate, and memory is not measured here.",
              "- Nothing is trained. A pass says nothing about idea 34's model stages.",
              "- C_ALL picks its tree from the 15 Stage A candidates on the summed P_S cost; it is a control, not a tuned tree.",
              ""]
    (out_dir / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    return {"pooled": pooled_by_arm, "review": review, "summary": "summary.md",
            "per_scene": {arm: per_scene(rows[arm]) for arm in rows}}
