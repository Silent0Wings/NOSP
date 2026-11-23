"""Reduce the merged size-tier meshes (idea 95's T100k / T250k / T500k) to a size a browser loads fast.

numpy only. Method: weld vertices, vertex clustering on a uniform grid whose cell size is searched until the triangle
count is near the target, each cluster's vertex placed by a regularised quadric (Garland-Heckbert) solve, degenerate and
duplicate triangles removed. The reduced triangles are then cut into groups of about `--group` triangles by recursive
median splits of the triangle centres (the source files carry no group ids), and stored group after group so a group
is one contiguous range. Output: the format of nosp-winning-ideas/data/meshes/*.js plus `groupTris`.

Run (read only on the repository):
  timeout 900 build/objaverse_venv/Scripts/python.exe tools/site/decimate_meshes.py [--mesh T100k_1 ...] [--target 25000]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "playground" / "_output" / "95_occlusion_mesh_size_tiers" / "full" / "04_merge"
OUT = ROOT / ".dsh" / "artifacts" / "nosp-winning-ideas" / "data" / "meshes"


def read_obj(path: Path) -> tuple[np.ndarray, np.ndarray]:
    v, f = [], []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("v "):
                v.append(line.split()[1:4])
            elif line.startswith("f "):
                f.append([int(x.split("/")[0]) for x in line.split()[1:4]])
    return np.asarray(v, np.float64), np.asarray(f, np.int64) - 1


def weld(v: np.ndarray, f: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    key = np.round(v * 1e6).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return v[first], inv.reshape(-1)[f]


def cluster(v: np.ndarray, f: np.ndarray, cell: float) -> tuple[np.ndarray, np.ndarray]:
    lo = v.min(0)
    ijk = np.floor((v - lo) / cell).astype(np.int64)
    dims = ijk.max(0) + 1
    key = (ijk[:, 0] * dims[1] + ijk[:, 1]) * dims[2] + ijk[:, 2]
    uniq, inv = np.unique(key, return_inverse=True)
    n = len(uniq)
    # Quadric of every face plane, summed per cluster (area weighted), plus a weak pull to the cluster mean.
    p0, p1, p2 = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    nrm = np.cross(p1 - p0, p2 - p0)
    area2 = np.linalg.norm(nrm, axis=1)
    nn = nrm / np.maximum(area2, 1e-30)[:, None]
    d = -(nn * p0).sum(1)
    pl = np.concatenate([nn, d[:, None]], axis=1)
    Q = (pl[:, :, None] * pl[:, None, :]) * area2[:, None, None]
    Qv = np.zeros((n, 4, 4))
    for k in range(3):
        np.add.at(Qv, inv[f[:, k]], Q)
    cnt = np.bincount(inv, minlength=n).astype(np.float64)
    mean = np.zeros((n, 3))
    np.add.at(mean, inv, v)
    mean /= cnt[:, None]
    scale = np.trace(Qv[:, :3, :3], axis1=1, axis2=2) / 3.0 + 1e-30
    lam = 0.05 * scale
    A = Qv[:, :3, :3] + lam[:, None, None] * np.eye(3)
    b = -Qv[:, :3, 3] + lam[:, None] * mean
    try:
        x = np.linalg.solve(A, b[:, :, None])[:, :, 0]
    except np.linalg.LinAlgError:
        x = mean
    # Keep the solution inside the cluster's cell neighbourhood, else fall back to the mean.
    bad = np.linalg.norm(x - mean, axis=1) > cell * 0.9
    x[bad] = mean[bad]
    nf = inv[f]
    ok = (nf[:, 0] != nf[:, 1]) & (nf[:, 1] != nf[:, 2]) & (nf[:, 0] != nf[:, 2])
    nf = nf[ok]
    s = np.sort(nf, axis=1)
    _, keep = np.unique(s, axis=0, return_index=True)
    nf = nf[np.sort(keep)]
    return x, nf


def decimate(v: np.ndarray, f: np.ndarray, target: int) -> tuple[np.ndarray, np.ndarray, float]:
    ext = (v.max(0) - v.min(0)).max()
    lo, hi = ext / 2000.0, ext / 4.0
    best = None
    for _ in range(18):
        mid = (lo * hi) ** 0.5
        x, nf = cluster(v, f, mid)
        if best is None or abs(len(nf) - target) < abs(len(best[1]) - target):
            best = (x, nf, mid)
        if len(nf) > target:
            lo = mid
        else:
            hi = mid
        if abs(len(nf) - target) < target * 0.02:
            break
    x, nf, cell = best
    used = np.unique(nf)
    remap = np.full(len(x), -1, np.int64)
    remap[used] = np.arange(len(used))
    return x[used], remap[nf], cell


def make_groups(v: np.ndarray, f: np.ndarray, size: int) -> tuple[np.ndarray, np.ndarray]:
    """Recursive median split of triangle centres into groups of about `size` triangles. Returns (order, counts)."""
    c = v[f].mean(1)
    order, counts = [], []

    def rec(idx: np.ndarray) -> None:
        if len(idx) <= size:
            order.append(idx)
            counts.append(len(idx))
            return
        pts = c[idx]
        axis = int(np.argmax(pts.max(0) - pts.min(0)))
        o = idx[np.argsort(pts[:, axis], kind="stable")]
        h = len(o) // 2
        rec(o[:h])
        rec(o[h:])

    rec(np.arange(len(f)))
    return np.concatenate(order), np.asarray(counts, np.int64)


def write_js(name: str, mesh: str, src: Path, src_tris: int, v: np.ndarray, f: np.ndarray, counts: np.ndarray, cell: float, out: Path) -> int:
    key = f"tier_{mesh}_decimated"
    verts = np.round(v, 4).ravel().tolist()
    verts = [int(x) if x == int(x) else x for x in verts]
    data = {
        "name": key,
        "source": str(src.relative_to(ROOT)).replace("\\", "/"),
        "sourceTriangles": int(src_tris),
        "triangles": int(len(f)),
        "simplified": True,
        "method": "weld, vertex clustering (cell %.4f) with a quadric vertex per cluster, then groups by median splits" % cell,
        "groupTris": counts.tolist(),
        "verts": verts,
        "faces": f.ravel().tolist(),
    }
    body = json.dumps(data, separators=(",", ":"))
    text = (
        f"// Decimated copy of idea 95's merged mesh {mesh} (source: {data['source']}).\n"
        f"// Source triangles: {src_tris}. Decimated triangles: {len(f)}. Method: {data['method']}.\n"
        f"// {len(counts)} groups of about {int(counts.mean())} triangles (the source has no group ids), triangles stored group after group;\n"
        f"// groupTris[g] = triangle count of group g. Made by tools/site/decimate_meshes.py; shape preview only, the runs used the full mesh.\n"
        "window.NOSP_MESHES = window.NOSP_MESHES || {};\n"
        f"window.NOSP_MESHES['{key}'] = {body};\n"
    )
    path = out / f"{key}.js"
    path.write_text(text, encoding="utf-8")
    return path.stat().st_size


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mesh", nargs="*", default=["T100k_1", "T100k_2"])
    ap.add_argument("--target", type=int, default=25000)
    ap.add_argument("--group", type=int, default=64)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    for m in a.mesh:
        src = SRC / f"{m}.obj"
        v, f = read_obj(src)
        n0 = len(f)
        v, f = weld(v, f)
        x, nf, cell = decimate(v, f, a.target)
        order, counts = make_groups(x, nf, a.group)
        nf = nf[order]
        size = write_js(m, m, src, n0, x, nf, counts, cell, a.out)
        print(f"{m}: {n0} -> {len(nf)} triangles, {len(x)} vertices, {len(counts)} groups, {size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
