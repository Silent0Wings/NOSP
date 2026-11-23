"""Offline mesh previews for the ideas book (CPU only, numpy + Pillow, no machine learning).

Writes assets/meshes/<name>.png (600 x 450) for every mesh the runs use.
Run:  timeout 900 build/report_venv/Scripts/python.exe doc/repport/ideas_book/render_mesh_previews.py
Orthographic 3/4 view, flat Lambert shading, light grey on white, 2x supersampling,
numpy z-buffer (tiny triangles are splatted in bulk, larger ones rasterised one by one).
"""
import os
import sys
import time
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT = os.path.join(HERE, "assets", "meshes")
W, H, SS = 600, 450, 2

OBJAVERSE_FILE = "architecture_d541383370f147bfbbd4930152b15c14.obj"  # first entry of manifest.json

MESHES = [
    ("bunny", "external/3d/bunny.obj.txt"),
    ("dragon_res4", "external/3d/dragon_res4.obj.txt"),
    ("dragon_res3", "external/3d/dragon_res3.obj.txt"),
    ("dragon_res2", "external/3d/dragon_res2.obj.txt"),
    ("dragon_res1", "external/3d/dragon_res1.obj.txt"),
    ("curved_torus", "assets/models/curved_torus.obj.txt"),
    ("ellipsoid_cluster", "assets/models/ellipsoid_cluster.obj.txt"),
    ("elongated_diagonal", "assets/models/elongated_diagonal.obj.txt"),
    ("high_depth_complexity", "assets/models/high_depth_complexity.obj.txt"),
    ("suzanne_lvl_0", "assets/canonical/suzane_lvl_0.obj"),
    ("suzanne_lvl_1", "assets/canonical/suzane_lvl_1.obj"),
    ("sponza", "external/downloads/crytek_sponza/unpacked/sponza.obj"),
    ("objaverse_sample", "external/downloads/objaverse/meshes/" + OBJAVERSE_FILE),
]


def load_obj(path):
    verts, faces = [], []
    with open(path, "r", errors="replace") as fh:
        for line in fh:
            if line.startswith("v "):
                verts.append([float(t) for t in line.split()[1:4]])
            elif line.startswith("f "):
                idx = [int(t.split("/")[0]) for t in line.split()[1:]]
                idx = [i - 1 if i > 0 else len(verts) + i for i in idx]
                for k in range(1, len(idx) - 1):  # fan triangulation
                    faces.append((idx[0], idx[k], idx[k + 1]))
    return np.asarray(verts, np.float64), np.asarray(faces, np.int64)


def render(v, f):
    az, el = np.radians(35.0), np.radians(25.0)
    cam = np.array([np.sin(az) * np.cos(el), np.sin(el), np.cos(az) * np.cos(el)])  # towards camera
    right = np.cross([0, 1, 0], cam); right /= np.linalg.norm(right)
    up = np.cross(cam, right)
    c = (v.min(0) + v.max(0)) / 2
    x = (v - c) @ right; y = (v - c) @ up; z = (v - c) @ cam  # larger z = nearer
    w, h = W * SS, H * SS
    s = 0.94 * min(w / max(np.ptp(x), 1e-9), h / max(np.ptp(y), 1e-9))
    sx = (x - (x.min() + x.max()) / 2) * s + w / 2
    sy = h / 2 - (y - (y.min() + y.max()) / 2) * s
    p0, p1, p2 = f[:, 0], f[:, 1], f[:, 2]
    n = np.cross(v[p1] - v[p0], v[p2] - v[p0])
    ln = np.linalg.norm(n, axis=1); ok = ln > 1e-12
    n[ok] /= ln[ok, None]
    n *= np.where(n @ cam < 0, -1.0, 1.0)[:, None]  # two-sided
    light = np.array([-0.4, 0.8, 0.6]) + 0.0
    light = light / np.linalg.norm(light)
    # light direction fixed in camera frame: up-left-front
    ld = -0.45 * right + 0.65 * up + 0.6 * cam; ld /= np.linalg.norm(ld)
    shade = 0.22 + 0.78 * np.clip(n @ ld, 0, 1)
    col = (60 + 190 * shade).clip(0, 255)  # light grey range
    zb = np.full(w * h, -np.inf)
    img = np.full(w * h, 255.0)
    X = np.stack([sx[p0], sx[p1], sx[p2]], 1); Y = np.stack([sy[p0], sy[p1], sy[p2]], 1)
    Z = (z[p0] + z[p1] + z[p2]) / 3
    x0 = np.floor(X.min(1)).astype(int); x1 = np.floor(X.max(1)).astype(int)
    y0 = np.floor(Y.min(1)).astype(int); y1 = np.floor(Y.max(1)).astype(int)
    tiny = ((x1 - x0) <= 2) & ((y1 - y0) <= 2) & ok
    # bulk splat of tiny triangles over their bbox pixels
    ti = np.nonzero(tiny)[0]
    for dx in range(3):
        for dy in range(3):
            px = x0[ti] + dx; py = y0[ti] + dy
            m = (px <= x1[ti]) & (py <= y1[ti]) & (px >= 0) & (px < w) & (py >= 0) & (py < h)
            idx = py[m] * w + px[m]; zz = Z[ti][m]; cc = col[ti][m]
            np.maximum.at(zb, idx, zz)
            win = zz >= zb[idx]
            img[idx[win]] = cc[win]
    # larger triangles, one by one
    for t in np.nonzero(~tiny & ok)[0]:
        bx0, bx1 = max(x0[t], 0), min(x1[t], w - 1)
        by0, by1 = max(y0[t], 0), min(y1[t], h - 1)
        if bx0 > bx1 or by0 > by1:
            continue
        xa, xb, xc = X[t]; ya, yb, yc = Y[t]
        den = (yb - yc) * (xa - xc) + (xc - xb) * (ya - yc)
        if abs(den) < 1e-12:
            continue
        gx, gy = np.meshgrid(np.arange(bx0, bx1 + 1) + 0.5, np.arange(by0, by1 + 1) + 0.5)
        l1 = ((yb - yc) * (gx - xc) + (xc - xb) * (gy - yc)) / den
        l2 = ((yc - ya) * (gx - xc) + (xa - xc) * (gy - yc)) / den
        l3 = 1 - l1 - l2
        inside = (l1 >= -1e-9) & (l2 >= -1e-9) & (l3 >= -1e-9)
        if not inside.any():
            continue
        zz = l1 * z[p0[t]] + l2 * z[p1[t]] + l3 * z[p2[t]]
        flat = (gy.astype(int) * w + gx.astype(int))[inside]
        zi = zz[inside]
        win = zi > zb[flat]
        zb[flat[win]] = zi[win]
        img[flat[win]] = col[t]
    img = img.reshape(h, w)
    # thin dark outline where the silhouette meets the background
    bg = (zb == -np.inf).reshape(h, w)
    edge = np.zeros_like(bg)
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        edge |= np.roll(bg, (dy, dx), (0, 1))
    edge &= ~bg
    img[edge] = 70
    im = Image.fromarray(img.astype(np.uint8), "L").resize((W, H), Image.LANCZOS)
    return im.convert("RGB")


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, rel in MESHES:
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            print(f"SKIP {name}: missing {rel}")
            continue
        t0 = time.time()
        v, f = load_obj(path)
        im = render(v, f)
        im.save(os.path.join(OUT, name + ".png"))
        print(f"{name}: {len(v)} vertices, {len(f)} triangles, {time.time() - t0:.1f} s", flush=True)


if __name__ == "__main__":
    sys.exit(main())
