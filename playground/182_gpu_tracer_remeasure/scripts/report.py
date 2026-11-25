"""Idea 182: the report's tables. Measured numbers in, markdown out; nothing is computed here but formatting, the
per-arm cost breakdown (quantiles of the tool's samples) and the per-winner verdict rows.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

import gate_math as G
import timing_rule as T

BREAKDOWN_STAGES = (
    ("upload", "tree upload (two buffer writes + glFinish), per tree, outside the frame"),
    ("dispatch", "traversal dispatch (GPU timer query around the one dispatch)"),
    ("submit", "host submit (root uniform + query + dispatch call)"),
    ("barrier", "memory barrier (host call; no timed frame has one)"),
    ("readback", "picture read-back (no timed frame has one)"),
    ("stream", "dispatch, same tree back to back (per frame)"),
    ("else", "everything else: the glFinish before each timed frame (measurement only)"),
)


def fmt(x: Optional[float], digits: int = 1) -> str:
    return "n/a" if x is None or not math.isfinite(float(x)) else f"{float(x):.{digits}f}"


def pct(ratio: Optional[float]) -> str:
    """A ratio as a plain percentage: 0.97 -> '3.0 % faster'."""
    if ratio is None or not math.isfinite(float(ratio)):
        return "n/a"
    d = (1.0 - float(ratio)) * 100.0
    return f"{abs(d):.1f} % {'faster' if d >= 0 else 'slower'}"


def breakdown(arm: str, layout: str, size: Tuple[int, int], time_rows: Sequence[Mapping[str, Any]],
              samples: Sequence[Mapping[str, Any]], trees: Sequence[Mapping[str, str]],
              count_rows: Sequence[Mapping[str, str]]) -> Dict[str, Any]:
    """One arm's cost per stage in microseconds (p50, p95, p99), its box and triangle tests per ray from the counting
    build, and its trees' sizes. Every number is read from the tool's files."""
    w, h = size
    mine = [r for r in time_rows if r["arm"] == arm and r["layout"] == layout and (r["width"], r["height"]) == (w, h)]
    smp = [s for s in samples if s["arm"] == arm and s["layout"] == layout and (s["width"], s["height"]) == (w, h)]
    traced = {r["traced"] for r in mine}
    tr = [t for t in trees if t["tree"] in traced and t["status"] == "ok"]
    stages = {
        "upload": T.quantiles_us([float(t[f"{layout}_upload_ns"]) for t in tr]),
        "dispatch": T.quantiles_us([s["gpu_ns"] for s in smp]),
        "submit": T.quantiles_us([s["submit_ns"] for s in smp]),
        "barrier": T.quantiles_us([r["barrier_ns"] for r in mine]),
        "readback": T.quantiles_us([r["readback_ns"] for r in mine]),
        "stream": T.quantiles_us([r["stream_ns"] for r in mine]),
        "else": T.quantiles_us([s["finish_ns"] for s in smp]),
    }
    cnt = [c for c in count_rows if c["arm"] == arm and c["layout"] == layout]
    box = np.array([float(c["gpu_box"]) / float(c["rays"]) for c in cnt]) if cnt else np.array([])
    tri = np.array([float(c["gpu_tri"]) / float(c["rays"]) for c in cnt]) if cnt else np.array([])
    q = lambda a: {"p50": float(np.quantile(a, 0.5)), "p95": float(np.quantile(a, 0.95)), "p99": float(np.quantile(a, 0.99))} \
        if a.size else {"p50": None, "p95": None, "p99": None}  # noqa: E731
    return {"arm": arm, "layout": layout, "width": w, "height": h, "stages_us": stages,
            "box_tests_per_ray": q(box), "tri_tests_per_ray": q(tri),
            "tree_bytes_median": float(np.median([float(t[f"{layout}_bytes"]) for t in tr])) if tr else None,
            "build_ms_median": float(np.median([float(t["build_ns"]) for t in tr])) / 1e6 if tr else None,
            "per_megaray_us": G.per_megaray_us(stages["dispatch"]["p50"], w, h),
            "switch_us": G.switch_us(stages["dispatch"]["p50"], stages["stream"]["p50"]),
            "frames": len(smp), "trees": len(tr)}


def breakdown_table(title: str, rows: Sequence[Mapping[str, Any]]) -> List[str]:
    """The mandatory cost breakdown: one block per arm, one line per stage, microseconds."""
    L = [f"### Cost breakdown: {title}", "",
         "Microseconds. No timed frame has a read-back, a barrier or a sync inside it; the barrier, read-back and "
         "back-to-back rows are separate samples taken after the timed rounds. Test counts come from the counting "
         "build (never timed), on the winners' 64 x 64 ray grid.", "",
         "| arm | layout | size | stage | p50 | p95 | p99 | samples |", "|---|---|---|---|---:|---:|---:|---:|"]
    for b in rows:
        size = f"{b['width']} x {b['height']}"
        for key, text in BREAKDOWN_STAGES:
            s = b["stages_us"][key]
            L.append(f"| {b['arm']} | {b['layout']} | {size} | {text} | {fmt(s['p50'])} | {fmt(s['p95'])} | {fmt(s['p99'])} | {s['n']} |")
        for key, text in (("box_tests_per_ray", "box tests per ray (count)"), ("tri_tests_per_ray", "triangle tests per ray (count)")):
            s = b[key]
            L.append(f"| {b['arm']} | {b['layout']} | 64 x 64 grid | {text} | {fmt(s['p50'], 2)} | {fmt(s['p95'], 2)} | {fmt(s['p99'], 2)} | |")
        L.append(f"| {b['arm']} | {b['layout']} | {size} | GPU time per million rays (from the dispatch p50) | {fmt(b['per_megaray_us'])} | | | |")
        L.append(f"| {b['arm']} | {b['layout']} | {size} | a frame after a tree switch minus a back-to-back frame | {fmt(b['switch_us'])} | | | |")
        kb = None if b["tree_bytes_median"] is None else b["tree_bytes_median"] / 1024.0
        L.append(f"| {b['arm']} | {b['layout']} | | tree on the GPU, KiB (median) / CPU build, ms (median) | {fmt(kb)} | {fmt(b['build_ms_median'], 2)} | | {b['trees']} trees |")
    return L + [""]


def winner_row(winner: str, what: str, recorded: Optional[float], recorded_what: str, mesh_ratios: Sequence[Mapping[str, Any]],
               resamples: int, seed: int) -> Dict[str, Any]:
    """One row of the verdict table. One mesh: its ratio and range. Several meshes: the median of the meshes' ratios
    with a 95 % bootstrap range over the meshes, and the count of meshes by label."""
    usable = [m for m in mesh_ratios if math.isfinite(m["ratio"])]
    if not usable:
        return {"winner": winner, "what": what, "recorded": recorded, "recorded_what": recorded_what, "label": "not feasible",
                "ratio": None, "lower": None, "upper": None, "meshes": 0, "by_label": {}}
    if len(usable) == 1:
        m = usable[0]
        ratio, lower, upper = m["ratio"], m["lower"], m["upper"]
    else:
        r = np.array([m["ratio"] for m in usable])
        draws = T.split_bootstrap_draws(len(usable), resamples, seed)
        meds = np.median(r[draws], axis=1)
        ratio, lower, upper = float(np.median(r)), float(np.quantile(meds, 0.025)), float(np.quantile(meds, 0.975))
    labels = [G.verdict_label(m["lower"], m["upper"], m["ratio"], m.get("recorded")) for m in usable]
    return {"winner": winner, "what": what, "recorded": recorded, "recorded_what": recorded_what,
            "label": G.verdict_label(lower, upper, ratio, recorded), "ratio": ratio, "lower": lower, "upper": upper,
            "meshes": len(usable), "by_label": G.count_labels(labels)}


def verdict_table(rows: Sequence[Mapping[str, Any]], not_feasible: Mapping[str, str]) -> List[str]:
    L = ["## Verdict table: does each winner's recorded gain hold on the GPU?", "",
         "Ratios are the winner's tree over its baseline (below 1 = faster), GPU frame time at 1920 x 1080 with the 95 % "
         "range. holds: the range's upper end is below 1. shrinks: it holds, but the gain is under half the recorded one. "
         "gone: the range contains 1. reverses: the lower end is above 1. The winners' own verdicts stay as recorded.", "",
         "| winner | compared | recorded (CPU) | on the GPU | range | result | meshes |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["ratio"] is None:
            L.append(f"| {r['winner']} | {r['what']} | {pct(r['recorded'])} ({r['recorded_what']}) | n/a | n/a | not feasible | 0 |")
            continue
        per = ", ".join(f"{n} {k}" for k, n in r["by_label"].items() if n) if r["meshes"] > 1 else "1"
        L.append(f"| {r['winner']} | {r['what']} | {pct(r['recorded'])} ({r['recorded_what']}) | {pct(r['ratio'])} | "
                 f"{r['lower']:.4f} to {r['upper']:.4f} | **{r['label']}** | {per} |")
    for winner, why in sorted(not_feasible.items()):
        L.append(f"| {winner} | | | n/a | n/a | not feasible | {why} |")
    return L + [""]


def unit_table(title: str, rows: Sequence[Mapping[str, Any]]) -> List[str]:
    """Per mesh and arm: recorded ratio beside the GPU ratio at the timed size, and the 64 x 64 ratio beside it."""
    L = [f"### {title}", "",
         "| mesh | arm / baseline | recorded | GPU 1920 x 1080 | range | GPU 64 x 64 (reported) | result | A/A |",
         "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['mesh']} | {r['arm']} / {r['base']} | {fmt(r.get('recorded'), 4)} | {fmt(r['ratio'], 4)} | "
                 f"{fmt(r['lower'], 4)} to {fmt(r['upper'], 4)} | {fmt(r.get('ratio_small'), 4)} | {r['label']} | {fmt(r['aa_ratio'], 5)} |")
    return L + [""]
