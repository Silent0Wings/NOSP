"""
Idea 166: write the scene files (layout + camera paths) for the three sizes, pinned by sha256.

    tools/training/.venv/Scripts/python.exe playground/166_real_scene_harness/scripts/make_scene.py [--out DIR] [S10 ...]

Output (default playground/_output/166_real_scene_harness/scene_build/, never inside this folder):
    S10.json, S40.json, S160.json        the layout: per object mesh, 4 x 4 transform, bounding sphere and boxes
    paths_S10.json, ...                  the nine camera paths of each size (600 frames each)
    scene_manifest.json                  sha256 of every file written, and the pool's pins

The layout is written once and never regenerated inside a run: every variant reads these files by sha256.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import camera_paths as C  # noqa: E402
import scene_layout as L  # noqa: E402

DEFAULT_OUT = L.REPO / "playground" / "_output" / "166_real_scene_harness" / "scene_build"


def build(out: Path, sizes):
    out.mkdir(parents=True, exist_ok=True)
    pool = L.load_pool()
    manifest = {"pool": {m: {"sha256": pool[m]["sha256"], "triangles": pool[m]["triangles"],
                             "rig_centre": pool[m]["rig_centre"], "unit_radius": pool[m]["unit_radius"],
                             "radius": pool[m]["radius"]} for m in L.POOL},
                "files": {}}
    for size in sizes:
        layout = L.build_layout(size, pool)
        sha = L.write_layout(layout, out / f"{size}.json")
        finished = L.read_layout(out / f"{size}.json", expect_sha=sha)
        doc = C.build_paths(finished)
        problems = C.check_paths(doc, finished)
        if problems:
            raise SystemExit(f"{size}: paths break a limit: {problems[:4]}")
        ppath = out / f"paths_{size}.json"
        C.write_paths(doc, ppath)
        shares = C.path_view_shares(finished, doc)
        share_problems = C.check_view_shares(shares)
        manifest["files"][size] = {
            "layout": f"{size}.json", "layout_sha256": sha, "objects": finished["objects_n"],
            "triangles_total": finished["triangles_total"], "redraws_total": finished["redraws_total"],
            "geometry_counts": finished["geometry_counts"],
            "paths": f"paths_{size}.json", "paths_sha256": L.sha256_file(ppath),
            "path_fallbacks": {p["name"]: p["fallbacks"] for p in doc["paths"]},
            "view_shares": shares, "view_share_problems": share_problems,
        }
        print(size, finished["objects_n"], "objects", finished["triangles_total"], "triangles", "layout", sha[:12],
              "paths", manifest["files"][size]["paths_sha256"][:12])
    (out / "scene_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("sizes", nargs="*", default=list(L.SIZES))
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    build(args.out, args.sizes)


if __name__ == "__main__":
    main()
