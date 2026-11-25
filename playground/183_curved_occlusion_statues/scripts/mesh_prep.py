"""
Idea 183: read one downloaded Stanford scan (PLY inside a .gz or a .tar.gz), check its triangle count against the
published one, and write the OBJ form the repo's tools read: `v` and `f` records only, triangles, positions only,
1-based indices, LF endings, `.obj.txt` (the layout of external/3d/dragon_res1.obj.txt).

The downloads are untrusted data. This script lives in the idea folder, never in the download folder; run it with
`python -I` and pass the paths as arguments. A tar archive is never unpacked to disk: the one named member is read into
memory. Nothing from the archive is executed.

    python -I mesh_prep.py --archive A.ply.gz --out-dir DIR --name armadillo --expect-triangles 345944 --full
    python -I mesh_prep.py --archive lucy.tar.gz --member lucy.ply --out-dir DIR --name lucy
           --expect-triangles 28055742 --targets 1000000 2500000

--full writes <name>.obj.txt (every triangle). Each --targets N writes <name>_<label>.obj.txt, a SIMPLIFIED copy of
about N triangles made by uniform vertex clustering (see `cluster`): no quality-preserving decimator is installed in
the repo's environment, and none is installed for this. It is the plain method: one vertex per occupied grid cell at
the mean of the cell's vertices, collapsed triangles dropped. Thin parts closer than one cell can merge.

A report (<name>.prep.json) records the source, its sha256, the counts and what was written. numpy only.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import tarfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

_PLY_TYPES = {"char": "i1", "int8": "i1", "uchar": "u1", "uint8": "u1", "short": "i2", "int16": "i2",
              "ushort": "u2", "uint16": "u2", "int": "i4", "int32": "i4", "uint": "u4", "uint32": "u4",
              "float": "f4", "float32": "f4", "double": "f8", "float64": "f8"}


# -- pure rules (tests/test_mesh_prep.py) ---------------------------------------------------------------------------

def parse_ply_header(data: bytes) -> Dict[str, Any]:
    """The format, the elements with their properties, and the offset of the body."""
    end = data.find(b"end_header")
    if not data.startswith(b"ply") or end < 0:
        raise ValueError("not a PLY file")
    body = data.index(b"\n", end) + 1
    fmt, elements = None, []
    for raw in data[:end].decode("ascii", "replace").splitlines():
        tok = raw.split()
        if not tok:
            continue
        if tok[0] == "format":
            fmt = tok[1]
        elif tok[0] == "element":
            elements.append({"name": tok[1], "count": int(tok[2]), "props": []})
        elif tok[0] == "property":
            if tok[1] == "list":
                elements[-1]["props"].append({"name": tok[4], "list": (_PLY_TYPES[tok[2]], _PLY_TYPES[tok[3]])})
            else:
                elements[-1]["props"].append({"name": tok[2], "type": _PLY_TYPES[tok[1]]})
    if fmt not in ("ascii", "binary_little_endian", "binary_big_endian"):
        raise ValueError(f"unknown PLY format {fmt}")
    return {"format": fmt, "elements": elements, "body": body}


def read_ply(data: bytes) -> Tuple[np.ndarray, np.ndarray]:
    """(V, 3) float64 positions and (F, 3) int64 triangles of a PLY file held in memory. Every face must be a
    triangle; other vertex properties (confidence, intensity, colour) are skipped."""
    h = parse_ply_header(data)
    pos = h["body"]
    verts: Optional[np.ndarray] = None
    faces: Optional[np.ndarray] = None
    if h["format"] == "ascii":
        text = io.BytesIO(data[pos:])
        for el in h["elements"]:
            if el["name"] == "vertex":
                names = [p["name"] for p in el["props"]]
                cols = [names.index(k) for k in ("x", "y", "z")]
                verts = np.loadtxt(text, dtype=np.float64, max_rows=el["count"], usecols=cols, ndmin=2)
            elif el["name"] == "face":
                rows = np.loadtxt(text, dtype=np.int64, max_rows=el["count"], ndmin=2)
                if rows.shape[1] != 4 or not (rows[:, 0] == 3).all():
                    raise ValueError("a face is not a triangle")
                faces = rows[:, 1:4]
            else:
                for _ in range(el["count"]):
                    text.readline()
    else:
        e = "<" if h["format"] == "binary_little_endian" else ">"
        for el in h["elements"]:
            if any("list" in p for p in el["props"]):
                if sum("list" in p for p in el["props"]) != 1:
                    raise ValueError(f"element {el['name']}: more than one list property is not supported")
                # Every row is taken as a triangle (count 3, checked below), so the record has a fixed size; other
                # properties of the row (a face's intensity) are skipped.
                fields: List[Any] = []
                for k, p in enumerate(el["props"]):
                    if "list" in p:
                        fields += [("n", e + p["list"][0]), ("i", e + p["list"][1], (3,))]
                    else:
                        fields.append((f"skip{k}", e + p["type"]))
                dt = np.dtype(fields)
                rows = np.frombuffer(data, dtype=dt, count=el["count"], offset=pos)
                if not (rows["n"] == 3).all():
                    raise ValueError("a face is not a triangle")
                pos += dt.itemsize * el["count"]
                if el["name"] == "face":
                    faces = rows["i"].astype(np.int64)
            else:
                dt = np.dtype([(p["name"], e + p["type"]) for p in el["props"]])
                rows = np.frombuffer(data, dtype=dt, count=el["count"], offset=pos)
                pos += dt.itemsize * el["count"]
                if el["name"] == "vertex":
                    verts = np.stack([rows["x"], rows["y"], rows["z"]], axis=1).astype(np.float64)
    if verts is None or faces is None:
        raise ValueError("the PLY file has no vertex or no face element")
    if faces.size and (faces.min() < 0 or faces.max() >= len(verts)):
        raise ValueError("a face index is out of range")
    return verts, faces


def drop_collapsed(faces: np.ndarray) -> np.ndarray:
    """Triangles with two equal corners removed."""
    a, b, c = faces[:, 0], faces[:, 1], faces[:, 2]
    return faces[(a != b) & (b != c) & (a != c)]


def drop_repeated(faces: np.ndarray) -> np.ndarray:
    """A triangle listed more than once with the same winding is kept once (its first copy). A triangle and its
    mirror (opposite winding) are both kept: with back-face culling each side needs its own."""
    if len(faces) == 0:
        return faces
    k = np.argmin(faces, axis=1)
    rows = np.arange(len(faces))
    rot = np.stack([faces[rows, k], faces[rows, (k + 1) % 3], faces[rows, (k + 2) % 3]], axis=1)
    order = np.lexsort((rot[:, 2], rot[:, 1], rot[:, 0]))
    s = rot[order]
    first = np.ones(len(s), bool)
    first[1:] = (s[1:] != s[:-1]).any(axis=1)
    return faces[np.sort(order[first])]


def weld(verts: np.ndarray, faces: np.ndarray) -> Tuple[np.ndarray, np.ndarray, int]:
    """Vertices at exactly the same position become one. Returns the new mesh and how many were merged."""
    v32 = np.ascontiguousarray(verts.astype(np.float32))
    keys = v32.view(np.dtype((np.void, 12))).ravel()
    _, first, inv = np.unique(keys, return_index=True, return_inverse=True)
    merged = len(verts) - len(first)
    if merged == 0:
        return verts, faces, 0
    return verts[first], inv.ravel()[faces], merged


def compact(verts: np.ndarray, faces: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Vertices no triangle uses are removed."""
    used = np.zeros(len(verts), bool)
    used[faces.ravel()] = True
    if used.all():
        return verts, faces
    remap = np.cumsum(used) - 1
    return verts[used], remap[faces]


def cluster(verts: np.ndarray, faces: np.ndarray, cell: float, tidy: bool = True) -> Tuple[np.ndarray, np.ndarray]:
    """Uniform vertex clustering: a grid of `cell` over the bounds; all vertices of one cell become one vertex at their
    mean; triangles that collapse are dropped (tidy: repeated triangles too)."""
    lo = verts.min(axis=0)
    ijk = np.floor((verts - lo) / float(cell)).astype(np.int64)
    n = ijk.max(axis=0) + 1
    key = ijk[:, 0] + n[0] * (ijk[:, 1] + n[1] * ijk[:, 2])
    _, inv = np.unique(key, return_inverse=True)
    inv = inv.ravel()
    f = drop_collapsed(inv[faces])
    if not tidy:
        return np.empty((int(inv.max()) + 1, 3)), f
    count = np.bincount(inv).astype(np.float64)
    out = np.stack([np.bincount(inv, weights=verts[:, a]) / count for a in range(3)], axis=1)
    return compact(out, drop_repeated(f))


def cell_for_target(verts: np.ndarray, faces: np.ndarray, target: int, tol: float = 0.03,
                    max_iter: int = 24) -> float:
    """The grid cell whose clustering leaves about `target` triangles (bisection on the cell size)."""
    extent = float((verts.max(axis=0) - verts.min(axis=0)).max())
    lo, hi = extent * 1.0e-5, extent * 0.25      # small cell: many triangles; large cell: few
    cell = (lo * hi) ** 0.5
    for _ in range(max_iter):
        cell = (lo * hi) ** 0.5
        got = len(cluster(verts, faces, cell, tidy=False)[1])
        if abs(got - target) <= tol * target:
            break
        if got > target:
            lo = cell
        else:
            hi = cell
    return cell


def label_of(target: int) -> str:
    """1000000 -> 1m, 2500000 -> 2m5, 300000 -> 300k."""
    if target >= 1_000_000:
        whole, rest = divmod(target, 1_000_000)
        return f"{whole}m" + (f"{rest // 100_000}" if rest else "")
    return f"{target // 1000}k"


def write_obj(path: Path, verts: np.ndarray, faces: np.ndarray, header: Sequence[str]) -> Dict[str, Any]:
    """`v` and `f` records, 1-based, LF. Positions are written with 9 significant digits (exact for float32)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    sha = hashlib.sha256()
    size = 0
    step = 500_000
    with open(path, "wb") as fh:
        def put(b: bytes) -> None:
            nonlocal size
            fh.write(b)
            sha.update(b)
            size += len(b)

        put("".join(f"# {h}\n" for h in header).encode("ascii"))
        put(f"# vertex count = {len(verts)}\n# face count = {len(faces)}\n".encode("ascii"))
        for i in range(0, len(verts), step):
            buf = io.BytesIO()
            np.savetxt(buf, verts[i:i + step], fmt="v %.9g %.9g %.9g", newline="\n")
            put(buf.getvalue())
        for i in range(0, len(faces), step):
            buf = io.BytesIO()
            np.savetxt(buf, faces[i:i + step] + 1, fmt="f %d %d %d", newline="\n")
            put(buf.getvalue())
    return {"file": path.name, "vertices": int(len(verts)), "triangles": int(len(faces)), "bytes": size,
            "sha256": sha.hexdigest()}


# -- the run --------------------------------------------------------------------------------------------------------

def read_archive(archive: Path, member: Optional[str]) -> Tuple[bytes, str]:
    """The PLY bytes of a .ply.gz, or of one named regular member of a .tar.gz (read in memory, nothing unpacked)."""
    if archive.name.endswith(".tar.gz"):
        if not member:
            raise SystemExit("--member is needed for a tar archive")
        with tarfile.open(archive, "r:gz") as tf:
            hits = [m for m in tf.getmembers() if m.isfile() and Path(m.name).name == member]
            if len(hits) != 1:
                names = [m.name for m in tf.getmembers()]
                raise SystemExit(f"{archive.name}: expected one regular member named {member}; members: {names}")
            fh = tf.extractfile(hits[0])
            assert fh is not None
            return fh.read(), hits[0].name
    with gzip.open(archive, "rb") as gz:
        return gz.read(), archive.name[:-3]


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="idea 183: one Stanford scan to the repo's OBJ form")
    ap.add_argument("--archive", type=Path, required=True)
    ap.add_argument("--member", default=None, help="the PLY inside a .tar.gz (its file name)")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--title", default=None, help="the model's name for the OBJ comment line")
    ap.add_argument("--expect-triangles", type=int, default=None, help="the published count (a mismatch is an error)")
    ap.add_argument("--expect-about", type=int, default=None, help="a published round figure (within 1 %%)")
    ap.add_argument("--full", action="store_true", help="write the full-size OBJ")
    ap.add_argument("--targets", type=int, nargs="*", default=[], help="simplified copies of about N triangles")
    a = ap.parse_args(argv)
    t0 = time.time()
    data, member = read_archive(a.archive, a.member)
    archive_sha = hashlib.sha256(a.archive.read_bytes()).hexdigest()
    fmt = parse_ply_header(data)["format"]
    verts, faces = read_ply(data)
    ply_bytes = len(data)
    del data
    report: Dict[str, Any] = {"name": a.name, "archive": a.archive.name, "archive_bytes": a.archive.stat().st_size,
                              "archive_sha256": archive_sha, "member": member, "ply_format": fmt, "ply_bytes": ply_bytes,
                              "ply_vertices": int(len(verts)), "ply_triangles": int(len(faces)),
                              "published_triangles": a.expect_triangles or a.expect_about}
    print(f"{a.name}: {member} ({fmt}), {len(verts)} vertices, {len(faces)} triangles, read in {time.time() - t0:.0f} s",
          flush=True)
    if a.expect_triangles is not None and len(faces) != a.expect_triangles:
        raise SystemExit(f"{a.name}: {len(faces)} triangles, published {a.expect_triangles}")
    if a.expect_about is not None and abs(len(faces) - a.expect_about) > 0.01 * a.expect_about:
        raise SystemExit(f"{a.name}: {len(faces)} triangles, published about {a.expect_about}")
    verts, faces, merged = weld(verts, faces)
    before = len(faces)
    faces = drop_collapsed(faces)
    verts, faces = compact(verts, faces)
    report.update(duplicate_vertices_merged=int(merged), collapsed_triangles_dropped=int(before - len(faces)),
                  vertices=int(len(verts)), triangles=int(len(faces)),
                  bounds_min=verts.min(axis=0).tolist(), bounds_max=verts.max(axis=0).tolist(), written=[])
    title = a.title or a.name
    src = f"Stanford 3D Scanning Repository, {a.archive.name} ({member})"
    if a.full:
        rec = write_obj(a.out_dir / f"{a.name}.obj.txt", verts, faces,
                        [f"{title}, converted by playground/183_curved_occlusion_statues/scripts/mesh_prep.py", src])
        rec.update(kind="full size")
        report["written"].append(rec)
        print(f"  wrote {rec['file']}: {rec['triangles']} triangles, {rec['bytes'] / 1e6:.0f} MB", flush=True)
    for target in a.targets:
        cell = cell_for_target(verts, faces, int(target))
        v2, f2 = cluster(verts, faces, cell)
        rec = write_obj(a.out_dir / f"{a.name}_{label_of(int(target))}.obj.txt", v2, f2,
                        [f"{title}, SIMPLIFIED by uniform vertex clustering (cell {cell:.6g}) from {len(faces)} triangles, "
                         f"by playground/183_curved_occlusion_statues/scripts/mesh_prep.py", src])
        rec.update(kind="simplified: uniform vertex clustering", target=int(target), cell=float(cell),
                   cell_share_of_extent=float(cell / (verts.max(axis=0) - verts.min(axis=0)).max()))
        report["written"].append(rec)
        print(f"  wrote {rec['file']}: {rec['triangles']} triangles (target {target}, cell {cell:.6g}), "
              f"{rec['bytes'] / 1e6:.0f} MB", flush=True)
    report["seconds"] = time.time() - t0
    (a.out_dir / f"{a.name}.prep.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"{a.name}: done in {report['seconds']:.0f} s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
