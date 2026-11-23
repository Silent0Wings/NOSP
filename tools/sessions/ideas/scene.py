"""The one-mesh scene of a scene-winner session (ideas 164, 168, 169, 171, 174, 175).

The recorded runs of the scene winners use idea 166's harness: a scene of 10, 40 or 160 objects (S10, S40, S160) on a grid, nine
meshes of idea 95 assigned to the cells, and nine seeded camera paths of 600 frames each. A session has one mesh, so its scene is the
SAME harness (idea 166's scene_layout.build_layout and camera_paths.build_paths, imported read only, same seeds, same grid rule: cell
side 2.6 R, jitter up to 0.25 cell, a seeded yaw, lowest point on the ground, a gap of 0.1 R between bounding spheres, the camera
paths of the same limits) with a pool of one: every object is the session's mesh. The recorded scenes mix nine meshes of 100k to 500k
triangles; a one-mesh scene is repeated copies of one geometry, which is what a user mesh gives and is said so in the summary.

Files written under <session>/scene/ (the app's WinnerScene loader reads them: SceneFilePath / CameraPathFilePath return these
names while a scene session is active; the mesh path inside is relative to the session folder):
    S10.scene.txt, S40.scene.txt, S160.scene.txt          "mesh 0 mesh.obj  # sha256 H" and one "obj 0 m00..m33 box" line per object
    S10.mix_1.path.txt ... (9 paths per size)             "ex ey ez vx vy vz" per frame, 600 frames
    scene_manifest.json                                    idea 166's manifest shape: pool[<name>] = sha256, triangles, rig_centre, ...
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

from .common import REPO, StageFailed, add_paths, mesh_name_of, sha256_of

HARNESS = REPO / "playground" / "166_real_scene_harness" / "scripts"
SIZES = ("S10", "S40", "S160")
POOL_NAME = "mesh"   # the key of the manifest's pool (the app names a mesh by its file name: mesh.obj)


def modules():
    add_paths(HARNESS)
    import camera_paths as C  # type: ignore
    import scene_layout as L  # type: ignore
    return L, C


def bbox_rig(vertices: np.ndarray) -> Tuple[List[float], float]:
    """Idea 149's rule for a new mesh: the centre of the bounding box, unit radius 3 x half the bounding-box diagonal."""
    lo, hi = vertices.min(axis=0), vertices.max(axis=0)
    return ((lo + hi) / 2.0).tolist(), float(3.0 * np.linalg.norm(hi - lo) / 2.0)


def read_rig(sess) -> Tuple[List[float], float]:
    """Rig centre and unit radius of a session that already made them (idea 145's and idea 149's rig.json)."""
    m = mesh_name_of(sess.mesh_src)
    rig = json.loads((sess.out / "01_rig" / m / "rig.json").read_text(encoding="utf-8"))
    return [float(v) for v in rig["rig_centre"]], float(rig["unit_radius"])


def pool_entry(sess, rig: Sequence[float], unit: float) -> Dict[str, Any]:
    L, _ = modules()
    verts = L.read_obj_vertices(sess.mesh)
    rig_a = np.asarray(rig, np.float64)
    return {"path": "mesh.obj", "sha256": sha256_of(sess.mesh), "triangles": int(sess.info["triangles"]),
            "rig_centre": [float(v) for v in rig_a], "unit_radius": float(unit),
            "box_min": verts.min(axis=0).tolist(), "box_max": verts.max(axis=0).tolist(),
            "radius": float(np.max(np.linalg.norm(verts - rig_a, axis=1)))}


def write_scene(sess, rig: Sequence[float], unit: float, sizes: Sequence[str] = SIZES, network_sha256: str = "") -> Dict[str, Any]:
    """Layout and camera paths of every size, as the text files the app reads. Returns the numbers for the summary."""
    L, C = modules()
    entry = pool_entry(sess, rig, unit)
    pool = {POOL_NAME: entry}
    d = sess.stage_dir("scene")
    saved_pool = L.POOL
    L.POOL = [POOL_NAME]   # the harness's pool of nine meshes becomes a pool of one (build_layout reads it at call time)
    report: Dict[str, Any] = {}
    try:
        for i, size in enumerate(sizes):
            sess.check_cancel()
            sess.set_fraction(i / len(sizes))
            layout = L.finish_layout(L.build_layout(size, pool))
            problems = L.check_layout(layout)
            if problems:
                raise StageFailed(f"{size}: the one-mesh layout breaks a limit of idea 166: {problems[:3]}")
            doc = C.build_paths(layout)
            problems = C.check_paths(doc, layout)
            if problems:
                raise StageFailed(f"{size}: a camera path breaks a limit of idea 166: {problems[:3]}")
            lines = [f"# one-mesh scene {size} of a session (idea 166's layout rule, pool of one): layout sha256 {layout['sha256']}, "
                     f"{layout['objects_n']} objects, {layout['triangles_total']} triangles",
                     f"mesh 0 mesh.obj  # sha256 {entry['sha256']}"]
            for o in layout["objects"]:
                flat = " ".join(f"{float(o['transform'][r][c]):.9g}" for r in range(4) for c in range(4))
                box = " ".join(f"{v:.9g}" for v in (*o["box_world"]["min"], *o["box_world"]["max"]))
                lines.append(f"obj 0 {flat} {box}")
            (d / f"{size}.scene.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
            for p in doc["paths"]:
                rows = [" ".join(f"{v:.6f}" for v in row) for row in p["frames"]]
                (d / f"{size}.{p['name']}.path.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
            report[size] = {"objects": int(layout["objects_n"]), "triangles": int(layout["triangles_total"]),
                            "paths": len(doc["paths"]), "redraws": int(layout["redraws_total"]),
                            "path_fallbacks": {p["name"]: p["fallbacks"] for p in doc["paths"]}}
    finally:
        L.POOL = saved_pool
    manifest = {"pool": {POOL_NAME: {k: entry[k] for k in ("sha256", "triangles", "rig_centre", "unit_radius", "radius")}},
                "scenes": report, "rule": "idea 166 scene_layout.build_layout and camera_paths.build_paths with a pool of one mesh"}
    if network_sha256:
        manifest["pool"][POOL_NAME]["network_sha256"] = network_sha256
    (d / "scene_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return report


def scene_files() -> List[str]:
    out = ["scene/scene_manifest.json"]
    for size in SIZES:
        out.append(f"scene/{size}.scene.txt")
        out.append(f"scene/{size}.mix_1.path.txt")
    return out


def tool_scene_texts(sess) -> List[Path]:
    """Copies of the three scene texts for the winners' C++ tools: the same lines, the mesh path absolute (the tools resolve
    relative paths against the working directory). Written to scene/tool/ and removed by drop_tool_scene_texts."""
    d = sess.stage_dir("scene/tool")
    out: List[Path] = []
    mesh = str(sess.mesh).replace("\\", "/")
    for size in SIZES:
        text = (sess.out / "scene" / f"{size}.scene.txt").read_text(encoding="utf-8").replace("mesh 0 mesh.obj", f"mesh 0 {mesh}", 1)
        p = d / f"{size}.scene.txt"
        p.write_text(text, encoding="utf-8")
        out.append(p)
    return out


def drop_tool_scene_texts(sess) -> None:
    import shutil

    shutil.rmtree(sess.out / "scene" / "tool", ignore_errors=True)


def summary_line(idea: str, report: Dict[str, Any]) -> str:
    parts = ", ".join(f"{s} {v['objects']} copies" for s, v in report.items())
    return (f"Scene: {parts} of your one mesh on idea 166's grid and camera paths (the recorded scene mixes nine meshes of 100k to "
            f"500k triangles, so numbers here are for repeated copies of one geometry).")
