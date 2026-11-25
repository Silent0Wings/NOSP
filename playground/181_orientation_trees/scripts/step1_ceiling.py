"""Idea 181, step 1 of the plan: the CPU count-only ceiling check.

Runs the tool (build-variants/x181/bin/nosp_x181_orient_trees.exe --step1) once per mesh, with a timeout and a stall
watch, then writes the record: step1_ceiling.json and step1_ceiling.md, plus the tool's pictures as PNG.
No GPU, nothing timed: box tests and triangle tests are counted. Counted tests are not time; this is a ceiling
check, not a result, and it is never a verdict (no verdict.json is written).

  tools/training/.venv/Scripts/python.exe -B playground/181_orientation_trees/scripts/step1_ceiling.py
      [--held N]          fewer held-out views (cut views, never meshes)
      [--report-only]     rebuild the record from the tool's files already in the output folder
      [--out DIR]         another output folder (tests)
      [--config FILE]     another settings file (tests; mesh paths in it may be absolute)
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

import ceiling_math as cm

IDEA = "181_orientation_trees"
REPO = Path(__file__).resolve().parents[3]
CONFIG = Path(__file__).resolve().parents[1] / "configs" / "orient.json"
DEFAULT_OUT = REPO / "playground" / "_output" / IDEA / "step1_ceiling"

# (label in the record, arm, child order): the rows of the per-n table, in reading order.
ARM_ROWS = [
    ("orientation trees, stored order (the design)", "ot", "stored"),
    ("orientation trees, nearest-first order", "ot", "nearest"),
    ("ablation (a): seen set only, plain rule", "seen_plain", "nearest"),
    ("ablation (b): whole mesh, direction-aware rule", "whole_dir", "nearest"),
    ("stored order alone (B2's own tree, reordered)", "b2_reordered", "stored"),
    ("seen set only, plain rule, stored order", "seen_plain", "stored"),
    ("whole mesh, direction-aware rule, stored order", "whole_dir", "stored"),
]
LIMIT_ROWS = [
    ("limit: this view's own seen set, plain rule", "limit_seen_plain", "nearest"),
    ("limit: whole mesh, this view's own weights", "limit_whole_dir", "nearest"),
    ("limit: both, nearest-first order", "limit_ot", "nearest"),
    ("limit: both, stored order", "limit_ot", "stored"),
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def run_watched(cmd: List[str], log: Path, timeout_s: float, stall_s: float) -> None:
    """Runs the command with its output in `log`. Kills it and raises when it runs longer than timeout_s or writes
    nothing for stall_s."""
    with open(log, "wb") as out:
        proc = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, cwd=str(REPO))
        start = last_change = time.monotonic()
        last_size = 0
        try:
            while proc.poll() is None:
                time.sleep(1.0)
                now = time.monotonic()
                size = log.stat().st_size
                if size != last_size:
                    last_size, last_change = size, now
                if now - start > timeout_s:
                    raise TimeoutError(f"the tool ran longer than {timeout_s:.0f} s; stopped (log: {log})")
                if now - last_change > stall_s:
                    raise TimeoutError(f"the tool wrote nothing for {stall_s:.0f} s; stopped as stalled (log: {log})")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    if proc.returncode != 0:
        tail = log.read_text(encoding="utf-8", errors="replace")[-2000:]
        raise RuntimeError(f"the tool ended with exit code {proc.returncode}:\n{tail}")


def read_csv(path: Path) -> List[Dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def summarise(name: str, out: Path, cfg: Dict) -> Dict:
    """Everything the record says about one mesh, from the tool's three files."""
    views = read_csv(out / f"{name}_views.csv")
    regions = read_csv(out / f"{name}_regions.csv")
    tool = json.loads((out / f"{name}_summary.json").read_text(encoding="utf-8"))
    triangles = int(tool["triangles"])
    base_name = cm.pick_baseline(views)
    base = cm.select(views, 0, base_name, "nearest")
    result: Dict = {"mesh": name, "triangles": triangles, "views": len(base), "baseline": base_name,
                    "tool_seconds": tool["total_seconds"], "settings": tool["settings"], "baselines": {}, "per_n": {}}
    for b in cm.BASELINES:
        sel = cm.select(views, 0, b, "nearest")
        result["baselines"][b] = {"vs_baseline": cm.ratio_stats(sel, base), "per_ray": cm.per_ray(sel),
                                  "tree": tool["baselines"][b], "wrong": cm.wrong_pixels(sel)}
    b2_bytes = tool["baselines"]["b2"]["nodes"] * cm.NODE_BYTES + tool["baselines"]["b2"]["ids"] * cm.ID_BYTES
    result["b2_tree_bytes"] = b2_bytes
    result["triangle_bytes_shared"] = tool["triangle_bytes_shared"]
    timing = {int(p["n"]): p for p in tool["per_n"]}
    for n in cfg["n_sweep"]:
        arms = {}
        for _, arm, order in ARM_ROWS:
            sel = cm.select(views, n, arm, order)
            arms[f"{arm}/{order}"] = {**cm.ratio_stats(sel, base), "per_ray": cm.per_ray(sel), "wrong": cm.wrong_pixels(sel)}
        mem = cm.memory(regions, n, "ot")
        design = cm.select(views, n, "ot", "stored")
        result["per_n"][n] = {
            "arms": arms,
            "missing_triangles": cm.missing_triangles(design),
            "wrong_by_border": cm.wrong_by_border(design, cfg["band_deg"]),
            "ceiling_pct": cm.ceiling_pct(arms),
            "seen": cm.seen_stats(regions, n, triangles),
            "memory_ot": mem,
            "memory_ot_vs_one_b2_tree": mem["bytes"] / b2_bytes,
            "memory_whole_dir": cm.memory(regions, n, "whole_dir"),
            "spacing_deg": timing[n]["spacing_deg"], "margin_deg": timing[n]["margin_deg"],
            "seen_set_seconds": timing[n]["seen_set_seconds"], "seen_set_rays": timing[n]["seen_set_rays"],
        }
    limit = {}
    for _, arm, order in LIMIT_ROWS:
        sel = cm.select(views, -1, arm, order)
        if sel:
            limit[f"{arm}/{order}"] = cm.ratio_stats(sel, {v: base[v] for v in sel})
            result["limit_views"] = len(sel)
    result["limit"] = limit
    return result


def fmt_ratio(stats: Dict) -> str:
    return f"{cm.gain_pct(stats['median']):+.1f} % ({cm.gain_pct(stats['max']):+.1f} to {cm.gain_pct(stats['min']):+.1f})"


def render(results: Dict) -> str:
    cfg = results["config"]
    L: List[str] = []
    L += ["# Idea 181, step 1: the counted ceiling of n orientation trees", "",
          f"Written {results['written_utc']} by `scripts/step1_ceiling.py`. CPU only, no GPU, nothing timed.", "",
          "**This is a ceiling check, not a result.** It counts box tests and triangle tests per camera ray. Counted tests",
          "are not time: the gate (option A, confirmed by the owner 2026-11-25) is GPU frame time, which is not measured here.",
          "A gain is a drop in counted tests against the better of the two whole-mesh baselines, in % (+ is fewer tests).",
          "Each cell is the median over the held-out views, with the worst and the best view in brackets.", ""]
    stop = results["early_stop"]
    L += ["## The answer", ""]
    for name, c in results["ceilings_pct"].items():
        L.append(f"- {name}: counted ceiling at n = {cfg['ceiling_n']}: **{c:+.1f} %** "
                 f"(limit with one tree per view and no margin: {results['limit_pct'][name]:+.1f} %).")
    L.append(f"- Early stop of the plan (ceiling under {cfg['early_stop_pct']:.0f} % on every mesh of this run): "
             + ("**YES, STOP.** The owner decides: gate option D (measurement only) or resting the idea."
                if stop else "**no**; the plan's next step may start."))
    L.append("")
    for name, r in results["meshes"].items():
        L += [f"## {name} ({r['triangles']} triangles, {r['views']} held-out views)", ""]
        L += ["### Baselines (one whole-mesh tree)", "",
              "| tree | box tests per ray | triangle tests per ray | tests against the better baseline | nodes | id entries | build |",
              "|---|---|---|---|---|---|---|"]
        labels = {"b1_bins8": "B1 tinybvh BuildHQ, 8 bins (its default)", "b1_bins32": "B1 tinybvh BuildHQ, 32 bins",
                  "b2": "B2 our builder, plain rule, cutting"}
        for b in cm.BASELINES:
            x = r["baselines"][b]
            pr = x["per_ray"]
            mark = " **(the baseline)**" if b == r["baseline"] else ""
            L.append(f"| {labels[b]}{mark} | {pr['box']['median']:.2f} ({pr['box']['min']:.2f} to {pr['box']['max']:.2f}) "
                     f"| {pr['tri']['median']:.2f} ({pr['tri']['min']:.2f} to {pr['tri']['max']:.2f}) "
                     f"| {fmt_ratio(x['vs_baseline']['total'])} | {x['tree']['nodes']} | {x['tree']['ids']} | {x['tree']['build_ms']:.0f} ms |")
        L.append("")
        for n, p in r["per_n"].items():
            seen = p["seen"]
            L += [f"### n = {n} (regions {seen['regions']}, spacing {p['spacing_deg']:.1f} degrees, build margin {p['margin_deg']:.1f} degrees)", "",
                  "| tree set | all tests | box tests | triangle tests | box per ray | triangle per ray |", "|---|---|---|---|---|---|"]
            for label, arm, order in ARM_ROWS:
                a = p["arms"][f"{arm}/{order}"]
                L.append(f"| {label} | {fmt_ratio(a['total'])} | {cm.gain_pct(a['box']['median']):+.1f} % | {cm.gain_pct(a['tri']['median']):+.1f} % "
                         f"| {a['per_ray']['box']['median']:.2f} | {a['per_ray']['tri']['median']:.2f} |")
            w = p["arms"]["ot/stored"]["wrong"]
            wb, mt = p["wrong_by_border"], p["missing_triangles"]
            m = p["memory_ot"]
            L += ["",
                  f"- Triangles kept per region tree: {seen['kept_share_pct']['median']:.0f} % of the mesh "
                  f"({seen['kept_share_pct']['min']:.0f} to {seen['kept_share_pct']['max']:.0f} %); the safety ring adds {seen['ring_added_mean']:.0f} per region; "
                  f"seen from the nearest but not the farthest distance or the reverse: {seen['near_far_differ_pct']['median']:.0f} % of the seen set.",
                  f"- Memory: {m['nodes_per_tree_mean']:.0f} nodes per tree ({m['nodes_per_tree_min']} to {m['nodes_per_tree_max']}), "
                  f"{m['nodes_total']} nodes and {m['ids_total']} id entries in all = {m['bytes'] / 1e6:.2f} MB, "
                  f"{p['memory_ot_vs_one_b2_tree']:.1f} times one whole-mesh tree; the triangles ({r['triangle_bytes_shared'] / 1e6:.2f} MB) are shared.",
                  f"- Build: {m['build_ms_total'] / 1000:.1f} s for the {m['trees']} trees ({m['build_ms_per_tree_mean']:.0f} ms each, one thread each); "
                  f"seen sets {p['seen_set_seconds']:.0f} s on {r['settings']['threads']} threads ({p['seen_set_rays'] / 1e6:.0f} million rays, CPU).",
                  f"- Wrongly missing pixels on held-out views (reported only): {w['wrong']} of {w['covered']} mesh pixels = {w['share_pct']:.4f} %, "
                  f"in {w['views_with_wrong']} of {w['views']} views; worst view {w['worst_view']}: {w['worst_view_share_pct']:.3f} %. "
                  f"Views within {cfg['band_deg']:.0f} degrees of a region border ({wb['near_border']['views']} views): {wb['near_border']['share_pct']:.4f} %; "
                  f"the other views: {wb['inside']['share_pct']:.4f} %.",
                  f"- Wrongly missing triangles on held-out views (reported only): {mt['missing']} of {mt['visible']} shown triangles = {mt['share_pct']:.3f} %, "
                  f"in {mt['views_with_missing']} of {mt['views']} views; most in one view: {mt['worst_view_missing']} (view {mt['worst_view']}).", ""]
        if r["limit"]:
            L += [f"### The limit (one tree per held-out view, built from that view's own rays; no stored set can drop more; {r['limit_views']} views)", "",
                  "| tree | all tests | box tests | triangle tests |", "|---|---|---|---|"]
            for label, arm, order in LIMIT_ROWS:
                a = r["limit"][f"{arm}/{order}"]
                L.append(f"| {label} | {fmt_ratio(a['total'])} | {cm.gain_pct(a['box']['median']):+.1f} % | {cm.gain_pct(a['tri']['median']):+.1f} % |")
            L.append("")
    L += ["## How it was counted", "",
          f"- Regions: n directions on the sphere ({', '.join(str(n) for n in cfg['n_sweep'])}); a view belongs to the nearest one.",
          f"- Seen set of a region: {cfg['build_views_per_region']} build directions inside the region widened by the margin, each at "
          f"{len(cfg['distances_radii'])} distances ({', '.join(str(d) for d in cfg['distances_radii'])} radii), {cfg['seen_res']} x {cfg['seen_res']} rays "
          "framed on the mesh, traced on the CPU through the whole-mesh tree; a triangle hit by any ray is kept, plus its front-facing neighbours.",
          "- Builder: one code path for every tree (B2, region trees, ablations): binned object splits and spatial splits with true triangle "
          "cutting, the cheaper kept. Plain rule: box surface area. Direction-aware rule: box area as seen along the region's rays.",
          "- Walk: closest hit; 1 box test for the root, 2 per interior node entered, 1 triangle test per leaf entry. "
          "Nearest-first order enters the nearer child box first; stored order always enters child 0 (stored nearer to the region's camera).",
          f"- Held-out views: random directions (seed {cfg['seed_held']}), the distances cycled, {cfg['held_out_res']} x {cfg['held_out_res']} rays, "
          f"field of view {cfg['fov_deg']:.0f} degrees; every ray of the frame is counted, also those that miss the mesh.",
          "- The ceiling is the better of the two child orders of the full method at the stated n.", ""]
    return "\n".join(L)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Idea 181 step 1: the CPU count-only ceiling check.")
    ap.add_argument("--held", type=int, default=None)
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--config", type=Path, default=CONFIG)
    args = ap.parse_args(argv)
    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    if args.held is not None:
        cfg["held_out_views"] = args.held
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    tool = REPO / cfg["tool"]
    if not args.report_only:
        if not tool.is_file():
            print(f"[181] tool not built: {tool} (run playground\\{IDEA}\\cpp\\build_tool.bat)")
            return 2
        for name, mesh in cfg["meshes"].items():
            cmd = [str(tool), "--step1", "--mesh", str(REPO / mesh), "--name", name, "--out", str(out),
                   "--n-list", ",".join(str(n) for n in cfg["n_sweep"]), "--k", str(cfg["build_views_per_region"]),
                   "--dists", ",".join(str(d) for d in cfg["distances_radii"]), "--seen-res", str(cfg["seen_res"]),
                   "--held", str(cfg["held_out_views"]), "--held-res", str(cfg["held_out_res"]), "--fov", str(cfg["fov_deg"]),
                   "--band-deg", str(cfg["band_deg"]), "--threads", str(cfg["threads"]), "--bins", str(cfg["bins"]),
                   "--ref-slack", str(cfg["ref_slack"]), "--seed-held", str(cfg["seed_held"]), "--shots-n", str(cfg["ceiling_n"])]
            if cfg.get("limit_views"):
                cmd += ["--limit-views", str(cfg["limit_views"])]
            print(f"[181] {name}: running the tool (timeout {cfg['timeout_s']} s, stall watch {cfg['stall_s']} s)", flush=True)
            for old in out.glob(f"{name}_shot_*.png"):   # pictures of an earlier run would pass for this one's
                old.unlink()
            started = time.monotonic()
            run_watched(cmd, out / f"{name}_tool.log", cfg["timeout_s"], cfg["stall_s"])
            print(f"[181] {name}: done in {time.monotonic() - started:.0f} s", flush=True)
    shots = []
    from PIL import Image  # the venv's Pillow; only the picture conversion needs it
    for ppm in sorted(out.glob("*_shot_*.ppm")):
        png = ppm.with_suffix(".png")
        with Image.open(ppm) as im:
            im.save(png)
        ppm.unlink()
    shots = sorted(p.name for p in out.glob("*_shot_*.png"))

    meshes = {name: summarise(name, out, cfg) for name in cfg["meshes"]}
    ceilings = {name: r["per_n"][cfg["ceiling_n"]]["ceiling_pct"] for name, r in meshes.items()}
    limits = {name: max((cm.gain_pct(v["total"]["median"]) for v in r["limit"].values()), default=float("nan"))
              for name, r in meshes.items()}
    results = {
        "idea": IDEA, "step": 1,
        "what": "CPU count-only ceiling check: counted box and triangle tests. Not time, not a verdict.",
        "written_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "config": cfg,
        "tool_sha256": sha256(tool) if tool.is_file() else None,
        "mesh_sha256": {name: sha256(REPO / mesh) for name, mesh in cfg["meshes"].items()},
        "ceilings_pct": ceilings,
        "limit_pct": limits,
        "early_stop": cm.early_stop(ceilings, cfg["early_stop_pct"]),
        "smallest_n_within_1_point": {name: cm.smallest_n_within({n: r["per_n"][n]["ceiling_pct"] for n in cfg["n_sweep"]})
                                      for name, r in meshes.items()},
        "shots": shots,
        "meshes": meshes,
    }
    (out / "step1_ceiling.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    with open(out / "step1_ceiling.md", "w", encoding="utf-8", newline="\n") as f:
        f.write(render(results))
    for name, c in ceilings.items():
        print(f"[181] {name}: counted ceiling at n = {cfg['ceiling_n']}: {c:+.2f} % (per-view limit {limits[name]:+.2f} %)")
    print(f"[181] early stop (under {cfg['early_stop_pct']} % on every mesh): {'YES' if results['early_stop'] else 'no'}")
    print(f"[181] record: {out / 'step1_ceiling.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
