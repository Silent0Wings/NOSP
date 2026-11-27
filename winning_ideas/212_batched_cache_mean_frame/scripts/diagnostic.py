"""Idea 212, short diagnostic (not a gate): a list of arms on a list of camera paths of one scene and one model seed, with the
flow's timing protocol (the tool's scene mode: shuffled rounds, warm-up, repeats, priming with --prime-frames, the power
guard before and after). Writes the tool's CSVs, profiles and stats to one output folder. Nothing is gated here.

Default arms: shared, shared_batch, obj_frustum, draw_all, tables_168, on two new camera paths of S640_single, seed 1337. The
scene file and matrices are idea 209's run 2 (read only); the camera paths are this idea's, written by the scenes stage of a
run, so --paths-dir must name that stage folder for the scene (for example <run>/02_scenes/S640_single; the stage folders are 01_source, 02_scenes, ...). The mesh table is
written into the output folder (the retrained network of T100k_1 for that seed, as the flow writes it).

Usage (from the repository root):
    tools/training/.venv/Scripts/python.exe playground/212_batched_cache_mean_frame/scripts/diagnostic.py --paths-dir <run>/02_scenes/S640_single
    tools/training/.venv/Scripts/python.exe playground/212_batched_cache_mean_frame/scripts/diagnostic.py --paths-dir <run>/02_scenes/S640_single --paths mix_1_o9090 --out <dir>
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import run_flow as R  # noqa: E402  (the flow's constants, the tool path and the mesh table writer)
import flow_common as fc  # type: ignore # noqa: E402
import power_guard  # type: ignore # noqa: E402

SOURCE_RUN = "playground/_output/209_many_copies_shared_cache_timed/full"  # idea 209's run 2 (read only)
DEFAULT_ARMS = "shared,shared_batch,obj_frustum,draw_all,tables_168"
DEFAULT_PATHS = "fast_7_o8090,mix_3_o8090"
SCENE_NAMES = {"S640": "S640_single", "S160": "S160_single"}
SCENE_MESH_NAMES = ["T100k_1"]  # the single-mesh scenes of idea 209's run 2


def main(argv: list) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--size", default="S640", choices=sorted(SCENE_NAMES))
    ap.add_argument("--seed", type=int, default=1337)
    ap.add_argument("--paths", default=DEFAULT_PATHS, help="comma list of path names (e.g. fast_7_o8090)")
    ap.add_argument("--paths-dir", default="", help="the scenes stage folder of a run holding the new paths (<run>/02_scenes/<key>)")
    ap.add_argument("--arms", default=DEFAULT_ARMS, help="comma list of tool arms")
    ap.add_argument("--out", default=str(HERE.parent / "diagnostic_out"), help="output folder (created)")
    a = ap.parse_args(argv)
    if not a.paths_dir:
        raise SystemExit("give --paths-dir: the scenes stage folder of a run (its new camera paths of this scene)")

    key = SCENE_NAMES[a.size]
    scene_dir = fc.REPO / SOURCE_RUN / "02_scenes" / key    # idea 209's scene file and matrices (read only)
    scene = scene_dir / f"{key}.scene.txt"
    net = fc.REPO / SOURCE_RUN / "04_export" / "T100k_1" / f"seed{a.seed}_all.x149net"
    paths_dir = Path(a.paths_dir)
    if not paths_dir.is_absolute():
        paths_dir = fc.REPO / paths_dir
    out = Path(a.out)
    if not out.is_absolute():
        out = fc.REPO / out
    out.mkdir(parents=True, exist_ok=True)
    for p in [scene, net] + [paths_dir / f"{key}.{name}.path.txt" for name in a.paths.split(",")]:
        if not p.is_file():
            raise SystemExit(f"missing input: {p}")
    table = out / f"meshes_seed{a.seed}.txt"
    table.write_text(R._mesh_table(a.seed, SCENE_MESH_NAMES, str(net.relative_to(fc.REPO)).replace("\\", "/")),
                     encoding="utf-8")
    frames = int(R.CFG["frames_per_sample"][a.size])
    g = power_guard.check("full")  # the power plan must read Turbo before any timed run
    if not g["ok"] or g.get("override"):
        raise SystemExit("BLOCKED: power plan: " + str(g.get("message", "")))
    for name in a.paths.split(","):
        pth = paths_dir / f"{key}.{name}.path.txt"
        csv_out = out / f"{name}_seed{a.seed}.csv"
        stats = out / f"{name}_seed{a.seed}_stats.csv"
        fc.run([R.TOOL, "--mode", "scene", "--scene", str(scene), "--path", str(pth), "--meshes", str(table),
                "--frames", str(frames), "--warmup", str(R.CFG["warmup"]),
                "--repeats", str(R.CFG["rounds_total"] - R.CFG["warmup"]), "--order-seed", str(a.seed),
                "--arms", a.arms, "--out", str(csv_out), "--stats-out", str(stats),
                "--prime-frames", str(R.CFG["timing"]["prime_frames"])],
               cwd=fc.REPO, log=out / f"{name}_seed{a.seed}.log")
        print(f"wrote {csv_out} (profile: {csv_out}.profile.csv) and {stats}", flush=True)
    post = power_guard.check("full")
    if not post["ok"] or post.get("override"):
        raise SystemExit("INCOMPLETE: the power plan changed during the diagnostic: " + str(post.get("message", "")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
