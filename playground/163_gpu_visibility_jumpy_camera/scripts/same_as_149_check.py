"""
Idea 163 self-check: on one mesh, the copy of idea 149's tool (this idea's build) gives the same hit counts and kept lists
as idea 149's pinned tool, with idea 149's own triangle path. Three runs of the same arms on the same views:

    A  idea 149's pinned tool, its own triangle path (--path-amp)            the reference
    B  this idea's tool, its own triangle path (--path-amp)                   must equal A
    C  this idea's tool, the same path written by --dump-path, read back as   must equal A
       --path-file

The compared columns are counts and kept lists (net runs, pyramid builds, audited frames, kept, visible and hole
counts), not times. Times are not compared: the run is a count check, with one warm-up round and one timed round.
Output: a JSON report in --out (default: the scratch folder given on the command line). Exit 0 when all counts match.

Usage: tools/training/.venv/Scripts/python.exe playground/163_gpu_visibility_jumpy_camera/scripts/same_as_149_check.py \
           --out <folder>  [--mesh T100k_1] [--views 2]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import jumpy_core as J  # noqa: E402


def run_tool(cmd: List[str], log: Path) -> None:
    """Run one tool call, its output into the log; ValueError-free: a non-zero exit stops the check."""
    import subprocess
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    log.write_text((proc.stdout or "") + (proc.stderr or ""), encoding="utf-8")
    if proc.returncode != 0:
        raise SystemExit(f"tool exited {proc.returncode}: see {log}")

CFG = json.loads((IDEA / "configs" / "gpu_visibility_jumpy_camera.json").read_text(encoding="utf-8"))
COUNT_COLUMNS = ("net_runs_cold", "net_runs_warm", "pyr_builds_cold", "pyr_builds_warm", "audited_frames", "kept_parts",
                 "visible_parts", "visible_px", "holes_cold", "holes_warm", "hole_px_cold", "hole_px_warm", "false_keeps")


def _state_source(mesh: str) -> Dict[str, Any]:
    state = json.loads((REPO / CFG["source"]["idea101_root"] / "state.json").read_text(encoding="utf-8"))
    return state["stages"]["source"]["outputs"]["meshes"][mesh]


def _counts(time_csv: Path, views: List[int]) -> Dict[str, List[float]]:
    _, _, rows = J.read_time_csv(time_csv)
    out: Dict[str, List[float]] = {}
    for arm in ("live", "v2", "v3"):
        for col in COUNT_COLUMNS:
            out[f"{arm}.{col}"] = [float(x) for x in J.column(rows, arm, views, col)]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--mesh", default="T100k_1")
    ap.add_argument("--views", type=int, default=2)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    src = _state_source(a.mesh)
    cap = [int(v) for v in src["cap_far_rows"]]
    pick = np.linspace(0, len(cap) - 1, a.views).round().astype(int).tolist()
    views = [cap[i] for i in pick]
    rows_file = a.out / "rows.txt"
    rows_file.write_text("".join(f"{v}\n" for v in views), encoding="utf-8")
    poses = REPO / CFG["source"]["idea95_root"] / "05_costs" / a.mesh / "poses.csv"
    weights = REPO / CFG["weights_149"][a.mesh]["path"]
    frames = int(CFG["frames"])
    common = [*src["mesh_args"], "--max-group", str(int(CFG["max_group"])),
              "--rig", ",".join(f"{v:.9g}" for v in src["rig_centre"]), "--unit", f"{float(src['unit_radius']):.9g}",
              "--width", str(int(CFG["width"])), "--height", str(int(CFG["height"])),
              "--hiz-base", str(int(CFG["hiz_base"])), "--hiz-levels", str(int(CFG["hiz_levels"])),
              "--mode", "time", "--poses", str(poses), "--rows", str(rows_file),
              "--frames", str(frames), "--warmup", "0", "--repeats", "1", "--order-seed", str(int(CFG["order_seed"])),
              "--zone-deg", str(CFG["zone_deg"]), "--shells-per-octave", str(CFG["shells_per_octave"]),
              "--slots", str(int(CFG["slots"])), "--verify-every", str(int(CFG["verify_every"])),
              "--verify-mod", str(int(CFG["verify_mod"])), "--fallback-limit", str(int(CFG["fallback_limit"])),
              "--warm-cycles", "1", "--audit-stride", str(int(CFG["audit_stride"])),
              "--arm", "live=live", "--arm", f"v2=v2:{weights}", "--arm", f"v3=v3:{weights}"]
    tool149 = REPO / CFG["frozen_tool"]
    tool163 = REPO / CFG["tool"]
    if J.file_sha256(tool149) != CFG["frozen_tool_sha256"] or J.file_sha256(tool163) != CFG["tool_sha256"]:
        raise SystemExit("a tool does not match its pin; build this idea's tool or check the pins")

    run_tool([str(tool149), *common, "--path-amp", str(CFG["path_amp_deg"]), "--out", str(a.out / "a149")], a.out / "a149.log")
    run_tool([str(tool163), *common, "--path-amp", str(CFG["path_amp_deg"]), "--out", str(a.out / "b163")], a.out / "b163.log")
    dump = a.out / "path149.csv"
    t0 = time.perf_counter()
    run_tool([str(tool163), *common, "--path-amp", str(CFG["path_amp_deg"]), "--dump-path", str(dump), "--out", str(a.out / "dump")], a.out / "dump.log")
    startup_seconds = time.perf_counter() - t0  # the tool's start-up (window, scene), no timing: the estimate uses it
    J.read_path_file(dump, frames)  # the dump is a valid path file
    run_tool([str(tool163), *common, "--path-file", str(dump),
              "--out", str(a.out / "c163")], a.out / "c163.log")

    ref = _counts(Path(f"{a.out / 'a149'}_time.csv"), views)
    result = {"mesh": a.mesh, "views": views, "frames": frames, "columns": sorted(ref), "mismatches": {}}
    for name in ("b163", "c163"):
        got = _counts(Path(f"{a.out / name}_time.csv"), views)
        bad = {k: {"149": ref[k], name: got[k]} for k in ref if not np.array_equal(np.asarray(ref[k]), np.asarray(got[k]))}
        result["mismatches"][name] = bad
    result["same_as_149"] = all(not v for v in result["mismatches"].values())
    result["startup_seconds"] = round(startup_seconds, 3)
    result["sample"] = {k: ref[k] for k in ("live.kept_parts", "v2.net_runs_cold", "v3.net_runs_cold", "v3.holes_cold")}
    (a.out / "same_as_149.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps({"same_as_149": result["same_as_149"], "columns": len(result["columns"]), "views": views}))
    return 0 if result["same_as_149"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
