"""Steps figure for winner 205 (growth rule, 5 % quality limit): one row of 4 panels, one state of the method each, on
the real merged test mesh, its real tree of group boxes and one real recorded motion path.

  (1) the mesh at frame 0 with its tree's top boxes (the 31 candidate roots of the top five levels);
  (2) the motion: a slab of a quarter of the groups turns and shifts (the path's own transform, re-done from the seed and
      checked against the stored group boxes);
  (3) the first frame the growth rule acts: every box refit (stretched), the area of each candidate against its area at
      its last rebuild; candidates past 2.5 times are rebuilt (top-most only), the others only stretched;
  (4) the recorded per-frame record on this path for both rules (SAH sum, rebuilds) and the recorded time per frame by
      part on the 12 test meshes.

Mesh rule: the 12 test meshes sorted by their recorded time ratio growth / engine rule; the lower of the two middle ones.
Path rule: that mesh's 32 test paths (ids 64 to 95) sorted by the time ratio growth / engine rule of the path (block time
per run, run_timing.csv); the lower of the two middle paths.

Data (read, never written):
  mesh        playground/_output/205_growth_rule_five_percent/full/02_meshes/<mesh>.obj (not copied to winning_ideas;
              listed in SKIPPED.sha256)
  groups      winning_ideas/_output/205_growth_rule_five_percent/full/03_prepare/<mesh>/groups.csv, and the triangle to
              group map re-done with idea 79's BuildGroups (the functions of w145_steps.py, read from that file) and checked
              group by group against groups.csv
  tree        .../full/04_tree/<mesh>/tree.npz (left, right, group, boxes)
  motion      playground/_output/205_growth_rule_five_percent/full/05_motion/<mesh>/motion.bin (96 paths x 32 frames x
              groups x 6 floats); the slab transform re-done from idea 118's split_motion_paths with seed 20261118 + path
  record      .../full/07_timing/<mesh>/run_update.csv (per path, frame and rule: rebuilt roots, SAH sum), run_timing.csv,
              .../full/08_score/scores.json (per mesh, breakdown), 09_summary, winning_ideas/205_growth_rule_five_percent/
              GRADUATION.md

Writes doc/repport/figures/winners/w205_steps.png (220 dpi).
"""
import ast
import csv
import json
import os
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from w075_steps import (REPO, ORANGE, RUST, SLATE, GREY, DARK, GREEN, RED, rel, load_obj, draw_mesh,  # noqa: E402
                        box_edges, project, new_strip, panel_text, bottom_lines, add_legend)

W = os.path.join(REPO, "winning_ideas", "_output", "205_growth_rule_five_percent", "full")
P = os.path.join(REPO, "playground", "_output", "205_growth_rule_five_percent", "full")
CFG = json.load(open(os.path.join(REPO, "winning_ideas", "205_growth_rule_five_percent", "configs", "growth_rule.json")))
TAU = 2.5
MAX_DEPTH = int(CFG["max_root_depth"])


def w145_functions():
    """idea 79's BuildGroups as re-done in w145_steps.py: only its function definitions are run (not its figure)."""
    src = open(os.path.join(HERE, "w145_steps.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    keep = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in
            ("components", "topology_closed", "face_centres", "spread", "build_groups")]
    ns = {"np": np, "MAX_GROUP": 64}
    exec(compile(ast.Module(body=keep, type_ignores=[]), "w145_steps.py", "exec"), ns)
    return ns


def read_csv_body(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(ln for ln in fh if not ln.startswith("#")))


def sah(bmin, bmax):
    d = np.maximum(bmax - bmin, 0.0)
    return 2.0 * (d[..., 0] * d[..., 1] + d[..., 1] * d[..., 2] + d[..., 2] * d[..., 0])


def refit(left, right, group, gb):
    n = len(left)
    bmin = np.zeros((n, 3), np.float32)
    bmax = np.zeros((n, 3), np.float32)
    for k in range(n - 1, -1, -1):
        if left[k] < 0:
            bmin[k], bmax[k] = gb[group[k], :3], gb[group[k], 3:]
        else:
            bmin[k] = np.minimum(bmin[left[k]], bmin[right[k]])
            bmax[k] = np.maximum(bmax[left[k]], bmax[right[k]])
    return bmin, bmax


def slab_transform(boxes0, p, frames, seed, share, turn, shift):
    """idea 118's split_motion_paths for one path: (moving mask, pivot, per-frame rotation and offset)."""
    b = np.asarray(boxes0, np.float64)
    groups = b.shape[0]
    cen = 0.5 * (b[:, :3] + b[:, 3:])
    extent = float((b[:, 3:].max(axis=0) - b[:, :3].min(axis=0)).max())
    count = max(1, int(round(share * groups)))
    rng = np.random.default_rng(seed + p)
    axis = int(rng.integers(3))
    order = np.argsort(cen[:, axis], kind="stable")
    start = int(rng.integers(0, groups - count + 1))
    moving = np.zeros(groups, bool)
    moving[order[start:start + count]] = True
    pivot = cen[moving].mean(axis=0)
    ta = rng.normal(size=3)
    ta /= np.linalg.norm(ta)
    md = rng.normal(size=3)
    md /= np.linalg.norm(md)
    phase = float(rng.uniform(0.0, 2.0 * np.pi))
    kx = np.array([[0.0, -ta[2], ta[1]], [ta[2], 0.0, -ta[0]], [-ta[1], ta[0], 0.0]])
    out = []
    for f in range(frames):
        s = np.sin(2.0 * np.pi * f / frames)
        th = turn * s
        rot = np.eye(3) + np.sin(th) * kx + (1.0 - np.cos(th)) * (kx @ kx)
        off = shift * extent * (np.sin(2.0 * np.pi * f / frames + phase) - np.sin(phase)) * md
        out.append((rot, off))
    return moving, pivot, out, axis


def draw_boxes(ax, bmin, bmax, eye, basis, color, lw, alpha=1.0, z=6):
    for lo, hi in zip(bmin, bmax):
        for e0, e1 in box_edges(lo, hi):
            xy = project(np.array([e0, e1]), eye, basis)[0]
            ax.plot(xy[:, 0], xy[:, 1], color=color, lw=lw, alpha=alpha, zorder=z)


def main():
    OUT = os.path.normpath(os.path.join(HERE, "..", "w205_steps.png"))
    scores = json.load(open(os.path.join(W, "08_score", "scores.json")))
    test = {m: s for m, s in scores["per_mesh"].items() if s["tier"] == "test"}
    order = sorted(test, key=lambda m: test[m]["time_growth_vs_engine"])
    mesh = order[(len(order) - 1) // 2]
    print(f"mesh {mesh}: time ratio {test[mesh]['time_growth_vs_engine']:.4f} (test meshes {len(order)})")

    v, f = load_obj(os.path.join(P, "02_meshes", f"{mesh}.obj"))
    assert len(f) == test[mesh]["triangles"], (len(f), test[mesh]["triangles"])
    gpath = os.path.join(W, "03_prepare", mesh, "groups.csv")
    with open(gpath, newline="") as fh:
        grows = list(csv.DictReader(fh))
    G = len(grows)
    gcen = np.array([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in grows])
    garea = np.array([float(r["area"]) for r in grows])
    gtri = np.array([int(r["triangles"]) for r in grows])
    ns = w145_functions()
    closed = ns["topology_closed"](v.astype(np.float32), f)
    group_of, nrm, area, tcen = ns["build_groups"](v.astype(np.float32), f, closed)
    assert int(group_of.max()) + 1 == G and np.array_equal(np.bincount(group_of, minlength=G), gtri)
    c_re = np.stack([np.bincount(group_of, area * tcen[:, k], G) for k in range(3)], 1) / \
        np.bincount(group_of, area, G)[:, None]
    assert np.abs(c_re - gcen).max() < 1e-4, np.abs(c_re - gcen).max()
    print(f"groups re-built: {G}, all match groups.csv")

    tz = np.load(os.path.join(W, "04_tree", mesh, "tree.npz"))
    left, right, group = tz["left"], tz["right"], tz["group"]
    n = len(left)
    depth = np.zeros(n, int)
    parent = -np.ones(n, int)
    for k in range(n):
        if left[k] >= 0:
            depth[left[k]] = depth[right[k]] = depth[k] + 1
            parent[left[k]] = parent[right[k]] = k
    cand = np.flatnonzero((left >= 0) & (depth <= MAX_DEPTH))
    cpos = {int(k): i for i, k in enumerate(cand)}
    cpar = []
    for k in cand:
        p = parent[k]
        while p >= 0 and int(p) not in cpos:
            p = parent[p]
        cpar.append(cpos[int(p)] if p >= 0 else -1)

    mfile = os.path.join(P, "05_motion", mesh, "motion.bin")
    hdr = np.fromfile(mfile, "<i4", count=3)
    paths_n, frames, gcount = (int(x) for x in hdr)
    assert gcount == G
    mot = np.memmap(mfile, "<f4", mode="r", offset=12, shape=(paths_n, frames, G, 6))

    tdir = os.path.join(W, "07_timing", mesh)
    timing = read_csv_body(os.path.join(tdir, "run_timing.csv"))
    per = {}
    for r in timing:
        per.setdefault(int(r["path"]), {})[r["arm"]] = float(r["block_ns_median"]) / int(r["k_repeats"])
    pr = sorted(per, key=lambda p: per[p]["growth"] / per[p]["baseline"])
    path = pr[(len(pr) - 1) // 2]
    upd = read_csv_body(os.path.join(tdir, "run_update.csv"))
    rec = {}
    for r in upd:
        if int(r["path"]) == path:
            rec.setdefault(r["arm"], {})[int(r["frame"])] = r
    series = {a: np.array([float(rec[a][k]["sah_sum"]) for k in range(frames)]) for a in rec}
    roots = {a: np.array([int(rec[a][k]["rebuilt_roots"]) for k in range(frames)]) for a in rec}
    print(f"path {path}: time ratio {per[path]['growth'] / per[path]['baseline']:.4f}; growth rebuild frames "
          f"{np.flatnonzero(roots['growth']).tolist()}, engine {np.flatnonzero(roots['baseline']).tolist()}")

    # replay the growth rule (refit only) up to its first rebuild frame; check the chosen roots against the record
    gb0 = np.asarray(mot[path, 0], np.float32)
    b0min, b0max = refit(left, right, group, gb0)
    ref = sah(b0min[cand].astype(np.float64), b0max[cand].astype(np.float64))
    sah0 = float(sah(b0min[left >= 0].astype(np.float64), b0max[left >= 0].astype(np.float64)).sum())
    assert abs(sah0 - series["growth"][0]) / sah0 < 1e-5, (sah0, series["growth"][0])
    fstar = None
    for fr in range(frames):
        gb = np.asarray(mot[path, fr], np.float32)
        bmin, bmax = refit(left, right, group, gb)
        a_now = sah(bmin[cand].astype(np.float64), bmax[cand].astype(np.float64))
        grown = a_now > TAU * ref
        covered = np.zeros(len(cand), bool)
        chosen = []
        for c in range(len(cand)):
            if cpar[c] >= 0 and covered[cpar[c]]:
                covered[c] = True
                continue
            if grown[c]:
                chosen.append(c)
                covered[c] = True
        if chosen:
            fstar = fr
            break
        assert roots["growth"][fr] == 0, fr
    assert fstar is not None and len(chosen) == roots["growth"][fstar], (fstar, chosen, roots["growth"])
    growth_ratio = a_now / ref
    print(f"first growth rebuild at frame {fstar}: roots {[int(cand[c]) for c in chosen]} (record: "
          f"{roots['growth'][fstar]}), growth ratios {np.round(np.sort(growth_ratio)[::-1][:6], 2).tolist()}")

    # the slab's transform, checked against the stored boxes of the moving groups
    boxes0 = np.column_stack([gcen - 0.5 * np.sqrt(garea)[:, None], gcen + 0.5 * np.sqrt(garea)[:, None]])
    s = CFG["motion"]
    moving, pivot, xf, slab_axis = slab_transform(boxes0, path, frames, int(CFG["motion_seed"]), float(s["slab_share"]),
                                                  float(s["turn"]), float(s["shift"]))
    rot, off = xf[fstar]
    lo_m, hi_m = boxes0[moving, :3], boxes0[moving, 3:]
    corners = np.stack([np.stack([(hi_m if (k >> a) & 1 else lo_m)[:, a] for a in range(3)], -1) for k in range(8)], 1)
    moved = (corners - pivot) @ rot.T + pivot + off
    gb_f = np.asarray(mot[path, fstar], np.float64)
    err = max(np.abs(moved.min(1) - gb_f[moving, :3]).max(), np.abs(moved.max(1) - gb_f[moving, 3:]).max())
    still = np.abs(gb_f[~moving] - boxes0[~moving]).max()
    assert err < 1e-4 and still < 1e-4, (err, still)
    tri_moving = moving[group_of]
    v_moved = v.copy()
    print(f"slab: {int(moving.sum())} of {G} groups, {int(tri_moving.sum())} triangles; transform matches the stored "
          f"boxes to {err:.1e}")

    # ---------------------------------------------------------------- figure
    widths = [0.226, 0.226, 0.268, 0.240]
    titles = ["1  The mesh and its tree", "2  Part of it moves", f"3  Frame {fstar}: refit, then test",
              "4  Every frame, both rules"]
    subs = [f"real test mesh {mesh}: {len(f):,} triangles", f"recorded path {path}, frame {fstar} of {frames}",
            "candidate boxes: area now / area at last rebuild", f"path {path} recorded; time over the 12 test meshes"]
    fig, over, X = new_strip(4, widths, titles, subs)
    lo, hi = v.min(0), v.max(0)
    mid = (lo + hi) / 2
    dvec = np.array([0.9, 1.1, 1.3])
    eye = mid + dvec / np.linalg.norm(dvec) * 6 * np.linalg.norm(hi - lo)
    upv = np.array([0.0, 1.0, 0.0])
    base_rgb = np.tile(np.array(matplotlib.colors.to_rgb("#CBD5E1")), (len(f), 1))
    u_lo = np.minimum(b0min[0], np.asarray(gb_f[:, :3]).min(0))
    u_hi = np.maximum(b0max[0], np.asarray(gb_f[:, 3:]).max(0))
    ext_pts = np.array([[(u_hi if (k >> a) & 1 else u_lo)[a] for a in range(3)] for k in range(8)])

    # ---- panel 1
    a1 = fig.add_axes([X[0] + 0.006, 0.470, widths[0] - 0.012, 0.400])
    b1, _ = draw_mesh(a1, v, f, eye, mid, upv, base_rgb, None, extra_pts=ext_pts, frame=1.02)
    lvl_col = {1: RUST, 2: ORANGE, 3: "#FDBA74", 4: "#FED7AA"}
    for dl in (4, 3, 2, 1):
        ks = cand[depth[cand] == dl]
        draw_boxes(a1, b0min[ks], b0max[ks], eye, b1, lvl_col[dl], 1.6 if dl <= 2 else 0.7, 0.95, z=6 - dl)
    draw_boxes(a1, b0min[:1], b0max[:1], eye, b1, DARK, 1.4)
    panel_text(over, X[0], 0.455, [
        f"{G:,} groups of up to 64 triangles; each is a",
        "box (a cube of side sqrt(area)), a leaf of the",
        f"tree of {n:,} boxes. The top five levels hold",
        f"the {len(cand)} candidate roots the rule may rebuild",
        "(the root, then levels 1 to 4)."])
    add_legend(over, [Line2D([], [], color=DARK, lw=1.4), Line2D([], [], color=RUST, lw=1.6),
                      Line2D([], [], color=ORANGE, lw=1.6), Line2D([], [], color="#FDBA74", lw=1.2),
                      Line2D([], [], color="#FED7AA", lw=1.2), Rectangle((0, 0), 1, 1, fc="#CBD5E1")],
               ["root box", "level 1", "level 2", "level 3", "level 4", "mesh"], loc="upper left",
               bbox_to_anchor=(X[0] + 0.003, 0.300), fontsize=9, frameon=False, ncol=3, handlelength=1.2,
               columnspacing=0.6, labelspacing=0.3)

    # ---- panel 2
    a2 = fig.add_axes([X[1] + 0.006, 0.470, widths[1] - 0.012, 0.400])
    tm = np.flatnonzero(tri_moving)
    vm = v.copy()
    idx = np.unique(f[tm])
    # vertices of moving triangles move rigidly; a vertex shared with a static triangle is copied
    f2 = f.copy()
    newv = (v[idx] - pivot) @ rot.T + pivot + off
    remap = -np.ones(len(v), np.int64)
    remap[idx] = len(v) + np.arange(len(idx))
    f2[tm] = remap[f[tm]]
    vm = np.vstack([v, newv])
    rgb2 = np.where(tri_moving[:, None], np.array(matplotlib.colors.to_rgb(ORANGE)), base_rgb)
    ghost_f = f[tm]
    b2, _ = draw_mesh(a2, v, ghost_f, eye, mid, upv, np.tile(np.array(matplotlib.colors.to_rgb("#FED7AA")),
                                                                (len(ghost_f), 1)), None, alpha=0.35,
                      extra_pts=ext_pts, frame=1.02)
    draw_mesh(a2, vm, f2, eye, mid, upv, rgb2, None, extra_pts=ext_pts, frame=1.02)
    ang = np.degrees(float(s["turn"]) * abs(np.sin(2 * np.pi * fstar / frames)))
    panel_text(over, X[1], 0.455, [
        f"A slab of {int(moving.sum())} groups ({100 * moving.mean():.0f} %; cut along {'xyz'[slab_axis]})",
        f"turns up to {np.degrees(float(s['turn'])):.0f} degrees and shifts up to {float(s['shift']) * 100:.0f} %",
        f"of the scene size over {frames} frames (here {ang:.0f}",
        "degrees). Every frame the tree must follow:",
        "its boxes no longer fit the moved groups."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=ORANGE), Rectangle((0, 0), 1, 1, fc="#FED7AA", alpha=0.6),
                      Rectangle((0, 0), 1, 1, fc="#CBD5E1")],
               [f"moving slab, frame {fstar}", "slab at frame 0", "still part"], loc="upper left",
               bbox_to_anchor=(X[1] + 0.003, 0.300), fontsize=9, frameon=False, ncol=2, handlelength=1.2,
               columnspacing=0.6, labelspacing=0.3)

    # ---- panel 3
    a3 = fig.add_axes([X[2] + 0.006, 0.535, 0.150, 0.335])
    draw_mesh(a3, vm, f2, eye, mid, upv, np.tile(np.array(matplotlib.colors.to_rgb("#E2E8F0")), (len(f), 1)), None,
              extra_pts=ext_pts, frame=1.02)
    root_set = set(chosen)
    under = np.array([covered[c] and c not in root_set for c in range(len(cand))])
    stretched = ~covered
    draw_boxes(a3, bmin[cand[stretched]], bmax[cand[stretched]], eye, b2, SLATE, 0.6, 0.6, z=5)
    draw_boxes(a3, bmin[cand[under]], bmax[cand[under]], eye, b2, "#FCA5A5", 0.8, 0.9, z=6)
    draw_boxes(a3, bmin[cand[list(root_set)]], bmax[cand[list(root_set)]], eye, b2, RED, 2.0, 1.0, z=7)
    a3b = fig.add_axes([X[2] + 0.183, 0.565, widths[2] - 0.193, 0.285])
    order_c = np.argsort(-growth_ratio)
    colsb = [RED if c in root_set else ("#FCA5A5" if under[c] else SLATE) for c in order_c]
    a3b.barh(np.arange(len(cand)), growth_ratio[order_c], color=colsb, height=0.8)
    a3b.axvline(TAU, color=DARK, lw=1.2, ls="--")
    a3b.text(TAU + 0.08, len(cand) - 0.5, "2.5", ha="left", va="bottom", fontsize=9, color=DARK)
    a3b.set_yticks([])
    a3b.invert_yaxis()
    a3b.set_xlabel("growth (x)", fontsize=9, color=SLATE)
    a3b.tick_params(labelsize=9, colors=SLATE)
    a3b.set_title(f"{len(cand)} candidates", fontsize=9.5, color=SLATE, pad=3)
    for s_ in ("top", "right"):
        a3b.spines[s_].set_visible(False)
    nr = len(chosen)
    panel_text(over, X[2], 0.472, [
        "Every box is refit (stretched) to the moved groups.",
        f"Candidates grown past 2.5 times their area at the",
        f"last rebuild: {int(grown.sum())}, small level-{int(depth[cand[chosen[0]]])} boxes; the top-most",
        f"({nr}) are rebuilt ({int(under.sum())} candidates under them); the",
        f"other {int(stretched.sum())} stay stretched. Replay = the record ({nr}).",
        "The engine rule instead waits for the whole",
        "tree's SAH sum to pass 1.2 times, then rebuilds all."])
    add_legend(over, [Line2D([], [], color=RED, lw=2.0), Line2D([], [], color="#FCA5A5", lw=1.2),
                      Line2D([], [], color=SLATE, lw=0.8), Line2D([], [], color=DARK, lw=1.2, ls="--")],
               ["rebuilt root", "under a rebuilt root", "stretched only", "limit 2.5 x"], loc="upper left",
               bbox_to_anchor=(X[2] + 0.003, 0.272), fontsize=9, frameon=False, ncol=2, handlelength=1.2,
               columnspacing=0.6, labelspacing=0.3)

    # ---- panel 4
    a4 = fig.add_axes([X[3] + 0.045, 0.600, widths[3] - 0.058, 0.240])
    fr_ = np.arange(frames)
    for arm, c, lab in (("baseline", SLATE, "engine rule"), ("growth", ORANGE, "growth rule"),
                        ("always_refit", GREY, "never rebuild")):
        a4.plot(fr_, series[arm] / series[arm][0], color=c, lw=1.8 if arm != "always_refit" else 1.2,
                ls="-" if arm != "always_refit" else ":", label=lab)
        reb = np.flatnonzero(roots[arm])
        a4.scatter(reb, series[arm][reb] / series[arm][0], s=36 if arm == "baseline" else 22,
                   marker="v" if arm == "baseline" else "o", color=c, zorder=4)
    a4.set_xlabel("frame", fontsize=9, color=SLATE, labelpad=1)
    a4.set_ylabel("SAH sum / frame 0", fontsize=9, color=SLATE)
    a4.tick_params(labelsize=9, colors=SLATE)
    a4.set_title("tree quality on this path (lower is better)", fontsize=9.5, color=SLATE, pad=2)
    for s_ in ("top", "right"):
        a4.spines[s_].set_visible(False)
    a5 = fig.add_axes([X[3] + 0.080, 0.405, widths[3] - 0.093, 0.100])
    bd = scores["breakdown"]
    parts = [("refit", "refit", "#94A3B8"), ("sah_terms", "SAH sum", "#CBD5E1"), ("rebuild", "rebuilds", RED),
             ("second_refit", "2nd refit", "#FDBA74")]
    for yi, arm in enumerate(("baseline", "growth")):
        x0 = 0.0
        for key, _, c in parts:
            w = bd[arm]["per_frame_us"][key]
            a5.barh(yi, w, left=x0, color=c, height=0.62)
            x0 += w
        a5.text(x0 + 0.6, yi, f"{bd[arm]['total_per_frame_us']:.1f} us", va="center", fontsize=9, color=DARK)
    a5.set_yticks([0, 1])
    a5.set_yticklabels(["engine", "growth"], fontsize=9, color=DARK)
    a5.invert_yaxis()
    a5.set_xlim(0, 50)
    a5.tick_params(axis="x", labelsize=9, colors=SLATE)
    a5.set_title("time per frame by part (us)", fontsize=9.5, color=SLATE, pad=2)
    for s_ in ("top", "right"):
        a5.spines[s_].set_visible(False)
    eg = roots["growth"]
    panel_text(over, X[3], 0.338, [
        f"This path: growth rule rebuilds {int(eg.sum())} subtrees in",
        f"{int((eg > 0).sum())} frames; engine rule {int(roots['baseline'].sum())} whole-tree rebuilds.",
        f"Rebuilds per frame: {bd['baseline']['per_frame_us']['rebuild']:.1f} us against "
        f"{bd['growth']['per_frame_us']['rebuild']:.1f} us decide it."])
    add_legend(over, [Line2D([], [], color=SLATE, lw=1.8, marker="v", ms=6),
                      Line2D([], [], color=ORANGE, lw=1.8, marker="o", ms=5),
                      Line2D([], [], color=GREY, lw=1.2, ls=":"), Rectangle((0, 0), 1, 1, fc=RED)],
               ["engine (v = rebuild)", "growth (o = rebuild)", "never rebuild", "rebuild time"],
               loc="upper left", bbox_to_anchor=(X[3] + 0.003, 0.258), fontsize=9, frameon=False, ncol=2,
               handlelength=1.2, columnspacing=0.4, labelspacing=0.3)

    result = ("Per frame: refit every box, compare the 31 candidates' areas with 2.5 times their reference, rebuild the "
              "top-most grown subtrees (no network, nothing to infer). Recorded (full run 2026-11-26, Turbo, PASS): "
              "updates 60 % faster than the usual engine rule (ratio 0.402, 95 % upper 0.433; per mesh 0.25 to 0.74), "
              "with a tree 2.6 % worse (median SAH sum, limit 5 %); never rebuilding at all is faster still (73 %) with a "
              "tree 4.1 % worse on these 32-frame paths; small meshes only (80k to 130k triangles).")
    source = (f"Source: mesh {rel(os.path.join(P, '02_meshes', mesh + '.obj'))} (not in the frozen copy; its sha256 is in "
              f"SKIPPED.sha256); groups {rel(gpath)}, triangle groups re-done with idea 79's rule (w145_steps.py's "
              f"functions) and checked ({G} match); tree {rel(os.path.join(W, '04_tree', mesh, 'tree.npz'))}; motion "
              f"{rel(mfile)} (path {path}; the slab transform re-done from idea 118's split_motion_paths with seed "
              f"{int(CFG['motion_seed'])} + {path} and checked against the stored boxes); per-frame record "
              f"{rel(os.path.join(tdir, 'run_update.csv'))} (the refit replay picks the same {nr} roots at frame {fstar}) "
              f"and run_timing.csv; time by part and ratios {rel(os.path.join(W, '08_score', 'scores.json'))}; record "
              f"winning_ideas/205_growth_rule_five_percent/GRADUATION.md. Mesh and path picked by stated rules: the lower "
              f"of the two middle ones by recorded time ratio. Views are one fixed three-quarter orthographic view; the "
              f"moved triangles follow their group's rigid motion (the timed tool moves only the group boxes).")
    bottom_lines(over, result, source)
    fig.savefig(OUT, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
