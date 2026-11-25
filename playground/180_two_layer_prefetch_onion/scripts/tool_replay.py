"""Idea 180: replay the tool's camera paths through scripts/two_layer_rule.py and compare the counts with the tool.

The tool (time mode) writes <out>_eyes.csv (the rig, the unit and every frame's eye of every view) and <out>_two.csv
(per view and two-layer arm: layer-1 network runs, prefetches, part ranges, spare hits, retired-anchor hits, wasted
prefetches, switch-offs and zone tests, cold and warm pass). This replays the same eyes through the rule with the same
settings: the cache reset per view, the cold pass, then the warm pass (the path `warm_cycles` times; the tool reports
the warm counts per cycle). The counts must match; a difference at a zone edge is float32 rounding (numpy's arccos
against the C runtime's), which idea 165 saw as well, and is reported, not hidden.

usage: python tool_replay.py --eyes OUT_eyes.csv --two OUT_two.csv --arm NAME --mode arc2|arc|pf158|off [--anchors K]
       [--zone-deg 2] [--shells-per-octave 2] [--store ring|lru] [--lead 2] [--split 1] [--share 0.25] [--margin 0.1]
       [--accel 1] [--keep-retired 1] [--pf-ahead 3] [--sleep-window 64] [--sleep-min 8] [--sleep-frames 64]
       [--warm-cycles 1]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from typing import Any, Dict, List, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

import paths as PA  # noqa: E402
import two_layer_rule as R  # noqa: E402

FIELDS = ("runs", "prefetch", "prefetch_chunks", "spare_hits", "retired_hits", "wasted", "sleeps", "comparisons")


def read_tool_counts(path, arm: str) -> List[Dict[str, Any]]:
    """The rows of one arm in <out>_two.csv, in file order; the last copy of a view wins (the flow primes the first)."""
    by_view: Dict[int, Dict[str, Any]] = {}
    order: List[int] = []
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["arm"] != arm:
                continue
            v = int(row["view"])
            if v not in by_view:
                order.append(v)
            rec: Dict[str, Any] = {"view": v}
            for k in FIELDS:
                rec[f"cold_{k}"] = float(row[f"cold_{k}"])
                rec[f"warm_{k}"] = float(row[f"warm_{k}"])
            by_view[v] = rec
    return [by_view[v] for v in order]


def replay(rig, unit: float, views: List[Tuple[int, np.ndarray]], cfg: R.TwoLayerConfig, warm_cycles: int = 1,
           arithmetic: str = "float32") -> List[Dict[str, Any]]:
    """The rule on the tool's paths. The eyes are rounded to float32 first: that is what the tool holds."""
    seen = set()
    out = []
    for view, eyes in views:
        if view in seen:   # the priming copy of the first view
            out = [r for r in out if r["view"] != view]
        seen.add(view)
        e32 = np.asarray(eyes, np.float32).astype(np.float64)
        cache = R.TwoLayerCache(cfg, np.asarray(rig, np.float32).astype(np.float64), unit, arithmetic)
        counter = 0
        row: Dict[str, Any] = {"view": view}
        for name, cycles in (("cold", 1), ("warm", warm_cycles)):
            tot = dict.fromkeys(FIELDS, 0.0)
            wasted0, sleeps0 = cache.wasted, cache.sleeps
            for _ in range(cycles):
                for e in e32:
                    r = cache.step(e, counter)
                    counter += 1
                    tot["runs"] += r["runs"]
                    tot["prefetch"] += r["prefetch_started"]
                    tot["prefetch_chunks"] += r["prefetch_started"] if cfg.mode == "arc2" else int(r["prefetch_work"] > 0)
                    tot["spare_hits"] += int(r["spare_hit"])
                    tot["retired_hits"] += int(r["retired_hit"])
                    tot["comparisons"] += r["comparisons"]
            tot["wasted"] = cache.wasted - wasted0
            tot["sleeps"] = cache.sleeps - sleeps0
            for k in FIELDS:
                row[f"{name}_{k}"] = tot[k] / cycles
        out.append(row)
    return out


def compare(tool_rows, py_rows, tolerance: float = 1e-9):
    """Row by row. Returns (all_equal, differences as (view, field, tool, rule))."""
    if len(tool_rows) != len(py_rows):
        return False, [("rows", "count", len(tool_rows), len(py_rows))]
    diffs = []
    for t, p in zip(tool_rows, py_rows):
        if t["view"] != p["view"]:
            diffs.append((t["view"], "view", t["view"], p["view"]))
            continue
        for part in ("cold", "warm"):
            for k in FIELDS:
                key = f"{part}_{k}"
                if abs(t[key] - p[key]) > tolerance:
                    diffs.append((t["view"], key, t[key], p[key]))
    return len(diffs) == 0, diffs


def config_from_args(a) -> R.TwoLayerConfig:
    return R.TwoLayerConfig(K=a.anchors, zone_deg=a.zone_deg, shells_per_octave=a.shells_per_octave, store=a.store,
                            mode=a.mode, lead=a.lead, split=a.split, share=a.share, margin=a.margin,
                            use_accel=bool(a.accel), keep_retired=bool(a.keep_retired), ahead_158=a.pf_ahead,
                            window=a.sleep_window, min_outcomes=a.sleep_min, sleep_frames=a.sleep_frames,
                            **(dict(miss_ahead=bool(a.miss_ahead), wide_steps=a.wide_steps, zone_max_deg=a.zone_max_deg, chain=a.chain,
                                    chain_frames=a.chain_frames, same_frame=bool(a.same_frame), retire_miss=bool(a.retire_miss))
                               if a.mode == "arc2" else {}))


def add_setting_args(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--mode", choices=list(R.MODES), required=True)
    ap.add_argument("--anchors", type=int, default=1)
    ap.add_argument("--zone-deg", type=float, default=2.0)
    ap.add_argument("--shells-per-octave", type=float, default=2.0)
    ap.add_argument("--store", choices=list(R.STORES), default="ring")
    ap.add_argument("--lead", type=int, default=2)
    ap.add_argument("--split", type=int, default=1)
    ap.add_argument("--share", type=float, default=0.25)
    ap.add_argument("--margin", type=float, default=0.10)
    ap.add_argument("--accel", type=int, default=1)
    ap.add_argument("--keep-retired", type=int, default=1)
    ap.add_argument("--pf-ahead", type=int, default=3)
    ap.add_argument("--sleep-window", type=int, default=64)
    ap.add_argument("--sleep-min", type=int, default=8)
    ap.add_argument("--sleep-frames", type=int, default=64)
    ap.add_argument("--miss-ahead", type=int, default=0)       # mode arc2 only, as the tool's arguments
    ap.add_argument("--wide-steps", type=int, default=0)
    ap.add_argument("--zone-max-deg", type=float, default=4.0)
    ap.add_argument("--chain", type=int, default=1)
    ap.add_argument("--chain-frames", type=int, default=8)
    ap.add_argument("--same-frame", type=int, default=0)
    ap.add_argument("--retire-miss", type=int, default=0)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--eyes", required=True)
    ap.add_argument("--two", required=True)
    ap.add_argument("--arm", required=True)
    ap.add_argument("--warm-cycles", type=int, default=1)
    ap.add_argument("--arithmetic", choices=["float32", "float64"], default="float32")
    add_setting_args(ap)
    a = ap.parse_args(argv)
    cfg = config_from_args(a)
    rig, unit, views = PA.read_eyes(a.eyes)
    tool = read_tool_counts(a.two, a.arm)
    py = replay(rig, unit, views, cfg, a.warm_cycles, a.arithmetic)
    same, diffs = compare(tool, py)
    print(json.dumps({"settings": cfg.to_dict(), "views": len(py), "frames_per_view": len(views[0][1]) if views else 0,
                      "equal": same, "differences": diffs[:20], "difference_count": len(diffs)}, indent=1, sort_keys=True))
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
