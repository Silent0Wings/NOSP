"""Idea 219 - the pilot: seconds per full frame on one scene, to decide 512 x 512 or 384 x 384 (decision 351).

Not a stage of the flow. Run it once, after the tool is built and before the full run, with the power plan on Turbo
and nothing else heavy running:

    python -B scripts/pilot_frame_time.py [--scene garden] [--res 512] [--frames 3]

It renders the six look views of the scene (the demo camera and five views round the orbit) with the full sort only:
one warm frame per view, then the timed frames. It prints the median seconds per frame and what to write into
configs/flow.json (res_switch.pilot_frame_s and res_switch.use_fallback). About 30 s. It writes one text file under
playground/_output/219_constant_splat_cutoff_real_scenes/pilot/ and changes nothing else.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Dict, List

IDEA = Path(__file__).resolve().parents[1]
for _p in (IDEA.parent / "_shared", Path(__file__).resolve().parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import scene_core as SC  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import power_guard  # type: ignore # noqa: E402

CFG = json.loads((IDEA / "configs" / "flow.json").read_text(encoding="utf-8"))
TIMEOUT_S = 600.0


def _vec(xs) -> str:
    return ",".join(f"{float(x):.9g}" for x in xs)


def main(argv: List[str]) -> int:
    ap = argparse.ArgumentParser(description="idea 219 pilot: seconds per full frame")
    ap.add_argument("--scene", default=CFG["res_switch"]["pilot_scene"])
    ap.add_argument("--res", type=int, default=int(CFG["res"]))
    ap.add_argument("--frames", type=int, default=3)
    a = ap.parse_args(argv)
    scenes: Dict[str, dict] = {s["name"]: s for s in [*CFG["scenes"], CFG["quick_scene"]]}
    if a.scene not in scenes:
        print(f"unknown scene {a.scene}; known: {', '.join(scenes)}")
        return 2
    sc = scenes[a.scene]
    tool = fc.REPO / CFG["tool"]
    if not tool.is_file():
        print(f"{CFG['tool']} is not built; build it with cpp/build_tool.bat")
        return 3
    plan = power_guard.check("full")
    print(f"power plan: {plan.get('plan')} ({plan.get('message')})")
    out_dir = fc.output_root(IDEA, "pilot")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"pilot_{a.scene}_{a.res}.txt"
    rd = CFG["decode_reading"]
    args = [str(tool), "--scene", str(fc.REPO / sc["file"]), "--res", str(a.res), "--look-at", _vec(sc["look_at"]),
            "--up", _vec(sc["up"]), "--demo-pos", _vec(sc["position"]), "--rot-order", rd["rot_order"],
            "--colour", rd["colour_bytes"], "--near-frac", f"{float(CFG['near_frac_of_demo_distance']):.9g}",
            "--max-keys", str(int(CFG["max_tile_keys_default"])), "--pilot-out", str(out_file),
            "--pilot-frames", str(a.frames)]
    try:
        proc = subprocess.run(args, cwd=str(fc.REPO), capture_output=True, text=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        print(f"the tool passed its {TIMEOUT_S:.0f} s limit and was killed")
        return 1
    sys.stdout.write(proc.stderr or "")
    if proc.returncode != 0:
        print(f"the tool ended with exit code {proc.returncode}")
        return 1
    values = dict(line.split("=", 1) for line in out_file.read_text(encoding="utf-8").splitlines() if "=" in line)
    frame_s = float(values["frame_s_median"])
    sw = CFG["res_switch"]
    choice = SC.res_choice(frame_s, float(sw["threshold_s"]), int(CFG["res"]), int(sw["fallback_res"]))
    print(f"{a.scene} at {a.res} x {a.res}: median {frame_s:.3f} s per full frame (largest "
          f"{float(values['frame_s_max']):.3f} s, {values['frames']} frames, {values['max_tile_keys']} tile keys at "
          "most).")
    if a.res == int(CFG["res"]):
        print(f"Write into configs/flow.json: res_switch.pilot_frame_s = {frame_s:.3f}, res_switch.use_fallback = "
              f"{'true' if choice == int(sw['fallback_res']) else 'false'} (the run then uses {choice} x {choice}).")
    if not plan.get("ok"):
        print("The power plan did not read Turbo: this figure is not the one to record.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
