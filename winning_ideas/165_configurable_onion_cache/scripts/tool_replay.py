"""Idea 165: replay the tool's camera path through scripts/onion_rule.py and compare the counts with the tool.

The tool writes <out>_eyes.csv (the rig, the unit and every frame's eye of every view) and <out>_onion.csv (network
runs, outer-layer hits and comparisons per view and arm, cold and warm pass). This replays the same eyes through the
rule with the same settings: a view's cold pass, then its warm pass on the same path, the cache reset per view (view
protocol) or kept across views (tour protocol). The counts must match.

usage: python tool_replay.py --eyes OUT_eyes.csv --onion OUT_onion.csv --anchors K --search linear|bucket
       [--store ring|lru] [--protocol view|tour] [--zone-deg 2] [--shells-per-octave 2]
       [--outer-zone-deg 4 --outer-refresh 16]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

import onion_rule as R  # noqa: E402


def read_eyes(path):
    """Returns (rig, unit, [(view, [eye, ...]), ...]) in file order."""
    rig = unit = None
    views = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("# rig"):
                parts = line.split()
                rig = np.array([float(parts[2]), float(parts[3]), float(parts[4])])
                unit = float(parts[6])
            elif line.startswith("view,") or line.startswith("#") or not line.strip():
                continue
            else:
                v, _, x, y, z = line.strip().split(",")
                if not views or views[-1][0] != int(v):
                    views.append((int(v), []))
                views[-1][1].append(np.array([float(x), float(y), float(z)]))
    if rig is None:
        raise ValueError("eyes file has no rig line")
    return rig, unit, views


def read_tool_counts(path):
    """Per view: (cold_runs, warm_runs, cold_outer, warm_outer, cold_cmp, warm_cmp) of the onion arm rows."""
    out = []
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            out.append(dict(view=int(row["view"]), cold_runs=int(row["cold_runs"]), warm_runs=int(float(row["warm_runs"])),
                            cold_outer=int(row["cold_outer_hits"]), warm_outer=int(float(row["warm_outer_hits"])),
                            cold_cmp=int(row["cold_comparisons"]), warm_cmp=int(float(row["warm_comparisons"]))))
    return out


def replay(rig, unit, views, cfg: R.OnionConfig, arithmetic: str = "float32"):
    """The rule on the tool's paths: cold pass, then warm pass on the same path (the tool's warm cycle of 1)."""
    cache = R.OnionCache(cfg, rig, unit, arithmetic)  # float32: the tool's zone arithmetic (149's InsideBall)
    results = []
    counter = 0  # the decision index: from 0 per view (view protocol) or running across views (tour)
    for view, path in views:
        if cfg.protocol == "per_view":
            cache.reset()
            counter = 0
        row = {"view": view}
        for name, eyes in (("cold", path), ("warm", path)):
            runs = outer = cmp_ = 0
            for e in eyes:
                out = cache.step(e, counter)
                counter += 1
                runs += out["runs"]
                outer += int(out["layer"] == "outer")
                cmp_ += out["comparisons"]
            row[f"{name}_runs"], row[f"{name}_outer"], row[f"{name}_cmp"] = runs, outer, cmp_
        results.append(row)
    return results


def compare(tool_rows, py_rows):
    """Row by row: the tool's counts equal the rule's counts. Returns (all_equal, list of differing fields)."""
    diffs = []
    if len(tool_rows) != len(py_rows):
        return False, [("rows", len(tool_rows), len(py_rows))]
    for t, p in zip(tool_rows, py_rows):
        for a, b in (("cold_runs", "cold_runs"), ("warm_runs", "warm_runs"), ("cold_outer", "cold_outer"),
                     ("warm_outer", "warm_outer"), ("cold_cmp", "cold_cmp"), ("warm_cmp", "warm_cmp")):
            if t[a] != p[b]:
                diffs.append((t["view"], a, t[a], p[b]))
    return len(diffs) == 0, diffs


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--eyes", required=True)
    ap.add_argument("--onion", required=True)
    ap.add_argument("--anchors", type=int, required=True)
    ap.add_argument("--search", choices=["linear", "bucket"], default="linear")
    ap.add_argument("--store", choices=["ring", "lru"], default="ring")
    ap.add_argument("--protocol", choices=["view", "tour"], default="view")
    ap.add_argument("--zone-deg", type=float, default=2.0)
    ap.add_argument("--shells-per-octave", type=float, default=2.0)
    ap.add_argument("--outer-zone-deg", type=float, default=None)
    ap.add_argument("--outer-refresh", type=int, default=None)
    ap.add_argument("--arithmetic", choices=["float32", "float64"], default="float32")
    a = ap.parse_args(argv)
    cfg = R.OnionConfig(K=a.anchors, zone_deg=a.zone_deg, shells_per_octave=a.shells_per_octave,
                        search="bucketed" if a.search == "bucket" else "linear", store=a.store,
                        protocol="per_view" if a.protocol == "view" else "tour",
                        outer_zone_deg=a.outer_zone_deg, outer_refresh=a.outer_refresh)
    rig, unit, views = read_eyes(a.eyes)
    tool = read_tool_counts(a.onion)
    py = replay(rig, unit, views, cfg, a.arithmetic)
    same, diffs = compare(tool, py)
    summary = {"settings": cfg.to_dict(), "views": len(py), "frames_per_view": len(views[0][1]) if views else 0,
               "equal": same, "differences": diffs[:20], "difference_count": len(diffs)}
    print(json.dumps(summary, indent=1, sort_keys=True))
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
