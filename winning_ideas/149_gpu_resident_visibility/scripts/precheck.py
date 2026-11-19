"""
Idea 149: the pre-check the owner asked to see before he fixes the gate. Not a flow stage and never a verdict: it runs the
tool's precheck mode (no network) on one mesh per tier, three times, and writes precheck/precheck.json and .md.

Per tier, GPU time per frame by timer queries (the same camera paths, warm-up and rounds for every arm):
  the live culls alone (frustum, back-face, occlusion with its pyramid, all three), the pyramid build alone,
  the indirect draw after culling, the whole-mesh draw, the live baseline's whole frame,
  our path with an empty model, and our path with a 100 % cache hit,
  the cull share of the baseline's frame, the room to win, and the run-to-run noise of the baseline.

    tools/training/.venv/Scripts/python.exe playground/149_gpu_resident_visibility/scripts/precheck.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import visibility_core as V  # noqa: E402

CFG = json.loads((IDEA / "configs" / "gpu_resident_visibility.json").read_text(encoding="utf-8"))
PRE = CFG["precheck"]
ARMS = ("whole", "live", "live_b", "cull_f", "cull_b", "cull_o", "cull_fbo", "pyr", "drawlist", "empty", "v4_hit")


def run_once(mesh: str, info: Dict[str, Any], out: Path, order_seed: int) -> Dict[str, Any]:
    rows = info["cap_far_rows"]
    picked = [rows[i] for i in np.linspace(0, len(rows) - 1, int(PRE["views"])).round().astype(int)]
    out.mkdir(parents=True, exist_ok=True)
    rows_file = out / "rows.txt"
    rows_file.write_text("".join(f"{r}\n" for r in picked), encoding="utf-8")
    poses = REPO / CFG["source"]["idea95_root"] / "05_costs" / mesh / "poses.csv"
    prefix = out / f"run{order_seed}"
    args = [str(REPO / CFG["tool"]), "--mode", "precheck", *info["mesh_args"], "--max-group", str(CFG["max_group"]),
            "--poses", str(poses), "--rows", str(rows_file), "--rig", ",".join(f"{v:.9g}" for v in info["rig_centre"]),
            "--unit", f"{info['unit_radius']:.9g}", "--out", str(prefix), "--frames", str(PRE["frames"]),
            "--path-amp", str(CFG["path_amp_deg"]), "--warmup", str(PRE["warmup"]), "--repeats", str(PRE["repeats"]),
            "--order-seed", str(order_seed), "--hiz-base", str(CFG["hiz_base"]), "--hiz-levels", str(CFG["hiz_levels"]),
            "--zone-deg", str(CFG["zone_deg"]), "--audit-stride", str(CFG["audit_stride"])]
    proc = subprocess.run(args, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"{mesh}: the tool failed ({proc.returncode}): {proc.stderr[-400:]}")
    header, _, rows_csv = V.read_time_csv(Path(f"{prefix}_time.csv"))
    means = {}
    for arm in ARMS:
        cold, warm = V.column(rows_csv, arm, picked, "cold_ns"), V.column(rows_csv, arm, picked, "warm_ns")
        means[arm] = float(np.mean(0.5 * (cold + warm)))
    frames = V.column(rows_csv, "live", picked, "audited_frames")
    parts = float(header["parts"])
    return {"ns": means, "renderer": header["renderer"], "parts": int(parts), "triangles": int(header["triangles"]),
            "live_kept_share": float(np.sum(V.column(rows_csv, "live", picked, "kept_parts")) / np.sum(frames) / parts),
            "stored_list_kept_share": float(np.sum(V.column(rows_csv, "drawlist", picked, "kept_parts")) / np.sum(frames) / parts),
            "visible_share": float(np.sum(V.column(rows_csv, "live", picked, "visible_parts")) / np.sum(frames) / parts),
            "live_holes": float(np.sum(V.column(rows_csv, "live", picked, "holes_cold") + V.column(rows_csv, "live", picked, "holes_warm")))}


def main() -> int:
    state = json.loads((REPO / CFG["source"]["idea101_root"] / "state.json").read_text(encoding="utf-8"))
    meshes = state["stages"]["source"]["outputs"]["meshes"]
    out_dir = IDEA / "precheck"
    work = out_dir / "raw"
    t0 = time.perf_counter()
    result: Dict[str, Any] = {"note": "indicative; the main session re-measures on a quiet machine", "settings": PRE,
                              "tiers": {}}
    for mesh in PRE["meshes"]:
        info = meshes[mesh]
        runs = [run_once(mesh, info, work / mesh, seed) for seed in PRE["order_seeds"]]
        ns = {arm: [r["ns"][arm] for r in runs] for arm in ARMS}
        med = {arm: float(np.median(v)) for arm, v in ns.items()}
        live = med["live"]
        tier = {
            "mesh": mesh, "tier": info["tier"], "parts": runs[0]["parts"], "triangles": runs[0]["triangles"],
            "renderer": runs[0]["renderer"],
            "us_per_frame_median_of_runs": {arm: round(v / 1000.0, 2) for arm, v in med.items()},
            "us_per_frame_runs": {arm: [round(x / 1000.0, 2) for x in v] for arm, v in ns.items()},
            "live_culls_ms": round(med["cull_fbo"] / 1e6, 5), "draw_after_culling_ms": round(med["drawlist"] / 1e6, 5),
            "whole_mesh_ms": round(med["whole"] / 1e6, 5), "live_frame_ms": round(live / 1e6, 5),
            "our_overhead_empty_model_ms": round(med["empty"] / 1e6, 5),
            "our_overhead_full_hit_ms": round(med["v4_hit"] / 1e6, 5),
            "cull_share_of_live_frame_pct": round(100.0 * (live - med["drawlist"]) / live, 1),
            "room_stored_list_pct": round(100.0 * (1.0 - med["drawlist"] / live), 1),
            "room_v4_full_hit_pct": round(100.0 * (1.0 - med["v4_hit"] / live), 1),
            "whole_vs_live_pct": round(100.0 * (1.0 - med["whole"] / live), 1),
            "noise_live_spread_pct": round(100.0 * (max(ns["live"]) - min(ns["live"])) / live, 1),
            "aa_live_b_over_live_runs": [round(b / a, 4) for a, b in zip(ns["live"], ns["live_b"])],
            "live_kept_share_pct": round(100.0 * float(np.mean([r["live_kept_share"] for r in runs])), 1),
            "stored_list_kept_share_pct": round(100.0 * float(np.mean([r["stored_list_kept_share"] for r in runs])), 1),
            "truly_visible_share_pct": round(100.0 * float(np.mean([r["visible_share"] for r in runs])), 1),
            "live_holes_total": float(np.sum([r["live_holes"] for r in runs])),
        }
        result["tiers"][info["tier"]] = tier
        print(f"{mesh}: live {live / 1000:.1f} us, whole {med['whole'] / 1000:.1f} us, draw after culling "
              f"{med['drawlist'] / 1000:.1f} us, room {tier['room_stored_list_pct']} % / {tier['room_v4_full_hit_pct']} %")
    result["seconds"] = round(time.perf_counter() - t0, 1)
    out_dir.mkdir(exist_ok=True)
    (out_dir / "precheck.json").write_text(json.dumps(result, indent=1), encoding="utf-8")

    lines = ["# Idea 149 - pre-check (indicative)", "",
             "Measured by `scripts/precheck.py` with the tool's `precheck` mode: no network, one mesh per tier, "
             f"{PRE['views']} held-out views, each a camera path of {PRE['frames']} frames out and back, "
             f"{PRE['repeats']} timed rounds after {PRE['warmup']} warm-up, repeated {len(PRE['order_seeds'])} times. GPU "
             "time by timer queries, microseconds per frame, median of the runs. The main session re-measures on a quiet "
             "machine; these numbers only show the order of magnitude.", "",
             "| tier (mesh) | parts | frustum | back-face | occlusion (test + pyramid) | all three culls | pyramid alone | "
             "draw after culling | live baseline frame | whole mesh, one draw | ours, empty model | ours, 100 % hit |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name, t in result["tiers"].items():
        u = t["us_per_frame_median_of_runs"]
        lines.append(f"| {name} ({t['mesh']}) | {t['parts']} | {u['cull_f']} | {u['cull_b']} | {u['cull_o']} | {u['cull_fbo']} | "
                     f"{u['pyr']} | {u['drawlist']} | {u['live']} | {u['whole']} | {u['empty']} | {u['v4_hit']} |")
    lines += ["", "| tier | cull share of the baseline frame | room with a stored list (V2, V3 on a hit) | room for V4 on a "
              "100 % hit | whole mesh against the baseline | baseline spread over the runs | A/A (live_b / live) per run |",
              "|---|---:|---:|---:|---|---:|---|"]
    for name, t in result["tiers"].items():
        lines.append(f"| {name} | {t['cull_share_of_live_frame_pct']} % | {t['room_stored_list_pct']} % | "
                     f"{t['room_v4_full_hit_pct']} % | whole mesh {V.pct(1.0 - t['whole_vs_live_pct'] / 100.0)} | "
                     f"{t['noise_live_spread_pct']} % | {', '.join(str(x) for x in t['aa_live_b_over_live_runs'])} |")
    lines += ["", "| tier | parts the baseline draws | parts in a stored list (the baseline answer at the path start) | parts truly "
              "visible (exact, by pixels) | baseline holes |", "|---|---:|---:|---:|---:|"]
    for name, t in result["tiers"].items():
        lines.append(f"| {name} | {t['live_kept_share_pct']} % | {t['stored_list_kept_share_pct']} % | "
                     f"{t['truly_visible_share_pct']} % | {t['live_holes_total']:.0f} |")
    lines += ["", "How to read it:", "",
              "- Room = how much faster than the live baseline a frame is when the cull work is gone and the same list is "
              "drawn. A network that hides more parts than the exact tests can go below it; a wrong network costs holes.",
              "- \"Ours, empty model\" draws every part through the indirect list, so it shows the fixed cost of the pass "
              "plus the cost of an indirect draw with one command per part.",
              "- A tier where the room is below the baseline spread cannot be decided by this measurement.",
              f"- Whole run: {result['seconds']} s.", ""]
    (out_dir / "precheck.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"written: {out_dir / 'precheck.md'} ({result['seconds']} s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
