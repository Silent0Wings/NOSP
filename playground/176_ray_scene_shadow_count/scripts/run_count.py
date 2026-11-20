#!/usr/bin/env python3
"""Idea 176: the counted run of the root-split tree winners on the scene's sun shadow rays.

COUNTS ONLY. No timer, no gate, no training, no network. Every number is a count of box tests, node visits and
triangle tests (composite = 1.0 x box + 1.2 x triangle, as idea 75).

Stages (run in this order; `all` runs them all):
  inputs    triangles of the nine pool meshes, the instance layouts (idea 166), fit views (240 directions x 2 shells,
            per mesh), panel sample rays, shadow rays per scene size and sun
  fit       per mesh: idea 75's counting tool on the fit views (153 root planes, joined costs) and the default-SAH
            counts on the same views (engine counts, as 75)
  panel     best panel member per mesh on a separate ray sample (not the test rays)
  picks     per object and sun: idea 76's kNN over the mesh's fit views, key = the sun in the object's own frame
  count S   all four arms, any-hit and closest-hit, for one scene size (S10, S40, S160), one line per case
  selfcheck arms agree, mixed-mesh swap, top tree against brute force, rigid round trip
  report    count_summary.json and count_report.md (gains, bootstrap, decision line)

Usage: tools/training/.venv/Scripts/python.exe playground/176_ray_scene_shadow_count/scripts/run_count.py STAGE
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import count_math as cm  # noqa: E402
from hash_draws import HashStream  # noqa: E402

IDEA = HERE.parent
ROOT = IDEA.parents[1]
OUT = ROOT / "playground" / "_output" / "176_ray_scene_shadow_count"
BIN = ROOT / "build-variants" / "x176" / "bin"
TOOL_COUNT = BIN / "nosp_x176_count.exe"     # idea 75's counting tool, a copy (reproduction check; the 75 rule)
TOOL_SHADOW = BIN / "nosp_x176_shadow.exe"   # shadow walks, four arms, self-checks
SCENE = ROOT / "playground" / "_output" / "166_real_scene_harness" / "scene_build"
KNN_SRC = ROOT / "playground" / "76_fair_knn_lookup" / "scripts"

SIZES = ["S10", "S40", "S160"]
SUNS = [
    {"id": 1, "az": 222.3910, "el": 51.3306, "seed": 1337},
    {"id": 2, "az": 169.2327, "el": 59.1306, "seed": 2024},
    {"id": 3, "az": 116.5798, "el": 36.0340, "seed": 7},
]
RAYS_PER_CASE = 60000        # shadow rays per scene size and sun
SURFACE_FRACTION = 0.6       # the rest are ground rays
FIT_DIRS = 240               # directions per mesh (the stored views' generator has 240 too)
FIT_SHELLS = [1.0, 4.0]      # camera distance in units of R_auto
FIT_RAYS = 64                # 64 x 64 rays per fit view (as idea 75)
PANEL_RAYS_PER_SUN = 1500
THREADS = 4
CT, CI = 1.0, 1.2
K_GRID = [1, 3, 5, 9, 15]
LAM_GRID = [0.0, 0.5, 2.0, 8.0]
BOOT = 1000
R_AUTO_FACTOR = 1.15
SIN_22_5 = math.sin(math.radians(22.5))


def log(msg: str) -> None:
    print(time.strftime("%H:%M:%S") + " " + msg, flush=True)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sun_dir(az_deg: float, el_deg: float) -> np.ndarray:
    """Unit vector towards the sun, idea 169's convention: (cos el sin az, sin el, cos el cos az)."""
    a = math.radians(az_deg)
    e = math.radians(el_deg)
    return np.array([math.cos(e) * math.sin(a), math.sin(e), math.cos(e) * math.cos(a)])


def run(cmd, cwd=ROOT, log_path: Path = None) -> None:
    """Run a tool in the foreground; stderr and stdout go to log_path when given."""
    t0 = time.time()
    if log_path is not None:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(log_path, "w", encoding="utf-8") as lf:
            res = subprocess.run([str(c) for c in cmd], cwd=str(cwd), stdout=lf, stderr=subprocess.STDOUT)
    else:
        res = subprocess.run([str(c) for c in cmd], cwd=str(cwd))
    log(f"  {Path(str(cmd[0])).name} exit {res.returncode} in {time.time() - t0:.1f} s")
    if res.returncode not in (0,):
        raise SystemExit(f"tool failed: {cmd[0]} (exit {res.returncode})")


def load_layout_meta():
    s10 = json.load(open(SCENE / "S10.json", encoding="utf-8"))
    names = list(s10["pool"].keys())
    paths = [s10["pool"][n]["path"] for n in names]
    return names, paths


def load_tris(name: str) -> np.ndarray:
    v = np.fromfile(OUT / "inputs" / "tris" / f"{name}_tris.f64", dtype="<f8")
    return v.reshape(-1, 3, 3)


def rigid_world_box(R: np.ndarray, T: np.ndarray, lo: np.ndarray, hi: np.ndarray):
    corners = []
    for c in range(8):
        p = np.array([hi[a] if (c >> a) & 1 else lo[a] for a in range(3)])
        corners.append(R @ p + T)
    corners = np.array(corners)
    return corners.min(axis=0) - 1e-4, corners.max(axis=0) + 1e-4


def read_instances(size: str):
    """Rows: instance, mesh id, 3 x 4 object-to-world matrix (as the C++ tool reads it)."""
    rows = list(csv.DictReader(open(OUT / "inputs" / f"instances_{size}.csv", encoding="utf-8")))
    R = np.zeros((len(rows), 3, 3))
    T = np.zeros((len(rows), 3))
    mesh = np.zeros(len(rows), dtype=int)
    for i, r in enumerate(rows):
        mesh[i] = int(r["mesh"])
        M = np.array([[float(r[f"m{a}{b}"]) for b in range(4)] for a in range(3)])
        R[i] = M[:, :3]
        T[i] = M[:, 3]
    return R, T, mesh


# ---- stage inputs -----------------------------------------------------------------------------

def sample_surface(rng, n, tris_obj, R, T, sun):
    """n surface points of one instance, facing the sun (world normal . sun > 0.02). Area-weighted triangles."""
    e1 = tris_obj[:, 1] - tris_obj[:, 0]
    e2 = tris_obj[:, 2] - tris_obj[:, 0]
    area = 0.5 * np.linalg.norm(np.cross(e1, e2), axis=1)
    cdf = np.cumsum(area)
    cdf /= cdf[-1]
    origins, count = [], 0
    while count < n:
        m = max(4 * (n - count), 64)
        tri = np.searchsorted(cdf, rng.uniform(m), side="right").clip(0, len(tris_obj) - 1)
        r1 = rng.uniform(m)
        r2 = rng.uniform(m)
        a = 1.0 - np.sqrt(r1)
        b = np.sqrt(r1) * (1.0 - r2)
        c = np.sqrt(r1) * r2
        p_o = a[:, None] * tris_obj[tri, 0] + b[:, None] * tris_obj[tri, 1] + c[:, None] * tris_obj[tri, 2]
        n_o = np.cross(e1[tri], e2[tri])
        n_o /= np.maximum(np.linalg.norm(n_o, axis=1, keepdims=True), 1e-300)
        n_w = n_o @ R.T
        p_w = p_o @ R.T + T
        keep = (n_w @ sun) > 0.02
        if keep.any():
            origins.append(p_w[keep] + 1e-3 * n_w[keep])
            count += int(keep.sum())
    return np.concatenate(origins)[:n]


def stage_inputs() -> None:
    names, paths = load_layout_meta()
    (OUT / "inputs" / "tris").mkdir(parents=True, exist_ok=True)
    (OUT / "inputs" / "fit").mkdir(parents=True, exist_ok=True)
    with open(OUT / "inputs" / "meshes.csv", "w", encoding="utf-8", newline="") as f:
        f.write("mesh_id,name,path\n")
        for i, (n, p) in enumerate(zip(names, paths)):
            f.write(f"{i},{n},{p}\n")
    run([TOOL_SHADOW, "--dump", "--meshes", OUT / "inputs" / "meshes.csv", "--out-dir", OUT / "inputs" / "tris"],
        log_path=OUT / "logs" / "dump.log")
    tris = {n: load_tris(n) for n in names}

    # Layouts (idea 166): one row per object.
    for size in SIZES:
        d = json.load(open(SCENE / f"{size}.json", encoding="utf-8"))
        with open(OUT / "inputs" / f"instances_{size}.csv", "w", encoding="utf-8", newline="") as f:
            f.write("instance,mesh,m00,m01,m02,m03,m10,m11,m12,m13,m20,m21,m22,m23\n")
            for k, o in enumerate(d["objects"]):
                mid = names.index(o["mesh"])
                M = o["transform"]
                vals = [M[a][b] for a in range(3) for b in range(4)]
                f.write(f"{k},{mid}," + ",".join(f"{v:.17g}" for v in vals) + "\n")
        log(f"layout {size}: {len(d['objects'])} objects")

    # Fit views per mesh: directions on a Fibonacci sphere, two shells, camera on the sphere looking at the centre.
    golden = math.pi * (3.0 - math.sqrt(5.0))
    dirs = []
    for i in range(FIT_DIRS):
        y = 1.0 - 2.0 * (i + 0.5) / FIT_DIRS
        rr = math.sqrt(max(0.0, 1.0 - y * y))
        th = golden * i
        dirs.append((rr * math.cos(th), y, rr * math.sin(th)))
    dirs = np.array(dirs)
    for n in names:
        t = tris[n].reshape(-1, 3)
        lo, hi = t.min(axis=0), t.max(axis=0)
        centre = 0.5 * (lo + hi)
        half_diag = 0.5 * np.linalg.norm(hi - lo)
        r_auto = R_AUTO_FACTOR * half_diag / SIN_22_5
        rows = []
        meta = []
        for s_i, shell in enumerate(FIT_SHELLS):
            for i, u in enumerate(dirs):
                v = len(rows)
                pos = centre + shell * r_auto * u
                up = np.array([0.0, 1.0, 0.0]) if abs(u[1]) < 0.99 else np.array([0.0, 0.0, 1.0])
                az = math.degrees(math.atan2(u[0], u[2]))
                el = math.degrees(math.asin(max(-1.0, min(1.0, u[1]))))
                rows.append(f"{v},{pos[0]:.9g},{pos[1]:.9g},{pos[2]:.9g},{centre[0]:.9g},{centre[1]:.9g},"
                            f"{centre[2]:.9g},{up[0]:.9g},{up[1]:.9g},{up[2]:.9g},45,{az:.9g},{el:.9g},"
                            f"{shell * r_auto:.9g}")
                meta.append((v, i, s_i))
        with open(OUT / "inputs" / "fit" / f"{n}_poses.csv", "w", encoding="utf-8") as f:
            f.write(f"# poses={len(rows)} mesh_sha256=none path=fit path_params=shells={FIT_SHELLS}\n")
            f.write("index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius\n")
            f.write("\n".join(rows) + "\n")
        with open(OUT / "inputs" / "fit" / f"{n}_views.csv", "w", encoding="utf-8") as f:
            f.write("view,direction,shell\n")
            for v, i, s_i in meta:
                f.write(f"{v},{i},{s_i}\n")

    # Panel sample: separate rays per mesh (object frame, identity), one set per sun, seed 9000 + sun.
    panel = []
    for mid, n in enumerate(names):
        t = tris[n]
        for sun in SUNS:
            rng = HashStream("176:panel", 9000 + sun["seed"] + mid)
            s = sun_dir(sun["az"], sun["el"])
            pts = sample_surface(rng, PANEL_RAYS_PER_SUN, t, np.eye(3), np.zeros(3), s)
            for p in pts:
                panel.append([mid, 0.0, p[0], p[1], p[2], s[0], s[1], s[2]])
    np.array(panel, dtype="<f8").tofile(OUT / "inputs" / "panel_rays.f64")
    log(f"panel sample: {len(panel)} rays")

    # Shadow rays per scene size and sun: surface points of random objects (facing the sun) and ground points
    # between the objects (y = 0, outside every object's footprint).
    for si, size in enumerate(SIZES):
        d = json.load(open(SCENE / f"{size}.json", encoding="utf-8"))
        R, T, mesh = read_instances(size)
        sb = d["scene_box"]
        gmin = np.array(sb["min"])
        gmax = np.array(sb["max"])
        wb = []
        for k in range(len(mesh)):
            t = tris[names[mesh[k]]].reshape(-1, 3)
            lo, hi = t.min(axis=0), t.max(axis=0)
            wb.append(rigid_world_box(R[k], T[k], lo, hi))
        for sun in SUNS:
            rng = HashStream("176:shadow", sun["seed"] * 10 + si)
            s = sun_dir(sun["az"], sun["el"])
            n_surf = int(RAYS_PER_CASE * SURFACE_FRACTION)
            n_ground = RAYS_PER_CASE - n_surf
            surf = []
            per_inst = np.bincount(rng.integers(0, len(mesh), n_surf), minlength=len(mesh))
            for k in range(len(mesh)):
                if per_inst[k] == 0:
                    continue
                t = tris[names[mesh[k]]]
                pts = sample_surface(rng, int(per_inst[k]), t, R[k], T[k], s)
                surf.append(pts)
            surf = np.concatenate(surf)
            # Ground points outside the footprints of every object.
            ground = []
            need = n_ground
            while need > 0:
                x = rng.uniform(4 * need, gmin[0], gmax[0])
                z = rng.uniform(4 * need, gmin[2], gmax[2])
                ok = np.ones(len(x), dtype=bool)
                for lo_w, hi_w in wb:
                    ok &= ~((x >= lo_w[0]) & (x <= hi_w[0]) & (z >= lo_w[2]) & (z <= hi_w[2]))
                g = np.stack([x[ok], np.full(ok.sum(), 1e-3), z[ok]], axis=1)[:need]
                ground.append(g)
                need -= len(g)
            ground = np.concatenate(ground)
            rows = np.zeros((RAYS_PER_CASE, 7))
            rows[:, 0] = np.concatenate([np.zeros(len(surf)), np.ones(len(ground))])
            pts = np.concatenate([surf, ground])
            rows[:, 1:4] = pts
            rows[:, 4:7] = s
            rows = rng.shuffled(rows)
            name = f"{size}_sun{sun['id']}"
            rows.astype("<f8").tofile(OUT / "inputs" / f"rays_{name}.f64")
            log(f"rays {name}: {len(surf)} surface + {len(ground)} ground")
    json.dump({"rays_per_case": RAYS_PER_CASE, "surface_fraction": SURFACE_FRACTION,
               "suns": SUNS, "sizes": SIZES, "fit_dirs": FIT_DIRS, "fit_shells": FIT_SHELLS, "fit_rays": FIT_RAYS,
               "panel_rays_per_sun": PANEL_RAYS_PER_SUN, "ct": CT, "ci": CI, "k_grid": K_GRID,
               "lam_grid": LAM_GRID},
              open(OUT / "inputs" / "inputs_meta.json", "w", encoding="utf-8"), indent=2)


# ---- stage fit --------------------------------------------------------------------------------

def stage_fit() -> None:
    names, paths = load_layout_meta()
    for n, p in zip(names, paths):
        fdir = OUT / "fit" / n
        fdir.mkdir(parents=True, exist_ok=True)
        poses = OUT / "inputs" / "fit" / f"{n}_poses.csv"
        run([TOOL_COUNT, "--poses", poses, "--out", fdir / "x176", "--mesh", p, "--rays", FIT_RAYS,
             "--bucket", 4, "--bins", 16, "--ct", CT, "--ci", CI, "--threads", THREADS],
            log_path=fdir / "count75.log")
        run([TOOL_SHADOW, "--sah-fit", "--poses", poses, "--mesh", p, "--rays", FIT_RAYS, "--bucket", 4,
             "--depth", 48, "--out", fdir / "sah.csv"], log_path=fdir / "sah.log")


# ---- stage panel ------------------------------------------------------------------------------

def stage_panel() -> None:
    run([TOOL_SHADOW, "--panel-select", "--meshes", OUT / "inputs" / "meshes.csv",
         "--panel-rays", OUT / "inputs" / "panel_rays.f64", "--out", OUT / "panel_choice.csv"],
        log_path=OUT / "logs" / "panel.log")


# ---- stage picks ------------------------------------------------------------------------------

def load_knn():
    sys.path.insert(0, str(KNN_SRC))
    import knn_core  # idea 76's kNN lookup, read-only import (its frozen fit_predict)
    return knn_core


def load_fit(name: str):
    """Fit costs (views x 153, NaN -> inf), default-SAH per view, unit view direction, shell, direction index."""
    fdir = OUT / "fit" / name
    costs = np.fromfile(fdir / "x176_costs.bin", dtype="<f8")
    views = len(costs) // 153
    costs = np.where(np.isfinite(costs), costs, np.inf).reshape(views, 153)
    sah = np.array([float(r["sah_composite"]) for r in csv.DictReader(open(fdir / "sah.csv", encoding="utf-8"))])
    dirs = np.zeros((views, 3))
    shell = np.zeros(views, dtype=int)
    didx = np.zeros(views, dtype=int)
    for r in csv.DictReader(open(OUT / "inputs" / "fit" / f"{name}_views.csv", encoding="utf-8")):
        v = int(r["view"])
        didx[v] = int(r["direction"])
        shell[v] = int(r["shell"])
    for r in csv.DictReader(l for l in open(OUT / "inputs" / "fit" / f"{name}_poses.csv", encoding="utf-8")
                                if not l.startswith("#")):
        v = int(r["index"])
        d = np.array([float(r["px"]), float(r["py"]), float(r["pz"])]) - np.array(
            [float(r["tx"]), float(r["ty"]), float(r["tz"])])
        dirs[v] = d / np.linalg.norm(d)
    return costs, sah, dirs, shell, didx


def tune_mesh(knn, costs, sah, dirs, shell, didx):
    """Pick k and lam by a split of the fit views: even directions fit, odd directions score (pooled cost / SAH)."""
    fit = np.where(didx % 2 == 0)[0]
    val = np.where(didx % 2 == 1)[0]
    data = SimpleNamespace(key_direction=dirs, key_log_radius=np.zeros(len(dirs)), shell_id=shell, sah=sah)
    best = None
    table = []
    for k in K_GRID:
        for lam in LAM_GRID:
            picks = knn.fit_predict(data, fit, val, costs, k, 0.0, lam)
            ratio = float(costs[val, picks].sum() / sah[val].sum())
            table.append({"k": k, "lam": lam, "val_ratio": ratio})
            if best is None or ratio < best[0]:
                best = (ratio, k, lam)
    return {"k": best[1], "lam": best[2], "val_ratio": best[0], "grid": table}


def stage_picks() -> None:
    knn = load_knn()
    names, _ = load_layout_meta()
    tune = {}
    for n in names:
        costs, sah, dirs, shell, didx = load_fit(n)
        tune[n] = tune_mesh(knn, costs, sah, dirs, shell, didx)
        log(f"tuned {n}: k {tune[n]['k']} lam {tune[n]['lam']} (validation ratio {tune[n]['val_ratio']:.4f})")
    (OUT / "picks").mkdir(parents=True, exist_ok=True)
    json.dump(tune, open(OUT / "picks" / "tune.json", "w", encoding="utf-8"), indent=1)
    cache = {n: load_fit(n) for n in names}
    for size in SIZES:
        R, T, mesh = read_instances(size)
        for sun in SUNS:
            s = sun_dir(sun["az"], sun["el"])
            with open(OUT / "picks" / f"picks_{size}_sun{sun['id']}.csv", "w", encoding="utf-8") as f:
                f.write("instance,plane\n")
                for k in range(len(mesh)):
                    name = names[mesh[k]]
                    costs, sah, dirs, shell, didx = cache[name]
                    key = R[k].T @ s          # the sun in the object's own frame
                    key = key / np.linalg.norm(key)
                    data = SimpleNamespace(key_direction=np.vstack([dirs, key[None, :]]),
                                           key_log_radius=np.zeros(len(dirs) + 1), shell_id=np.zeros(len(dirs) + 1, dtype=int),
                                           sah=np.concatenate([sah, [1.0]]))
                    q = np.array([len(dirs)])
                    fitrows = np.arange(len(dirs))
                    t = tune[name]
                    plane = int(knn.fit_predict(data, fitrows, q, costs, t["k"], 0.0, t["lam"])[0])
                    f.write(f"{k},{plane}\n")
            log(f"picks {size} sun {sun['id']} written")


# ---- stage count ------------------------------------------------------------------------------

def stage_count(size: str) -> None:
    cases = OUT / "inputs" / f"cases_{size}.csv"
    inst = OUT / "inputs" / f"instances_{size}.csv"
    with open(cases, "w", encoding="utf-8", newline="") as f:
        f.write("case,instances,rays,picks\n")
        for sun in SUNS:
            name = size + "_sun" + str(sun["id"])
            rays = OUT / "inputs" / ("rays_" + name + ".f64")
            picks = OUT / "picks" / ("picks_" + size + "_sun" + str(sun["id"]) + ".csv")
            f.write(f"{name},{inst},{rays},{picks}\n")
    (OUT / "counts").mkdir(parents=True, exist_ok=True)
    run([TOOL_SHADOW, "--count", "--meshes", OUT / "inputs" / "meshes.csv",
         "--panel-choice", OUT / "panel_choice.csv", "--cases", cases, "--out-dir", OUT / "counts"],
        log_path=OUT / "logs" / f"count_{size}.log")


def stage_reproduce() -> None:
    """Step 1: the copied 75 code on idea 75's own bunny views must give 75's recorded counts (0 difference), and the
    default SAH (config B) must give idea 72's default-sah column (0 difference)."""
    d = OUT / "reproduce" / "bunny"
    d.mkdir(parents=True, exist_ok=True)
    poses = ROOT / "playground" / "_output" / "72_baseline_panel" / "full" / "02_measure" / "bunny" / "poses.csv"
    run([TOOL_COUNT, "--poses", poses, "--out", d / "x176", "--rays", 64, "--bucket", 4, "--bins", 16,
         "--ct", CT, "--ci", CI, "--threads", THREADS], log_path=d / "tool.log")
    run([TOOL_SHADOW, "--sah-fit", "--poses", poses, "--mesh", "external/3d/bunny.obj.txt", "--rays", 64,
         "--bucket", 4, "--depth", 48, "--out", d / "sah_fit_bunny.csv"], log_path=d / "sah.log")
    rec = ROOT / "playground" / "_output" / "75_root_split_bvh_index" / "full" / "02_measure" / "bunny"
    lines = []
    for mine, theirs in [("x176_costs.bin", "x75_costs.bin"), ("x176_plain.csv", "x75_plain.csv"),
                         ("x176_planes.csv", "x75_planes.csv")]:
        same = (d / mine).read_bytes() == (rec / theirs).read_bytes()
        lines.append(f"{mine} vs idea 75 {theirs}: {'identical' if same else 'DIFFERENT'}")
    z = np.load(ROOT / "playground" / "_output" / "72_baseline_panel" / "full" / "02_measure" / "bunny" / "costs.npz")
    sah = np.array([float(r["sah_composite"]) for r in csv.DictReader(open(d / "sah_fit_bunny.csv", encoding="utf-8"))])
    lines.append(f"default SAH (config B) vs idea 72 default-sah: max abs difference {np.abs(sah - z['default-sah']).max():.3g} "
                 f"over {len(sah)} views")
    plain = np.array([float(r["plain_composite"]) for r in csv.DictReader(open(d / "x176_plain.csv", encoding="utf-8"))])
    lines.append(f"bvh-index (config B) vs idea 72 bvh-index: max abs difference {np.abs(plain - z['bvh-index']).max():.3g}")
    (d / "check.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for ln in lines:
        log("reproduce: " + ln)


def stage_selfcheck() -> None:
    name = "S10_sun1"
    lines = ["case,instances,rays,picks",
             f"{name},{OUT / 'inputs' / 'instances_S10.csv'},{OUT / 'inputs' / ('rays_' + name + '.f64')},"
             f"{OUT / 'picks' / 'picks_S10_sun1.csv'}"]
    one = OUT / "selfcheck" / "case_row.csv"
    one.parent.mkdir(parents=True, exist_ok=True)
    one.write_text(lines[0] + "\n" + lines[1] + "\n", encoding="utf-8")
    run([TOOL_SHADOW, "--self-check", "--meshes", OUT / "inputs" / "meshes.csv",
         "--panel-choice", OUT / "panel_choice.csv", "--case-row", one, "--out-dir", OUT / "selfcheck"],
        log_path=OUT / "selfcheck" / "selfcheck_S10_sun1.log")


# ---- stage report -----------------------------------------------------------------------------

ARMS = ["sah_default", "bvh_index", "best_panel", "rule75_sun"]
BASE = ["sah_default", "bvh_index", "best_panel"]
WORDS = 49


def load_case(name: str):
    raw = np.fromfile(OUT / "counts" / f"{name}_counts.u32", dtype="<u4")
    return raw.reshape(-1, WORDS)


def arm_arrays(rec: np.ndarray, arm: int):
    b = arm * 12
    any_ = dict(top_box=rec[:, b + 0].astype(float), top_vis=rec[:, b + 1].astype(float),
                mesh_box=rec[:, b + 2].astype(float), mesh_vis=rec[:, b + 3].astype(float),
                mesh_tri=rec[:, b + 4].astype(float), occ=rec[:, b + 5].astype(float))
    cl = dict(top_box=rec[:, b + 6].astype(float), top_vis=rec[:, b + 7].astype(float),
              mesh_box=rec[:, b + 8].astype(float), mesh_vis=rec[:, b + 9].astype(float),
              mesh_tri=rec[:, b + 10].astype(float), t_bits=rec[:, b + 11])
    return any_, cl


def composite(box, tri):
    return CT * box + CI * tri


def stage_report() -> None:
    summary = {"idea": "176_ray_scene_shadow_count", "kind": "count only (no timing, no gate)",
               "ct": CT, "ci": CI, "rays_per_case": RAYS_PER_CASE, "cases": {}, "pooled": {}}
    per_case_any = {}   # case -> {arm: per-ray composite (any-hit, total)}
    per_case_inside = {}
    per_case_cl = {}
    rows_table = []
    for size in SIZES:
        for sun in SUNS:
            name = f"{size}_sun{sun['id']}"
            rec = load_case(name)
            n = len(rec)
            hits_any_box = rec[:, 48] > 0
            entry = {"rays": n, "share_rays_hitting_any_object_box_pct": 100.0 * hits_any_box.mean(), "arms": {}}
            tot_any, in_any, tot_cl = {}, {}, {}
            for a, arm in enumerate(ARMS):
                an, cl = arm_arrays(rec, a)
                box_top = an["top_box"]
                box_mesh = an["mesh_box"]
                tot_any[arm] = composite(box_top + box_mesh, an["mesh_tri"])
                in_any[arm] = composite(box_mesh, an["mesh_tri"])
                tot_cl[arm] = composite(cl["top_box"] + cl["mesh_box"], cl["mesh_tri"])
                entry["arms"][arm] = {
                    "box_tests_per_ray_top": float(box_top.mean()),
                    "box_tests_per_ray_inside_meshes": float(box_mesh.mean()),
                    "box_tests_per_ray_total": float((box_top + box_mesh).mean()),
                    "node_visits_per_ray": float((an["top_vis"] + an["mesh_vis"]).mean()),
                    "triangle_tests_per_ray": float(an["mesh_tri"].mean()),
                    "composite_per_ray_any": float(tot_any[arm].mean()),
                    "composite_per_ray_closest": float(tot_cl[arm].mean()),
                    "occluded_share_pct": float(100.0 * an["occ"].mean()),
                }
                rows_table.append((name, arm, entry["arms"][arm]))
            base_totals = {arm: float(tot_any[arm].sum()) for arm in ARMS}
            strongest = cm.strongest_baseline({b: base_totals[b] for b in BASE})
            entry["strongest_baseline_this_case"] = strongest
            entry["gain_vs_baseline_pct"] = {}
            for b in BASE:
                entry["gain_vs_baseline_pct"][b] = {
                    "total": cm.gain_percent(base_totals["rule75_sun"], base_totals[b]),
                    "inside_meshes": cm.gain_percent(float(in_any["rule75_sun"].sum()), float(in_any[b].sum())),
                    "closest_total": cm.gain_percent(float(tot_cl["rule75_sun"].sum()), float(tot_cl[b].sum())),
                }
            summary["cases"][name] = entry
            per_case_any[name] = tot_any
            per_case_inside[name] = in_any
            per_case_cl[name] = tot_cl
            log(f"report {name}: {n} rays")

    # Pooled over all nine cases; bootstrap over rays inside each case.
    pooled_totals = {arm: float(sum(per_case_any[c][arm].sum() for c in per_case_any)) for arm in ARMS}
    pooled_in = {arm: float(sum(per_case_inside[c][arm].sum() for c in per_case_inside)) for arm in ARMS}
    strongest = cm.strongest_baseline({b: pooled_totals[b] for b in BASE})
    gain_strongest = cm.gain_percent(pooled_totals["rule75_sun"], pooled_totals[strongest])
    rule_cases = [per_case_any[c]["rule75_sun"] for c in per_case_any]
    base_cases = [per_case_any[c][strongest] for c in per_case_any]
    lo, hi = cm.bootstrap_gain(rule_cases, base_cases, BOOT, seed=1176)
    line = cm.decision_line(gain_strongest, lo, hi)
    pooled = {"totals_composite": pooled_totals, "inside_meshes_composite": pooled_in,
              "strongest_baseline": strongest,
              "gain_vs_strongest_total_pct": gain_strongest, "bootstrap_95_range_pct": [lo, hi],
              "gain_vs_each_baseline_total_pct": {b: cm.gain_percent(pooled_totals["rule75_sun"], pooled_totals[b])
                                                  for b in BASE},
              "gain_vs_each_baseline_inside_meshes_pct": {b: cm.gain_percent(pooled_in["rule75_sun"], pooled_in[b])
                                                          for b in BASE},
              "decision_line": line}
    ranges = {}
    for b in BASE:
        rc = [per_case_any[c]["rule75_sun"] for c in per_case_any]
        bc = [per_case_any[c][b] for c in per_case_any]
        ranges[b] = list(cm.bootstrap_gain(rc, bc, BOOT, seed=1176))
    pooled["bootstrap_95_range_pct_vs_each_baseline"] = ranges
    summary["pooled"] = pooled
    summary["panel_choice"] = list(csv.DictReader(open(OUT / "panel_choice.csv", encoding="utf-8")))
    summary["picks_tuning"] = json.load(open(OUT / "picks" / "tune.json", encoding="utf-8"))
    json.dump(summary, open(OUT / "count_summary.json", "w", encoding="utf-8"), indent=1)

    md = ["# Idea 176: the counted run (sun shadow rays, four arms)", "",
          "Counts only: box tests, node visits, triangle tests. No timer, no gate.", "",
          "## Decision", "", f"`{line}`", "",
          f"Strongest baseline (pooled): `{strongest}`. Gain of `rule75_sun` against it: {gain_strongest:.2f} %.", "",
          "## Per scene size and sun (any-hit, per ray)", "",
          "| case | arm | box top | box inside | box total | node visits | triangle tests | composite | occluded % |",
          "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for name, arm, e in rows_table:
        md.append(f"| {name} | {arm} | {e['box_tests_per_ray_top']:.2f} | {e['box_tests_per_ray_inside_meshes']:.2f} | "
                  f"{e['box_tests_per_ray_total']:.2f} | {e['node_visits_per_ray']:.2f} | "
                  f"{e['triangle_tests_per_ray']:.2f} | {e['composite_per_ray_any']:.2f} | "
                  f"{e['occluded_share_pct']:.2f} |")
    md += ["", "## Gain of rule75_sun in % (positive = rule cheaper)", "",
           "| case | vs sah_default total | vs bvh_index total | vs best_panel total | vs sah_default inside | "
           "vs bvh_index inside | vs best_panel inside | strongest here |",
           "|---|---:|---:|---:|---:|---:|---:|---|"]
    for name, e in summary["cases"].items():
        g = e["gain_vs_baseline_pct"]
        md.append(f"| {name} | {g['sah_default']['total']:.2f} | {g['bvh_index']['total']:.2f} | "
                  f"{g['best_panel']['total']:.2f} | {g['sah_default']['inside_meshes']:.2f} | "
                  f"{g['bvh_index']['inside_meshes']:.2f} | {g['best_panel']['inside_meshes']:.2f} | "
                  f"{e['strongest_baseline_this_case']} |")
    md += ["", "## Pooled over the nine cases", "",
           "| baseline | gain total % | gain inside meshes % |", "|---|---:|---:|"]
    for b in BASE:
        md.append(f"| {b} | {pooled['gain_vs_each_baseline_total_pct'][b]:.2f} | "
                  f"{pooled['gain_vs_each_baseline_inside_meshes_pct'][b]:.2f} |")
    md += ["", f"Bootstrap 95 % range of the gain against `{strongest}` (rays resampled inside each case, "
               f"{BOOT} draws): {lo:.2f} to {hi:.2f} %.", ""]
    md += ["| baseline | bootstrap 95 % range of the total gain % |", "|---|---:|"]
    for b in BASE:
        md += [f"| {b} | {ranges[b][0]:.2f} to {ranges[b][1]:.2f} |"]
    md += ["",
           "## Panel choice (best panel member per mesh, separate sample)", ""]
    md += ["| mesh | chosen member |", "|---|---|"]
    chosen = {r["mesh"]: r["member"] for r in summary["panel_choice"] if r["chosen"] == "1"}
    names, _ = load_layout_meta()
    for i, n in enumerate(names):
        md.append(f"| {n} | {chosen.get(str(i), '?')} |")
    open(OUT / "count_report.md", "w", encoding="utf-8").write("\n".join(md) + "\n")
    log(line)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=["reproduce", "inputs", "fit", "panel", "picks", "count", "selfcheck", "report", "all"])
    ap.add_argument("--size", default=None, help="for count: S10, S40 or S160")
    a = ap.parse_args()
    for d in ["logs", "inputs", "fit", "picks", "counts", "selfcheck"]:
        (OUT / d).mkdir(parents=True, exist_ok=True)
    if a.stage in ("reproduce", "all"):
        stage_reproduce()
    if a.stage in ("inputs", "all"):
        stage_inputs()
    if a.stage in ("fit", "all"):
        stage_fit()
    if a.stage in ("panel", "all"):
        stage_panel()
    if a.stage in ("picks", "all"):
        stage_picks()
    if a.stage == "count":
        stage_count(a.size)
    if a.stage == "all":
        for s in SIZES:
            stage_count(s)
    if a.stage in ("selfcheck", "all"):
        stage_selfcheck()
    if a.stage in ("report", "all"):
        stage_report()


if __name__ == "__main__":
    main()
