"""Idea 171 step 1d: tabulate the untimed hole report (tool mode hole_report).

Reads the per-arm CSVs written by the tool (one row per frame and kept object), checks the parts columns against idea
167's stats pass for the same path and seed, and writes the tables to hole_report.md. Holes are reported only.
Times nothing: the report pass reads pixels back and the numbers here are picture quality, not speed.

Usage: python hole_report_tables.py <report_dir> <stats_dir> <out_md>
  report_dir  playground/_output/171_scene_visibility_caches_fixed/hole_report  (the tool's CSVs, prefix S10_<path>_seed1337)
  stats_dir   playground/_output/167_scene_visibility_caches/full/04_timing/runs  (read only, 167's stats files)
  out_md      playground/_output/171_scene_visibility_caches_fixed/hole_report/hole_report.md
"""
import csv
import math
import os
import sys

# (label, report file prefix, 167 stats file for the same path and seed 1337)
PATHS = [
    ("walk-through (mix_1)", "S10_walk_mix1_seed1337", "S10_walk_through_mix_1_seed1337.stats.csv"),
    ("slow (slow_5)", "S10_slow5_seed1337", "S10_slow_slow_5_seed1337.stats.csv"),
    ("in-place (inplace_9)", "S10_inplace9_seed1337", "S10_in_place_inplace_9_seed1337.stats.csv"),
]
ARMS = ["v3", "onion4"]

BANDS = {
    "distance (object radii)": ("distance_radii", [(None, 2, "below 2"), (2, 5, "2-5"), (5, 10, "5-10"),
                                                    (10, 20, "10-20"), (20, None, "above 20")]),
    "elevation of the camera (degrees, object frame)": ("elevation_deg", [(None, 0, "below 0"), (0, 15, "0-15"),
                                                                          (15, 30, "15-30"), (30, 60, "30-60"),
                                                                          (60, None, "above 60")]),
    "off-axis angle (degrees)": ("offaxis_deg", [(0, 10, "0-10"), (10, 20, "10-20"), (20, 40, "20-40"),
                                                  (40, None, "above 40")]),
}


def read_rows(path):
    rows = []
    with open(path, encoding="utf-8") as fh:
        lines = [ln for ln in fh if not ln.startswith("#")]
    reader = csv.DictReader(lines)
    for r in reader:
        out = {"mesh": r["mesh"], "frame": int(r["frame"]), "object": int(r["object"])}
        for key in ("distance_radii", "elevation_deg", "offaxis_deg"):
            out[key] = float(r[key])
        for key in ("visible_parts", "wrongly_hidden_parts", "visible_pixels_alone", "wrongly_hidden_pixels_alone",
                    "visible_pixels_neighbours", "wrongly_hidden_pixels_neighbours", "parts_drawn", "triangles_drawn",
                    "visible_pixels_world_alone", "wrongly_hidden_pixels_world_alone"):
            out[key] = float(r[key])
        rows.append(out)
    return rows


def read_stats(path):
    """167's stats file: arm -> (reference parts per frame, wrongly hidden parts per frame, frames)."""
    out = {}
    with open(path, encoding="utf-8") as fh:
        lines = [ln for ln in fh if not ln.startswith("#")]
    for r in csv.DictReader(lines):
        if r["arm"] in ARMS:
            out[r["arm"]] = (float(r["reference_parts_per_frame"]), float(r["wrongly_hidden_parts_per_frame"]),
                             int(r["frames"]))
    return out


def share(num, den):
    return 100.0 * num / den if den > 0 else float("nan")


def fmt(x):
    return "n/a" if x != x else f"{x:.2f}"


def sums(rows):
    keys = ["visible_parts", "wrongly_hidden_parts", "visible_pixels_alone", "wrongly_hidden_pixels_alone",
            "visible_pixels_neighbours", "wrongly_hidden_pixels_neighbours", "visible_pixels_world_alone",
            "wrongly_hidden_pixels_world_alone"]
    s = {k: sum(r[k] for r in rows) for k in keys}
    s["rows"] = len(rows)
    s["rows_visible"] = sum(1 for r in rows if r["visible_parts"] > 0)
    return s


def headline(s):
    return (share(s["wrongly_hidden_parts"], s["visible_parts"]),
            share(s["wrongly_hidden_pixels_alone"], s["visible_pixels_alone"]),
            share(s["wrongly_hidden_pixels_neighbours"], s["visible_pixels_neighbours"]))


def band_table(rows, field, bands, total_hidden_nb, total_visible_nb):
    lines = ["| band | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | "
             "share of all visible px (with neighbours) | share of all hidden px (with neighbours) |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for lo, hi, label in bands:
        sel = [r for r in rows if (lo is None or r[field] >= lo) and (hi is None or r[field] < hi)]
        s = sums(sel)
        hp, ha, hn = headline(s)
        lines.append(f"| {label} | {s['rows']} ({s['rows_visible']}) | {fmt(hp)} | {fmt(ha)} | {fmt(hn)} | "
                     f"{fmt(share(s['visible_pixels_neighbours'], total_visible_nb))} | "
                     f"{fmt(share(s['wrongly_hidden_pixels_neighbours'], total_hidden_nb))} |")
    return lines


def mesh_table(rows, total_hidden_nb, total_visible_nb):
    names = sorted({r["mesh"] for r in rows})
    lines = ["| mesh | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | "
             "share of all visible px (with neighbours) | share of all hidden px (with neighbours) |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for name in names:
        s = sums([r for r in rows if r["mesh"] == name])
        hp, ha, hn = headline(s)
        lines.append(f"| {name} | {s['rows']} ({s['rows_visible']}) | {fmt(hp)} | {fmt(ha)} | {fmt(hn)} | "
                     f"{fmt(share(s['visible_pixels_neighbours'], total_visible_nb))} | "
                     f"{fmt(share(s['wrongly_hidden_pixels_neighbours'], total_hidden_nb))} |")
    return lines


def main():
    report_dir, stats_dir, out_md = sys.argv[1], sys.argv[2], sys.argv[3]
    data = {}
    check_lines = ["| path | arm | parts hole % (this report) | parts hole % (167 stats pass) | difference (points) | "
                   "result |", "|---|---|---:|---:|---:|---|"]
    ok_all = True
    for label, prefix, stats_name in PATHS:
        stats = read_stats(os.path.join(stats_dir, stats_name))
        for arm in ARMS:
            rows = read_rows(os.path.join(report_dir, f"{prefix}_{arm}.csv"))
            data[(label, arm)] = rows
            s = sums(rows)
            mine = share(s["wrongly_hidden_parts"], s["visible_parts"])
            ref, hid, frames = stats[arm]
            theirs = share(hid, ref)
            diff = abs(mine - theirs)
            ok = diff <= 0.5
            ok_all = ok_all and ok
            check_lines.append(f"| {label} | {arm} | {fmt(mine)} | {fmt(theirs)} | {fmt(diff)} | "
                               f"{'OK' if ok else 'DIFFERS'} |")

    head = ["| path | arm | object-frames (visible) | hole % parts | hole % pixels alone | hole % pixels with neighbours | "
            "pixels covered by neighbours (% of world-camera alone) |",
            "|---|---|---:|---:|---:|---:|---:|"]
    for label, _, _ in PATHS:
        for arm in ARMS:
            s = sums(data[(label, arm)])
            hp, ha, hn = headline(s)
            cover = 100.0 * (1.0 - s["visible_pixels_neighbours"] / s["visible_pixels_world_alone"])                 if s["visible_pixels_world_alone"] > 0 else float("nan")
            head.append(f"| {label} | {arm} | {s['rows']} ({s['rows_visible']}) | {fmt(hp)} | {fmt(ha)} | {fmt(hn)} | "
                        f"{fmt(cover)} |")

    lines = ["# Idea 171 hole report (step 1b, 1c): S10, seed 1337, first 128 frames", "",
             "Untimed. Holes = wrongly hidden parts or pixels, reported only, never a criterion. Pixel holes use the",
             "exact per-object reference (167's). 'Alone' = the object drawn by itself, object-frame camera (167's",
             "reference). 'With neighbours' = the object's front pixels with the whole scene's depth in front of it",
             "(world camera). The 'parts' columns use the alone reference, as 167 does.", "",
             "## Self-check against idea 167's stats pass (parts columns, same path, seed 1337)", ""]
    lines += check_lines
    lines += ["", f"Self-check: {'all within 0.5 points' if ok_all else 'NOT all within 0.5 points'}.", "",
              "NOTE, fault found and fixed in this copy (audit 171, 2026-11-19): the cull read the part table from",
              "whatever buffer was last bound at binding 0, so a cache arm's commands could describe another mesh's",
              "parts. Idea 167's stats pass and the timing run used that wrong binding. This report uses the fixed",
              "tool; the parts columns differ from 167's stats pass by design (see the audit file). The pixel columns",
              "agree with a GPU coverage count of the arm's own draw (the last column of the CSVs).", "",
              "## Headline per path and arm", ""]
    lines += head

    for arm in ARMS:
        all_rows = []
        for label, _, _ in PATHS:
            all_rows += data[(label, arm)]
        total = sums(all_rows)
        hidden_nb, visible_nb = total["wrongly_hidden_pixels_neighbours"], total["visible_pixels_neighbours"]
        lines += ["", f"## Arm {arm}, the three paths pooled", "",
                  f"Pooled headline: hole % parts {fmt(headline(total)[0])}, pixels alone {fmt(headline(total)[1])}, "
                  f"pixels with neighbours {fmt(headline(total)[2])}.", ""]
        for name, (field, bands) in BANDS.items():
            lines += [f"### {arm}: by {name}", ""]
            lines += band_table(all_rows, field, bands, hidden_nb, visible_nb)
            lines.append("")
        lines += [f"### {arm}: by mesh", ""]
        lines += mesh_table(all_rows, hidden_nb, visible_nb)
        lines.append("")

    for label, _, _ in PATHS:
        lines += ["", f"## Path {label}: by distance and by off-axis angle, both arms", ""]
        for arm in ARMS:
            rows = data[(label, arm)]
            s = sums(rows)
            lines.append(f"Arm {arm}: total pixel holes with neighbours "
                         f"{fmt(share(s['wrongly_hidden_pixels_neighbours'], s['visible_pixels_neighbours']))} %, "
                         f"parts {fmt(share(s['wrongly_hidden_parts'], s['visible_parts']))} %.")
            lines.append("")
            lines += band_table(rows, "distance_radii", BANDS["distance (object radii)"][1],
                                s["wrongly_hidden_pixels_neighbours"], s["visible_pixels_neighbours"])
            lines.append("")
            lines += band_table(rows, "offaxis_deg", BANDS["off-axis angle (degrees)"][1],
                                s["wrongly_hidden_pixels_neighbours"], s["visible_pixels_neighbours"])
            lines.append("")

    os.makedirs(os.path.dirname(out_md), exist_ok=True)
    with open(out_md, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"wrote {out_md}; self-check {'OK' if ok_all else 'DIFFERS'}")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
