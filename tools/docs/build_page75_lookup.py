"""Data for the live lookup on the idea 75 page (owner, 2026-11-22: put the real recorded model of a winner live).

Idea 75 stored no per-view picks, so this script recomputes them with the recorded code, never by a copy of it:
idea 75's own tune/fit_predict calls (playground/75_root_split_bvh_index/scripts/run_flow.py: gated_picks, which calls
idea 76's knn_core.tune and knn_core.fit_predict) on the bunny's cost matrix (joined.npz, a rejected plane priced as
plain bvh-index). It then checks that these 216 cap picks reproduce the recorded bunny numbers in 03_score/scores.json
(the tuned k, beta, lam; the pooled gated cost; the ratios to plain and to the default SAH) and refuses to write
anything if they do not. It also writes the 216 picks, which the page's JavaScript port must reproduce.

Writes, next to the page (.dsh/artifacts/nosp-75-root-split-bvh):
  network/lookup75.js  ES module: META (frames, tuned k/beta/lam, the 216 cap rows and their recorded picks and costs,
                       the 153 planes) and base64 float tables: the key of each of the 1440 views, the default SAH and
                       plain bvh-index cost of each view, the pooled constant per plane, and the fit rows' cost / SAH.
  world/bunny_verts.js, world/bunny_faces.js  the page bunny (copied from the idea 56 page after checking they are the
                       obj centred on its box and scaled by its longest side).

Run from the repo root with the training environment:
  tools\\training\\.venv\\Scripts\\python.exe tools\\docs\\build_page75_lookup.py
"""
from __future__ import annotations

import base64
import csv
import hashlib
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
PLAY = ROOT / "playground"
for rel in ("_shared", "73_direction_distance_table/scripts", "76_fair_knn_lookup/scripts", "75_root_split_bvh_index/scripts"):
    sys.path.append(str(PLAY / rel))
sys.path.append(str(ROOT / "tools" / "training"))

import bar_core as BAR  # type: ignore  # noqa: E402  (idea 73, frozen interface)
import knn_core as KNN  # type: ignore  # noqa: E402  (idea 76, frozen interface)
import root_core as R  # type: ignore  # noqa: E402  (idea 75's pure rules)

RUN = PLAY / "_output" / "75_root_split_bvh_index" / "full"
MESH_DIR = RUN / "02_measure" / "bunny"
CFG = json.loads((PLAY / "75_root_split_bvh_index" / "configs" / "root.json").read_text(encoding="utf-8"))
OBJ = ROOT / "external" / "3d" / "bunny.obj.txt"
PAGE = ROOT / ".dsh" / "artifacts" / "nosp-75-root-split-bvh"
PAGE56 = ROOT / ".dsh" / "artifacts" / "nosp-56-classifier-vs-sah"
OFFSETS_PER_AXIS = 51


def b64(a: np.ndarray, dtype: str) -> str:
    return base64.b64encode(np.ascontiguousarray(a, dtype=dtype).tobytes()).decode()


def close(a: float, b: float, tol: float = 1e-9) -> bool:
    return math.isfinite(a) and math.isfinite(b) and abs(a - b) <= tol * max(1.0, abs(b))


def read_obj() -> tuple[np.ndarray, np.ndarray]:
    v, f = [], []
    for line in OBJ.read_text().splitlines():
        if line.startswith("v "):
            v.append([float(x) for x in line.split()[1:4]])
        elif line.startswith("f "):
            f.append([int(t.split("/")[0]) - 1 for t in line.split()[1:4]])
    return np.array(v), np.array(f)


def js_array(path: Path, name: str) -> np.ndarray:
    text = path.read_text(encoding="utf-8")
    body = text[text.index("[") + 1: text.rindex("]")]
    return np.array([float(x) for x in body.split(",")])


def main() -> None:
    # The two imported files must be the ones pinned in idea 75's config.
    for rel, want in CFG["pins"].items():
        got = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
        if got != want:
            raise SystemExit(f"{rel}: sha256 {got}, pinned {want}; nothing written")

    z = np.load(MESH_DIR / "joined.npz")
    joined, plain = z["joined"], z["plain"]
    recorded = json.loads((RUN / "03_score" / "scores.json").read_text(encoding="utf-8"))["bunny"]

    data = BAR.load_mesh("bunny")
    train = np.asarray(data.train_rows, np.int64)
    cap = np.asarray(data.cap_rows, np.int64)
    sah = np.asarray(data.sah, np.float64)
    if (len(train), len(cap)) != (recorded["rows"]["train"], recorded["rows"]["cap"]):
        raise SystemExit(f"rows {len(train)}/{len(cap)} differ from the recorded {recorded['rows']}; nothing written")

    # (a) recompute the cap picks with the recorded code, called as the flow calls it.
    priced = np.where(np.isfinite(joined), joined, plain[:, None])
    params = KNN.tune(data, priced, CFG["knn_grid"])
    picks = np.asarray(KNN.fit_predict(data, train, cap, priced, params["k"], params["beta"], params["lam"]), np.int64)

    # (b) they must reproduce the recorded bunny numbers.
    rk = recorded["knn"]
    if (params["k"], params["beta"], params["lam"]) != (rk["k"], rk["beta"], rk["lam"]):
        raise SystemExit(f"tuned {params['k'], params['beta'], params['lam']} differs from recorded {rk}; nothing written")
    gated = R.pick_cost(joined, plain, cap, picks)
    arms = R.arm_report(joined, plain, sah, cap, picks, R.static_best_root(joined, plain, train))
    for key, got, want in (
        ("pooled gated cost", float(gated.mean()), recorded["arms"]["pooled"]["gated-knn"]),
        ("ratio vs plain", arms["ratio_vs_plain"]["gated-knn"], recorded["arms"]["ratio_vs_plain"]["gated-knn"]),
        ("ratio vs SAH", arms["ratio_vs_sah"]["gated-knn"], recorded["arms"]["ratio_vs_sah"]["gated-knn"]),
        ("rejected picks", arms["rejected_pick_fraction"], recorded["arms"]["rejected_pick_fraction"]),
    ):
        if not close(got, want):
            raise SystemExit(f"{key}: recomputed {got!r}, recorded {want!r}; nothing written")
    bar = BAR.bar_row("bunny", gated, data, cap, BAR.panel_on("bunny", cap))
    if not close(bar["ratio_vs_sah"], recorded["bar"]["ratio_vs_sah"]):
        raise SystemExit("gate row ratio differs from the recorded one; nothing written")
    print(f"recorded bunny numbers reproduced: k,beta,lam={rk['k'], rk['beta'], rk['lam']}, "
          f"gated/plain {arms['ratio_vs_plain']['gated-knn']:.6f}, gated/SAH {arms['ratio_vs_sah']['gated-knn']:.6f}")

    # Planes: id = axis * 51 + step, offset = fraction of the mesh box along the axis (checked on the triangle counts).
    planes = R.read_planes_csv(MESH_DIR / "x75_planes.csv")
    if len(planes) != R.PLANES:
        raise SystemExit("x75_planes.csv does not have 153 rows")
    verts, faces = read_obj()
    lo, hi = verts.min(0), verts.max(0)
    centroids = verts[faces].mean(axis=1)
    matched = 0
    for p in planes:
        ax, t = int(p["axis"]), float(p["offset"])
        if int(p["plane"]) != ax * OFFSETS_PER_AXIS + round(t * (OFFSETS_PER_AXIS - 1)):
            raise SystemExit("plane ids are not axis * 51 + step; nothing written")
        coord = lo[ax] + t * (hi[ax] - lo[ax])
        below = int((centroids[:, ax] < coord).sum())
        matched += int(abs(below - int(p["low_count"])) <= 2)
    print(f"plane offsets are fractions of the mesh box: low-side triangle counts match for {matched} of 153 planes")
    if matched < 150:
        raise SystemExit("offset is not a fraction of the mesh box (counts do not match); nothing written")

    # The page bunny: obj centred on its box, scaled by its longest side (the idea 56 page's frame).
    centre, scale = ((lo + hi) / 2), float((hi - lo).max())
    v56 = js_array(PAGE56 / "world" / "bunny_verts.js", "VERTS").reshape(-1, 3)
    f56 = js_array(PAGE56 / "world" / "bunny_faces.js", "FACES").astype(int).reshape(-1, 3)
    err = float(np.abs(v56 - (verts - centre) / scale).max())
    if err > 1e-4 or not np.array_equal(f56, faces):
        raise SystemExit(f"the page bunny is not the obj in that frame (max error {err}); nothing written")
    print(f"page bunny matches the obj centred on its box and scaled by its longest side (max error {err:.1e})")

    # Tables the browser port needs.
    direction, radius = BAR.key_poses("bunny")
    if not np.array_equal(np.asarray(data.key_direction), direction):
        raise SystemExit("key directions differ from key_poses; nothing written")
    key_dir = np.asarray(data.key_direction, np.float64)
    key_logr = np.asarray(data.key_log_radius, np.float64)
    finite = np.isfinite(priced[train])
    if not finite.all():
        raise SystemExit("priced matrix has a non-finite cell on a fit row; nothing written")
    ratio = priced[train] / sah[train][:, None]
    cbar = priced[train].sum(axis=0) / np.broadcast_to(sah[train][:, None], priced[train].shape).sum(axis=0)
    # The same value the code computes (pooled constant of each plane), taken from its own formula.
    num = np.where(finite, priced[train], 0.0).sum(axis=0)
    den = np.where(finite, sah[train][:, None], 0.0).sum(axis=0)
    cbar = num / den

    rows = {r["plane"]: r for r in planes}
    meta = {
        "k": int(params["k"]), "beta": float(params["beta"]), "lam": float(params["lam"]),
        "views": 1440, "directions": 240, "shells": 6, "planes": 153, "offsetsPerAxis": OFFSETS_PER_AXIS,
        "meshCenter": centre.tolist(), "meshScale": scale,
        "rigTarget": [float(x) for x in (np.asarray(BAR_target()))],
        "train": train.tolist(), "cap": cap.tolist(), "capPicks": picks.tolist(),
        "capPickCost": [float(x) for x in gated],
        "planeStatus": [rows[str(i)]["status"] for i in range(153)],
        "recorded": {
            "gatedVsPlain": recorded["arms"]["ratio_vs_plain"]["gated-knn"],
            "gatedVsSah": recorded["arms"]["ratio_vs_sah"]["gated-knn"],
            "plainVsSah": recorded["arms"]["ratio_vs_sah"]["plain-bvh-index"],
            "oracleVsPlain": recorded["arms"]["ratio_vs_plain"]["oracle-joined"],
            "rejectedPickFraction": recorded["arms"]["rejected_pick_fraction"],
        },
    }
    out = PAGE / "network"
    out.mkdir(parents=True, exist_ok=True)
    header = "// generated by tools/docs/build_page75_lookup.py from idea 75's full run (bunny); do not edit by hand\n"
    (out / "lookup75.js").write_text(
        header
        + "// KEY_DIR: 1440 x 3 float64 (unit(eye - target) of each view). KEY_LOGR: 1440 float64. SAH, PLAIN: 1440 float64\n"
        + "// (recorded default SAH and plain bvh-index counted cost per view). CBAR: 153 float64 (pooled constant per plane).\n"
        + "// RATIO: 1224 x 153 float32, the training rows' priced cost / SAH, in META.train order.\n"
        + f"export const META = {json.dumps(meta, separators=(',', ':'))}\n"
        + f"export const KEY_DIR_B64 = '{b64(key_dir, '<f8')}'\n"
        + f"export const KEY_LOGR_B64 = '{b64(key_logr, '<f8')}'\n"
        + f"export const SAH_B64 = '{b64(sah, '<f8')}'\n"
        + f"export const PLAIN_B64 = '{b64(plain, '<f8')}'\n"
        + f"export const CBAR_B64 = '{b64(cbar, '<f8')}'\n"
        + f"export const RATIO_B64 = '{b64(ratio, '<f4')}'\n"
        + f"export const RADIUS_B64 = '{b64(radius, '<f8')}'\n",
        encoding="utf-8")
    (PAGE / "world").mkdir(exist_ok=True)
    for name in ("bunny_verts.js", "bunny_faces.js"):
        shutil.copyfile(PAGE56 / "world" / name, PAGE / "world" / name)
    print(f"wrote {out.relative_to(ROOT)}/lookup75.js ({(out / 'lookup75.js').stat().st_size} B) and world/bunny_*.js")


def BAR_target() -> list[float]:
    with open(BAR.PANEL_DIR / "bunny" / "poses.csv", newline="", encoding="utf-8") as f:
        row = next(csv.DictReader(line for line in f if not line.startswith("#")))
    return [float(row[k]) for k in ("tx", "ty", "tz")]


if __name__ == "__main__":
    main()
