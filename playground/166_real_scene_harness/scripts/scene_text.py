"""
Idea 166: the text files the native tool reads, written from the scene JSON and the path JSON of make_scene.py.

    tools/training/.venv/Scripts/python.exe playground/166_real_scene_harness/scripts/scene_text.py [S10 ...]

Per size, in the scene_build folder:
    S10.scene.txt             "mesh K PATH" x 9 (repo-relative paths, the pool's OBJ files) and one
                              "obj K m00..m33 wminx wminy wminz wmaxx wmaxy wmaxz" line per object (the transform
                              row-major, the world box)
    S10.<path>.path.txt       one line per frame: eye x y z, view x y z (600 lines per path)
The layout's sha256 and the pool's sha256 are written in the first lines as comments.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import scene_layout as L  # noqa: E402

BUILD = L.REPO / "playground" / "_output" / "166_real_scene_harness" / "scene_build"


def write_scene_text(size: str, build: Path = BUILD, out: Path = None) -> Path:
    out = out or build
    lay = L.read_layout(build / f"{size}.json")
    names = L.POOL
    lines = [f"# idea 166 scene {size}: layout sha256 {lay['sha256']}, {lay['objects_n']} objects, "
           f"{lay['triangles_total']} triangles"]
    for k, m in enumerate(names):
        lines.append(f"mesh {k} {lay['pool'][m]['path']}  # sha256 {lay['pool'][m]['sha256']}")
    for o in lay["objects"]:
        M = o["transform"]
        flat = " ".join(f"{float(M[r][c]):.9g}" for r in range(4) for c in range(4))
        wmin, wmax = o["box_world"]["min"], o["box_world"]["max"]
        box = " ".join(f"{v:.9g}" for v in (*wmin, *wmax))
        lines.append(f"obj {names.index(o['mesh'])} {flat} {box}")
    path = out / f"{size}.scene.txt"
    out.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_path_texts(size: str, build: Path = BUILD, out: Path = None) -> list:
    out = out or build
    out.mkdir(parents=True, exist_ok=True)
    doc = json.loads((build / f"paths_{size}.json").read_text(encoding="utf-8"))
    written = []
    for p in doc["paths"]:
        path = out / f"{size}.{p['name']}.path.txt"
        lines = [" ".join(f"{v:.6f}" for v in row) for row in p["frames"]]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written.append(path)
    return written


def main(argv=None):
    sizes = list(argv if argv is not None else sys.argv[1:]) or list(L.SIZES)
    for s in sizes:
        scene = write_scene_text(s)
        paths = write_path_texts(s)
        print(scene.name, "and", len(paths), "path files")


if __name__ == "__main__":
    main()
