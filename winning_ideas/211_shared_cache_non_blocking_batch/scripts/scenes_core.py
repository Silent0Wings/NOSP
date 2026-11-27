"""Idea 211 (inherits idea 209's scenes): the helpers that read idea 166's scene layouts, the mesh pool, and the object-frame eyes.
The flow of idea 211 reads idea 209's run-2 scene files and does not write scenes, so only the read helpers are used here
(pool, layout, object_frame_eyes, modules166). The original stage notes follow.

Idea 209, stage scenes: the single-mesh scenes (every copy T100k_1, 160 and 640 copies), idea 166's mixed S160, the
camera paths (training and test, with seeds that are not 166's own), and the files the tool reads.

Idea 166's modules are loaded by path and read only (their files are never edited):
  scene_layout.py   build_layout, finish_layout, object_transform, world_box, POOL, SIZES (S640 is registered at run time
                    from idea 200's config, as idea 200 does: sl.SIZES.setdefault)
  camera_paths.py   PATHS (name, set, seed) and build_paths. NEW paths: split_new_paths replaces cp.PATHS for the duration
                    of one build_paths call, with every seed shifted by an offset, and restores it. 166's file is untouched.

Text formats (idea 171's writers, copied here): scene file "mesh K PATH" and "obj K m00..m33 wmin wmax" (row-major
transform, world box); path file one line per frame "eye x y z view x y z". Object-frame eyes: eye_o = R^T (eye - t).
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
CODE166 = REPO / "playground" / "166_real_scene_harness" / "scripts"
BUILD166 = REPO / "playground" / "_output" / "166_real_scene_harness" / "scene_build"
CONFIG200_DIR = REPO / "playground" / "200_many_copies_shared_onion" / "configs"
RIG_MESH = "T100k_1"
_MEM: Dict[str, Any] = {}


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def modules166() -> Tuple[Any, Any]:
    """(scene_layout, camera_paths) of idea 166, loaded once by path."""
    if "sl" not in _MEM:
        if str(CODE166) not in sys.path:
            sys.path.insert(0, str(CODE166))
        sl = _load("scene_layout_166_for_209", CODE166 / "scene_layout.py")
        cfg200 = json.loads((CONFIG200_DIR / "many_copies.json").read_text(encoding="utf-8"))
        for name, dims in cfg200["layout_sizes"].items():  # idea 200 registers S640 the same way
            sl.SIZES.setdefault(name, (int(dims[0]), int(dims[1]), int(dims[2])))
        _MEM["sl"] = sl
        _MEM["cp"] = _load("camera_paths_166_for_209", CODE166 / "camera_paths.py")
    return _MEM["sl"], _MEM["cp"]


def pool() -> Dict[str, Any]:
    return json.loads((BUILD166 / "S10.json").read_text(encoding="utf-8"))["pool"]


def layout(name: str) -> Dict[str, Any]:
    """Idea 166's stored S160 layout, or S640 built by 166's build_layout and finished as idea 200 does."""
    sl, _cp = modules166()
    if name == "S160":
        return json.loads((BUILD166 / "S160.json").read_text(encoding="utf-8"))
    if name == "S640":
        return sl.finish_layout(sl.build_layout("S640", pool()))
    raise ValueError(f"layout {name} is not a size of this idea")


def split_new_paths(lay: Dict[str, Any], seed_offset: int, name_prefix: str = "") -> Dict[str, Any]:
    """166's build_paths with every seed shifted by seed_offset (names kept, with an optional prefix). The seeds are read
    by 166's own SeededStream inside build_paths; only the list it reads is replaced, for this call."""
    _sl, cp = modules166()
    saved = cp.PATHS
    try:
        cp.PATHS = [(name_prefix + name, s, int(seed) + int(seed_offset)) for name, s, seed in saved]
        doc = cp.build_paths(lay)
    finally:
        cp.PATHS = saved
    return doc


def object_transforms_single(lay: Dict[str, Any], mesh: str = RIG_MESH) -> np.ndarray:
    """(C, 4, 4) model matrices of the single-mesh scene: 166's centres and yaws, every copy the same mesh (as idea 200)."""
    sl, _cp = modules166()
    pm = pool()[mesh]
    return np.asarray([sl.object_transform(pm["rig_centre"], pm["box_min"][1], o["sphere"]["centre"][0],
                                            o["sphere"]["centre"][2], o["yaw"]) for o in lay["objects"]], np.float64)


def object_frame_eyes(eyes: np.ndarray, M: np.ndarray) -> np.ndarray:
    """eyes (F, 3) world; M (C, 4, 4). Returns (F, C, 3): R^T (eye - t) of each copy (the tool's ObjectCamOf)."""
    R = M[:, :3, :3]
    t = M[:, :3, 3]
    diff = eyes[:, None, :] - t[None, :, :]
    return np.einsum("fcj,cji->fci", diff, R)


def world_boxes(M: np.ndarray, mesh: str = RIG_MESH) -> Tuple[np.ndarray, np.ndarray]:
    sl, _cp = modules166()
    pm = pool()[mesh]
    lo, hi = [], []
    for m in M:
        wmin, wmax = sl.world_box(m, pm["box_min"], pm["box_max"])
        lo.append(wmin)
        hi.append(wmax)
    return np.asarray(lo, np.float64), np.asarray(hi, np.float64)


def write_scene(path: Path, header: str, meshes: Sequence[Tuple[str, str]], objects: Sequence[Tuple[int, np.ndarray, Any, Any]]) -> None:
    """meshes: (repo-relative OBJ path, sha256) per mesh index; objects: (mesh index, 4x4 transform, world box min, max)."""
    lines = [f"# {header}"]
    for k, (p, sha) in enumerate(meshes):
        lines.append(f"mesh {k} {p}  # sha256 {sha}")
    for k, M, wmin, wmax in objects:
        flat = " ".join(f"{float(M[r][c]):.9g}" for r in range(4) for c in range(4))
        box = " ".join(f"{float(v):.9g}" for v in (*wmin, *wmax))
        lines.append(f"obj {int(k)} {flat} {box}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_path(path: Path, frames: Sequence[Sequence[float]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(" ".join(f"{float(v):.6f}" for v in row) for row in frames) + "\n", encoding="utf-8")


def path_eyes(doc: Dict[str, Any]) -> Dict[str, np.ndarray]:
    """name -> (F, 3) world eyes of each path of a build_paths document."""
    return {p["name"]: np.asarray([row[:3] for row in p["frames"]], np.float64) for p in doc["paths"]}


def mixed_scene_objects(lay: Dict[str, Any]) -> Tuple[List[str], List[Tuple[int, np.ndarray, Any, Any]]]:
    """The mixed scene (166's stored S160): mesh indices in POOL order; each object's transform and world box."""
    sl, _cp = modules166()
    names = list(sl.POOL)
    objs = []
    for o in lay["objects"]:
        M = np.asarray(o["transform"], np.float64)
        objs.append((names.index(o["mesh"]), M, o["box_world"]["min"], o["box_world"]["max"]))
    return names, objs
