"""Idea 213 (inherits idea 209's scenes): the helpers that read idea 166's scene layouts, the mesh pool, and the object-frame eyes.
Idea 213's scenes are MIXED: nine meshes in one scene, each object keeps its own mesh (mixed_objects). The flow reads idea
209's S160_mixed scene (read only) and the scenes stage of this run writes the new S640_mixed scene (write_scene) from a new
layout seed; the camera paths are built here by idea 209's functions. The original stage notes follow.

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
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
CODE166 = REPO / "playground" / "166_real_scene_harness" / "scripts"
BUILD166 = REPO / "playground" / "_output" / "166_real_scene_harness" / "scene_build"
CONFIG200_DIR = REPO / "playground" / "200_many_copies_shared_onion" / "configs"
RIG_MESH = "T100k_1"
_MEM: Dict[str, Any] = {}

# Idea 209's run 2 (read only here): the single-mesh scene files, the matrices and the three retrained networks, and the
# scenes_core.py that builds camera paths (loaded by path, its path functions only).
SRC_RUN_209 = "playground/_output/209_many_copies_shared_cache_timed/full"
SRC_SCENES_209 = f"{SRC_RUN_209}/02_scenes"
SRC_NETS_209 = f"{SRC_RUN_209}/04_export/{RIG_MESH}"
SCENES_CORE_209 = "playground/209_many_copies_shared_cache_timed/scripts/scenes_core.py"
# Idea 166's camera paths have the seeds 1..9 (camera_paths.PATHS); a path's seed is its offset plus one of these.
PATH_BASE_SEEDS = tuple(range(1, 10))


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


def layout(name: str, seed: Optional[int] = None) -> Dict[str, Any]:
    """Idea 166's stored S160 layout, or S640 built by 166's build_layout and finished as idea 200 does. seed: the layout
    seed of a NEW layout (S640 only; None = 166's default seed, the one idea 209's single-mesh S640 used)."""
    sl, _cp = modules166()
    if name == "S160":
        return json.loads((BUILD166 / "S160.json").read_text(encoding="utf-8"))
    if name == "S640":
        if seed is None:
            return sl.finish_layout(sl.build_layout("S640", pool()))
        return sl.finish_layout(sl.build_layout("S640", pool(), seed=int(seed)))
    raise ValueError(f"layout {name} is not a size of this idea")


def check_layout_166(lay: Dict[str, Any]) -> List[str]:
    """Idea 166's own layout checks (scene_layout.check_layout), as text. An empty list means no problem."""
    sl, _cp = modules166()
    return [str(x) for x in sl.check_layout(lay)]


def layout_sha256(lay: Dict[str, Any]) -> str:
    """sha256 of the layout's canonical JSON (sorted keys), the value the scenes stage stores."""
    import hashlib
    return hashlib.sha256(json.dumps(lay, sort_keys=True).encode("utf-8")).hexdigest()


def mixed_objects(lay: Dict[str, Any], names: Sequence[str]) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """A MIXED scene's copies: each object keeps its own mesh (the layout's 'mesh' name, idea 166's assignment). Returns
    (M (C, 4, 4) model matrices, mesh_of (C,) index into names, world box min (C, 3), max (C, 3)). Each matrix is built from the
    object's own mesh's rig centre and box, with 166's object_transform (the same call as the single-mesh copies)."""
    sl, _cp = modules166()
    pl = pool()
    index = {str(n): k for k, n in enumerate(names)}
    mats, mesh_of, lo, hi = [], [], [], []
    for o in lay["objects"]:
        name = str(o["mesh"])
        pm = pl[name]
        M = np.asarray(sl.object_transform(pm["rig_centre"], pm["box_min"][1], o["sphere"]["centre"][0],
                                           o["sphere"]["centre"][2], o["yaw"]), np.float64)
        wmin, wmax = sl.world_box(M, pm["box_min"], pm["box_max"])
        mats.append(M)
        mesh_of.append(index[name])
        lo.append(np.asarray(wmin, np.float64))
        hi.append(np.asarray(wmax, np.float64))
    return (np.asarray(mats, np.float64), np.asarray(mesh_of, np.int64), np.asarray(lo, np.float64),
            np.asarray(hi, np.float64))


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


def load_scenes209() -> Any:
    """Idea 209's scenes_core.py, loaded by path and read only (no side effects at import). Its split_new_paths, path_eyes and
    write_path build the camera paths of this idea; idea 209's own scene writers are not called."""
    if "s209" not in _MEM:
        _MEM["s209"] = _load("scenes_core_209_for_213", REPO / SCENES_CORE_209)
    return _MEM["s209"]


def source_pin_names(scene_keys: Sequence[str], seeds: Sequence[int]) -> List[str]:
    """Every file of idea 209's run 2 that this idea reads: per read scene (the mixed S160 scene of idea 209: its scene file and
    two matrices), the retrained T100k_1 network of each model seed, and idea 209's scenes_core.py (loaded by path). The
    S640 mixed scene is written by this run's scenes stage, and the camera paths are generated there too, so neither is pinned
    here. The other meshes' networks are idea 149's and are pinned in the config."""
    names: List[str] = []
    for key in scene_keys:
        base = f"{SRC_SCENES_209}/{key}"
        names += [f"{base}/{key}.scene.txt", f"{base}/{key}.M.npy", f"{base}/{key}.mesh_of.npy"]
    names += [f"{SRC_NETS_209}/seed{int(s)}_all.x149net" for s in seeds]
    names.append(SCENES_CORE_209)
    return names


def clashing_path_seeds(new_offsets: Sequence[int], used_offsets: Sequence[int],
                        base_seeds: Sequence[int] = PATH_BASE_SEEDS) -> List[int]:
    """The path seeds (offset plus idea 166's seed) of new_offsets that equal a path seed of used_offsets. Empty when the new
    paths are apart from every path idea 209 used (the flow refuses to run otherwise)."""
    new = {int(o) + int(s) for o in new_offsets for s in base_seeds}
    used = {int(o) + int(s) for o in used_offsets for s in base_seeds}
    return sorted(new & used)


def path_seeds_of(offsets: Sequence[int], base_seeds: Sequence[int] = PATH_BASE_SEEDS) -> List[int]:
    """The path seeds of a list of offsets, sorted (for the summary and the tests)."""
    return sorted({int(o) + int(s) for o in offsets for s in base_seeds})
