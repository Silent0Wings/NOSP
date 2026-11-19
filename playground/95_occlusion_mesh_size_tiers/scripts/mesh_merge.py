"""
Idea 95 (the occlusion mesh across mesh sizes): one merged .obj from a list of member .obj files. Files in, one file out;
numpy only. Plan: .ignore/implementation/plan_occlusion_mesh_size_tiers.md section 3.

    read_obj      the v and f lines of a member: polygons fan-triangulated, positive and negative (relative) indices,
                  vt / vn / mtl and every other line ignored
    merge_obj     each member scaled to a unit size (its largest box side is 1), its box corner moved onto its grid cell
                  (size_core.grid_offsets), written as one triangle .obj with positive indices and no vertex shared
                  between members; returns the file's sha256 and its triangle count

Idea 78's wider_core.obj_mesh refuses negative indices, and the tools read plain 'v' / 'f' lines, so the merged file holds
only those. Each member keeps its own vertices (the ones its faces use, see _compact), so a vertex shared inside a member
stays shared, two members never share one, and a repeated member is a separate copy on its own cell.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

import size_core as Z  # this idea's pure rules (grid_offsets)


def _index(token: str, count: int, path: Path) -> int:
    """0-based vertex index of an f-line token ('7', '7/2', '7//3', '-1'): positive is 1-based, negative counts back from
    the last vertex read so far. Zero or out of range is a ValueError."""
    i = int(token.split("/")[0])
    k = i - 1 if i > 0 else count + i
    if i == 0 or not 0 <= k < count:
        raise ValueError(f"{path}: face index {token} with {count} vertices read so far")
    return k


def read_obj(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """Vertices (n, 3) float64 and triangles (m, 3) int64, 0-based. A polygon of k corners becomes k - 2 triangles
    (fan from its first corner), as idea 78's obj_mesh does."""
    verts: List[Tuple[float, float, float]] = []
    faces: List[Tuple[int, int, int]] = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if line.startswith("v "):
                p = line.split()
                if len(p) < 4:
                    raise ValueError(f"{path}: a vertex needs three coordinates: {line}")
                verts.append((float(p[1]), float(p[2]), float(p[3])))
            elif line.startswith("f "):
                idx = [_index(tok, len(verts), Path(path)) for tok in line.split()[1:]]
                if len(idx) < 3:
                    raise ValueError(f"{path}: a face needs three corners: {line.strip()}")
                for k in range(1, len(idx) - 1):
                    faces.append((idx[0], idx[k], idx[k + 1]))
    if not verts or not faces:
        raise ValueError(f"{path} has no v or f lines")
    return np.asarray(verts, np.float64), np.asarray(faces, np.int64)


def _compact(verts: np.ndarray, faces: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Only the vertices the faces use (an unused vertex would stretch the box), renumbered in ascending order."""
    used = np.unique(faces)
    remap = np.full(verts.shape[0], -1, np.int64)
    remap[used] = np.arange(used.size)
    return verts[used], remap[faces]


def merge_obj(members: Sequence[Path], out: Path, gap: float = 0.10) -> Dict[str, Any]:
    """Writes the merged mesh of `members` (in grid order; a repeated path is a separate copy) to `out`, LF endings, no
    timestamp. Returns sha256, triangles, vertices and the per-member triangle counts in member order."""
    if not members:
        raise ValueError("no members to merge")
    cache: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}
    parts: List[Tuple[np.ndarray, np.ndarray]] = []
    for member in members:
        key = str(Path(member).resolve())
        if key not in cache:
            verts, faces = _compact(*read_obj(Path(member)))
            low, high = verts.min(axis=0), verts.max(axis=0)
            size = float((high - low).max())
            if not np.isfinite(size) or size <= 0.0:
                raise ValueError(f"{member}: its box has no extent")
            cache[key] = ((verts - low) / size, faces)  # corner at the origin, largest side 1
        parts.append(cache[key])
    extents = np.stack([v.max(axis=0) for v, _ in parts])
    corners = Z.grid_offsets(extents, gap)
    lines: List[str] = [f"# merged mesh of {len(parts)} members, playground/95_occlusion_mesh_size_tiers/scripts/mesh_merge.py"]
    face_lines: List[str] = []
    base = 0
    for (verts, faces), corner in zip(parts, corners):
        lines += [f"v {x:.9g} {y:.9g} {z:.9g}" for x, y, z in verts + corner]
        face_lines += [f"f {a} {b} {c}" for a, b, c in (faces + (base + 1)).tolist()]
        base += verts.shape[0]
    data = ("\n".join(lines + face_lines) + "\n").encode("utf-8")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_bytes(data)
    return {"sha256": hashlib.sha256(data).hexdigest(), "triangles": int(sum(f.shape[0] for _, f in parts)),
            "vertices": int(base), "member_triangles": [int(f.shape[0]) for _, f in parts]}
