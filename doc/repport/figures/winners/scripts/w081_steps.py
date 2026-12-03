"""Steps figure for winner 81 (winner 75's per-view pick, timed on 26 more meshes): one row of 4 panels, one state of
the method each, on the real mesh the median rule picks and the recorded per-view timings.

  (1) the real mesh with the planes of its prebuilt joined trees that the held-out views picked;
  (2) three real held-out views: the plane picked for each, drawn on the mesh, and that view's timed result;
  (3) the timer on this mesh: per held-out view, the median of 50 shuffled rounds for the pick, the plain bvh-index tree,
      the default SAH tree and a second copy of the default SAH tree (the A/A control);
  (4) all 26 meshes: pick / plain bvh-index, pick / default SAH, and the A/A control.

Mesh rule: the 26 meshes sorted by the recorded time of the pick / plain bvh-index tree; the lower of the two middle
meshes (13th of 26). View rule: the held-out views at the 25th, 50th and 75th percentile of the per-view time saving
against the plain bvh-index tree.

Data (read, never written):
  mesh        external/downloads/objaverse/meshes/<mesh>.obj (path and sha256 in winning_ideas/81_root_bvh_time_wider/
              configs/sweep.json; the sha256 is checked here)
  picks       winning_ideas/_output/81_root_bvh_time_wider/full/02_picks/<mesh>/picks.npz (the 216 held-out views' picks)
  timings     winning_ideas/_output/81_root_bvh_time_wider/full/03_time/<mesh>/timing.csv, timing_trees.csv
  planes      playground/_output/78_root_bvh_wider_meshes/full/03_measure/<mesh>/x75_planes.csv (side counts checked)
  poses       playground/_output/78_root_bvh_wider_meshes/full/03_measure/<mesh>/poses.csv
  record      winning_ideas/_output/81_root_bvh_time_wider/full/04_score/scores.json, 05_summary/gate_summary.md,
              winning_ideas/81_root_bvh_time_wider/GRADUATION.md, README.md (Outcome)

The same code draws winner 191's figure (w191_steps.py) from 191's Turbo timings.

Writes doc/repport/figures/winners/w081_steps.png (220 dpi).
"""
import csv
import hashlib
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
import w075_steps as S  # noqa: E402  (shared drawing helpers of the root-split strips)
from w075_steps import (REPO, ORANGE, RUST, SLATE, GREY, DARK, GREEN, LOW_RGB, HIGH_RGB, MESH_RGB,  # noqa: E402
                        rel, load_obj, draw_mesh, overlay_poly, axis_plane_quad, box_edges, project, plane_of_index,
                        read_poses, new_strip, panel_text, bottom_lines, add_legend)

W81 = os.path.join(REPO, "winning_ideas", "_output", "81_root_bvh_time_wider", "full")
W191 = os.path.join(REPO, "winning_ideas", "_output", "191_root_bvh_time_wider_turbo_confirm", "full")
P78 = os.path.join(REPO, "playground", "_output", "78_root_bvh_wider_meshes", "full", "03_measure")
RAYS = 64 * 64
EQ81 = " (equal to 81's)"


def read_timing(path):
    """timing.csv -> {arm: {view: median_ns}} and the header lines."""
    head, body = [], []
    with open(path, newline="", encoding="utf-8") as fh:
        for ln in fh:
            (head if ln.startswith("#") else body).append(ln)
    out = {}
    for r in csv.DictReader(body):
        out.setdefault(r["arm"], {})[int(r["view"])] = float(r["median_ns"])
    return out, [h.strip() for h in head]


def arm_arrays(t, views):
    return {a: np.array([t[a][v] for v in views]) for a in ("sah", "sah_b", "plain", "pick")}


def pick_mesh(scores):
    order = sorted(scores, key=lambda m: scores[m]["ratio_vs_plain"])
    return order[(len(order) - 1) // 2], order


def short(m):
    cat, _, h = m.partition("_")
    return f"{cat} {h[:4]}" if h else m


def build(idea="81"):
    turbo = idea == "191"
    OUTD = W191 if turbo else W81
    OUT = os.path.normpath(os.path.join(HERE, "..", f"w{int(idea):03d}_steps.png"))
    cfg = json.load(open(os.path.join(REPO, "winning_ideas", "81_root_bvh_time_wider", "configs", "sweep.json")))
    scores = json.load(open(os.path.join(OUTD, "04_score", "scores.json")))
    rec81 = json.load(open(os.path.join(W81, "04_score", "scores.json")))
    mesh, order = pick_mesh(scores)
    entry = cfg["meshes"][mesh]
    mesh_path = os.path.join(REPO, entry["path"])
    assert hashlib.sha256(open(mesh_path, "rb").read()).hexdigest() == entry["sha256"], "mesh sha256"
    v, f = load_obj(mesh_path)
    assert len(f) == entry["triangles"], (len(f), entry["triangles"])
    lo, hi = v.min(0), v.max(0)
    cen = v[f].mean(1)
    planes_csv = os.path.join(P78, mesh, "x75_planes.csv")
    with open(planes_csv, newline="") as fh:
        planes = list(csv.DictReader(fh))
    for i, p in enumerate(planes):
        axis, off, pos = plane_of_index(i, lo, hi)
        assert abs(int((cen[:, axis] < pos).sum()) - int(p["low_count"])) <= 2, (i, p)
    ok = np.array([p["status"] == "ok" for p in planes])

    pk = np.load(os.path.join(OUTD, "02_picks", mesh, "picks.npz"))
    pk81 = np.load(os.path.join(W81, "02_picks", mesh, "picks.npz"))
    assert np.array_equal(pk["picks"], pk81["picks"]) and np.array_equal(pk["cap"], pk81["cap"])
    cap, picks, rej = pk["cap"].astype(int), pk["picks"].astype(int), pk["rejected"].astype(bool)
    tpath = os.path.join(OUTD, "03_time", mesh, "timing.csv")
    t, header = read_timing(tpath)
    T = arm_arrays(t, cap)
    sc = scores[mesh]
    r_plain = T["pick"].sum() / T["plain"].sum()
    r_sah = T["pick"].sum() / T["sah"].sum()
    r_aa = T["sah_b"].sum() / T["sah"].sum()
    assert abs(r_plain - sc["ratio_vs_plain"]) < 1e-9 and abs(r_sah - sc["ratio_vs_sah"]) < 1e-9, (r_plain, r_sah)
    assert abs(r_aa - sc["aa_ratio"]) < 1e-9, r_aa
    print(f"{idea}: mesh {mesh} ({len(f)} triangles), pooled pick/plain {r_plain:.4f}, pick/SAH {r_sah:.4f}, "
          f"A/A {r_aa:.4f} (equal to scores.json)")
    with open(os.path.join(OUTD, "03_time", mesh, "timing_trees.csv"), newline="") as fh:
        trees = list(csv.DictReader(fh))
    usable_mb = sum(int(r["bytes"]) for r in trees if int(r["tree"]) >= 0 and r["status"] == "ok") / 1e6
    poses = read_poses(os.path.join(P78, mesh, "poses.csv"))

    save = 1 - T["pick"] / T["plain"]
    order_v = np.argsort(save, kind="stable")
    sel = [order_v[int(round(q * (len(order_v) - 1)))] for q in (0.25, 0.5, 0.75)]
    used = np.unique(picks[~rej])
    counts = np.bincount(picks[~rej], minlength=153)

    # ---------------------------------------------------------------- figure
    widths = [0.214, 0.296, 0.236, 0.226]
    if turbo:
        titles = ["1  Same mesh, same picks", "2  Per view: the same tree", "3  Time it again, in Turbo",
                  "4  Turbo against the record"]
        subs = [f"real mesh {short(mesh)}: {len(f)} triangles", "3 held-out views, picks read from 81",
                "216 held-out views, 50 shuffled rounds each", "26 meshes: 81's run (Performance) vs Turbo"]
    else:
        titles = ["1  One mesh, its trees", "2  Per view: pick one tree", "3  Time it on the clock",
                  "4  All 26 meshes"]
        subs = [f"real mesh {short(mesh)}: {len(f)} triangles", "3 held-out views of this mesh",
                "216 held-out views, 50 shuffled rounds each", "pooled time, held-out views"]
    fig, over, X = new_strip(4, widths, titles, subs)

    # ---- panel 1: the mesh with the picked planes
    a1 = fig.add_axes([X[0] + 0.006, 0.470, widths[0] - 0.012, 0.400])
    mid = (lo + hi) / 2
    d = np.array([1.0, 0.65, 1.3])
    eye1 = mid + d / np.linalg.norm(d) * 6 * np.linalg.norm(hi - lo)
    corners = np.array([[(hi if (k >> a) & 1 else lo)[a] for a in range(3)] for k in range(8)])
    b1, _ = draw_mesh(a1, v, f, eye1, mid, np.array([0.0, 1.0, 0.0]), np.tile(MESH_RGB, (len(f), 1)), None,
                      edge="#64748B", lw=0.25, extra_pts=corners, frame=1.04)
    top = np.argsort(-counts)[:min(3, len(used))]
    for p in used:
        ax_p, off_p, pos_p = plane_of_index(p, lo, hi)
        strong = p in top
        overlay_poly(a1, axis_plane_quad(ax_p, pos_p, lo, hi), eye1, b1, None, fc=ORANGE if strong else LIGHT_FC,
                     ec=RUST if strong else ORANGE, alpha=0.18 if strong else 0.06, lw=1.4 if strong else 0.6)
    for e0, e1 in box_edges(lo, hi):
        xy = project(np.array([e0, e1]), eye1, b1)[0]
        a1.plot(xy[:, 0], xy[:, 1], color=GREY, lw=0.7, zorder=3)
    top_txt = ", ".join(f"{p}: {counts[p]}" for p in top)
    panel_text(over, X[0], 0.462, [
        f"{int(ok.sum())} of 153 axis planes usable; each",
        "is a joined tree, built once and kept",
        f"({usable_mb:.1f} MB here, not charged).",
        f"The 216 held-out views picked {len(used)} of them;",
        "most picked (plane: views):",
        f"{top_txt}.",
        f"Rejected picks fall back to plain: {int(rej.sum())}."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=ORANGE, alpha=0.35, ec=RUST),
                      Rectangle((0, 0), 1, 1, fc="#FDE2C8", ec=ORANGE), Line2D([], [], color=GREY, lw=0.8)],
               ["most picked planes", "other picked", "mesh box"], loc="upper left",
               bbox_to_anchor=(X[0] + 0.003, 0.272), fontsize=9, frameon=False, handlelength=1.2, labelspacing=0.3,
               ncol=2, columnspacing=0.6)

    # ---- panel 2: three held-out views
    cw = (widths[1] - 0.016) / 3
    labels = ["25th", "median", "75th"]
    for j, ci in enumerate(sel):
        row = int(cap[ci])
        eye, tgt, up = poses["eye"][row], poses["target"][row], poses["up"][row]
        p = int(picks[ci])
        a2 = fig.add_axes([X[1] + 0.008 + j * cw, 0.555, cw - 0.004, 0.290])
        if rej[ci]:
            rgb = np.tile(MESH_RGB, (len(f), 1))
        else:
            ax_p, off_p, pos_p = plane_of_index(p, lo, hi)
            rgb = np.where((cen[:, ax_p] < pos_p)[:, None], LOW_RGB, HIGH_RGB)
        b2, _ = draw_mesh(a2, v, f, eye, tgt, up, rgb, None, extra_pts=corners, frame=1.03)
        if not rej[ci]:
            overlay_poly(a2, axis_plane_quad(ax_p, pos_p, lo, hi), eye, b2, None, alpha=0.22, lw=1.8)
        for e0, e1 in box_edges(lo, hi):
            xy = project(np.array([e0, e1]), eye, b2)[0]
            a2.plot(xy[:, 0], xy[:, 1], color=GREY, lw=0.6, zorder=3)
        a2.set_title(f"view {row} ({labels[j]})", fontsize=9.5, color=SLATE, pad=2)
        what = "rejected: plain tree" if rej[ci] else f"plane {p} ({'xyz'[ax_p]} {off_p:.2f})"
        over.text(X[1] + 0.008 + j * cw + cw / 2, 0.545,
                  f"{what}\n{T['pick'][ci] / RAYS:.0f} ns per ray\n{100 * (T['pick'][ci] / T['plain'][ci] - 1):+.1f} % "
                  f"vs plain\n{100 * (T['pick'][ci] / T['sah'][ci] - 1):+.1f} % vs SAH",
                  ha="center", va="top", fontsize=9.5, color=DARK, linespacing=1.3)
    panel_text(over, X[1], 0.418, [
        "Winner 75's lookup (nearest stored view) names one",
        "prebuilt tree per view; that tree traces the view's",
        "64 x 64 rays. Views shown: 25th, 50th and 75th",
        "percentile of the time saved against the plain",
        f"bvh-index tree, over the {len(cap)} held-out views."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=ORANGE, alpha=0.4, ec=RUST), Rectangle((0, 0), 1, 1, fc=LOW_RGB),
                      Rectangle((0, 0), 1, 1, fc=HIGH_RGB), Line2D([], [], color=GREY, lw=0.8)],
               ["picked root plane", "low subtree", "high subtree", "mesh box"], loc="upper left",
               bbox_to_anchor=(X[1] + 0.003, 0.270), fontsize=9, frameon=False, ncol=2, handlelength=1.1,
               columnspacing=0.8, labelspacing=0.3)

    # ---- panel 3: per-view time ratios on this mesh
    a3 = fig.add_axes([X[2] + 0.045, 0.560, widths[2] - 0.060, 0.295])
    series = [("pick / plain bvh-index", T["pick"] / T["plain"], ORANGE),
              ("pick / default SAH", T["pick"] / T["sah"], SLATE),
              ("A/A: SAH copy / SAH", T["sah_b"] / T["sah"], GREEN)]
    lo_r = min(s[1].min() for s in series)
    hi_r = max(s[1].max() for s in series)
    bins = np.linspace(np.floor(lo_r * 100) / 100, np.ceil(hi_r * 100) / 100, 36)
    for name, r, c in series:
        a3.hist(r, bins=bins, histtype="stepfilled", color=c, alpha=0.30)
        a3.hist(r, bins=bins, histtype="step", color=c, lw=1.6)
        a3.axvline(np.median(r), color=c, lw=1.2, ls="--")
    a3.axvline(1.0, color=DARK, lw=0.9)
    a3.set_xlabel("time ratio per view (1 = same)", fontsize=9, color=SLATE)
    a3.set_ylabel("views", fontsize=9, color=SLATE)
    a3.tick_params(labelsize=9, colors=SLATE)
    for s in ("top", "right"):
        a3.spines[s].set_visible(False)
    ns = {k: T[k].sum() / len(cap) / RAYS for k in T}
    panel_text(over, X[2], 0.440, [
        f"Mean per ray: pick {ns['pick']:.1f} ns, plain {ns['plain']:.1f} ns,",
        f"default SAH {ns['sah']:.1f} ns (one thread, traversal",
        "only; trees built outside the timed loop).",
        f"Pooled: pick / plain {r_plain:.3f}, pick / SAH {r_sah:.3f};",
        f"A/A {r_aa:.4f} (limit: within 0.25 % of 1)."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=c, alpha=0.5, ec=c) for _, _, c in series] +
               [Line2D([], [], color=SLATE, ls="--", lw=1.2)], [s[0] for s in series] + ["median of each"],
               loc="upper left", bbox_to_anchor=(X[2] + 0.003, 0.285), fontsize=9, frameon=False, ncol=2,
               columnspacing=0.6,
               handlelength=1.2, labelspacing=0.3)

    # ---- panel 4
    meshes = list(scores)
    vp = np.array([scores[m]["ratio_vs_plain"] for m in meshes])
    vs = np.array([scores[m]["ratio_vs_sah"] for m in meshes])
    va = np.array([scores[m]["aa_ratio"] for m in meshes])
    me = meshes.index(mesh)
    if not turbo:
        a4 = fig.add_axes([X[3] + 0.072, 0.660, widths[3] - 0.085, 0.190])
        for y, vals, c in ((0, vp, ORANGE), (1, va, GREEN)):
            a4.scatter(vals, np.full(len(vals), y), s=24, color=c, zorder=3, alpha=0.85)
            a4.scatter([vals[me]], [y], s=80, facecolor="none", edgecolor=DARK, lw=1.4, zorder=4)
        a4.axvline(1.0, color=DARK, lw=0.8)
        a4.set_yticks([0, 1])
        a4.set_yticklabels(["pick /\nplain", "A/A"], fontsize=9, color=DARK)
        a4.set_ylim(-0.6, 1.6)
        a4.set_xlim(0.87, 1.015)
        a4.tick_params(axis="x", labelsize=9, colors=SLATE)
        a4.set_title("time ratio, linear scale", fontsize=9.5, color=SLATE, pad=2)
        a5 = fig.add_axes([X[3] + 0.072, 0.470, widths[3] - 0.085, 0.110])
        a5.scatter(vs, np.zeros(len(vs)), s=24, color=SLATE, zorder=3, alpha=0.85)
        a5.scatter([vs[me]], [0], s=80, facecolor="none", edgecolor=DARK, lw=1.4, zorder=4)
        a5.axvline(1.0, color=DARK, lw=0.8)
        a5.set_xscale("log")
        a5.set_xlim(0.1, 1.1)
        a5.set_xticks([0.1, 0.2, 0.5, 1.0])
        a5.set_xticklabels(["0.1", "0.2", "0.5", "1"])
        a5.set_yticks([0])
        a5.set_yticklabels(["pick /\nSAH"], fontsize=9, color=DARK)
        a5.tick_params(axis="x", labelsize=9, colors=SLATE)
        a5.set_title("log scale", fontsize=9.5, color=SLATE, pad=2)
        for a in (a4, a5):
            for s_ in ("top", "right"):
                a.spines[s_].set_visible(False)
        panel_text(over, X[3], 0.400, [
            f"Pick / plain bvh-index: {vp.min():.3f} to {vp.max():.4f},",
            f"below 1 on {int((vp < 1).sum())} of 26. Pick / default SAH:",
            f"{vs.min():.3f} to {vs.max():.3f}, below 1 on all 26 (the gate).",
            f"A/A within {100 * np.abs(va - 1).max():.2f} % of 1 on every mesh."])
        add_legend(over, [Line2D([], [], marker="o", ls="", color=ORANGE, ms=6),
                          Line2D([], [], marker="o", ls="", color=SLATE, ms=6),
                          Line2D([], [], marker="o", ls="", color=GREEN, ms=6),
                          Line2D([], [], marker="o", ls="", mfc="none", mec=DARK, ms=9)],
                   ["pick / plain", "pick / SAH", "A/A control", "panels 1-3 mesh"],
                   loc="upper left", bbox_to_anchor=(X[3] + 0.003, 0.280), fontsize=9, frameon=False, ncol=2,
                   handlelength=1.0, labelspacing=0.3)
        result = ("Per view: one nearest-neighbour lookup (about 0.09 ms per view, recorded, not in the traversal time) "
                  "and one prebuilt tree traces the rays. Recorded (full run 2026-11-09, PASS 26/26, Performance power "
                  "mode): up to 11.5 % faster than the plain bvh-index tree, the same library's single tree (faster on 25 "
                  "of 26 meshes); 1.4 to 86.7 % faster than the default SAH tree, most of which comes from the library. "
                  "Building and storing the 153 trees is not charged.")
    else:
        r81p = np.array([rec81[m]["ratio_vs_plain"] for m in meshes])
        r81s = np.array([rec81[m]["ratio_vs_sah"] for m in meshes])
        a4 = fig.add_axes([X[3] + 0.062, 0.600, widths[3] - 0.075, 0.250])
        a4.plot([0.87, 1.01], [0.87, 1.01], color=GREY, lw=0.9, zorder=1)
        a4.scatter(r81p, vp, s=24, color=ORANGE, zorder=3)
        a4.scatter([r81p[me]], [vp[me]], s=80, facecolor="none", edgecolor=DARK, lw=1.4, zorder=4)
        a4.axhline(1.0, color=DARK, lw=0.6, ls=":")
        a4.set_xlim(0.87, 1.01)
        a4.set_ylim(0.87, 1.01)
        a4.set_xlabel("81's record (Performance)", fontsize=9, color=SLATE, labelpad=1)
        a4.set_ylabel("Turbo", fontsize=9, color=SLATE)
        a4.set_title("pick / plain bvh-index (line: equal)", fontsize=9.5, color=SLATE, pad=2)
        a4.tick_params(labelsize=9, colors=SLATE)
        a5 = fig.add_axes([X[3] + 0.062, 0.445, widths[3] - 0.075, 0.075])
        a5.scatter(100 * (vp - r81p), np.zeros(26), s=22, color=ORANGE, zorder=3, alpha=0.85)
        a5.scatter(100 * (vs - r81s), np.ones(26), s=22, color=SLATE, zorder=3, alpha=0.85)
        a5.axvline(0, color=DARK, lw=0.8)
        a5.set_xlim(-1.2, 1.2)
        a5.set_ylim(-0.7, 1.7)
        a5.set_yticks([0, 1])
        a5.set_yticklabels(["/ plain", "/ SAH"], fontsize=9, color=DARK)
        a5.set_title("Turbo minus record, points", fontsize=9.5, color=SLATE, pad=2)
        a5.tick_params(axis="x", labelsize=9, colors=SLATE)
        for a in (a4, a5):
            for s_ in ("top", "right"):
                a.spines[s_].set_visible(False)
        dp = 100 * np.abs(vp - r81p).max()
        ds = 100 * np.abs(vs - r81s).max()
        panel_text(over, X[3], 0.375, [
            f"Pick / plain: {vp.min():.3f} to {vp.max():.4f} in Turbo",
            f"({r81p.min():.3f} to {r81p.max():.4f} recorded); below 1",
            f"on {int((vp < 1).sum())} of 26 ({int((r81p < 1).sum())} of 26). Pick / SAH: {vs.min():.3f}",
            f"to {vs.max():.3f} ({r81s.min():.3f} to {r81s.max():.3f}); each mesh",
            f"within {ds:.1f} points. A/A within {100 * np.abs(va - 1).max():.2f} % of 1."])
        add_legend(over, [Line2D([], [], marker="o", ls="", color=ORANGE, ms=6),
                          Line2D([], [], marker="o", ls="", color=SLATE, ms=6),
                          Line2D([], [], marker="o", ls="", mfc="none", mec=DARK, ms=9)],
                   ["pick / plain", "pick / SAH", "panels 1-3 mesh"],
                   loc="upper left", bbox_to_anchor=(X[3] + 0.003, 0.242), fontsize=9, frameon=False, ncol=3,
                   handlelength=1.0, columnspacing=0.6, labelspacing=0.3)
        rec_mesh = rec81[mesh]
        print(f"191: {mesh} record pick/plain {rec_mesh['ratio_vs_plain']:.4f} vs Turbo {r_plain:.4f}; max diff plain "
              f"{dp:.2f} pts, SAH {ds:.2f} pts")
        result = ("What the repeat changed: only the power mode (Turbo instead of 81's Performance); the same tool binary, "
                  "26 meshes, 216 held-out views, picks and trees, read from 81's frozen output. Recorded (full run "
                  "2026-11-25, PASS 26/26): it held, up to 11.5 % faster than the plain bvh-index tree, the same library's "
                  "single tree, on all 26 meshes, and 1.4 to 87.4 % faster than the default SAH tree, most of which comes "
                  "from the library. Building and storing the 153 trees is not charged.")

    src_rec = ("winning_ideas/191_root_bvh_time_wider_turbo_confirm/GRADUATION.md, gate_summary.md" if turbo else
               "winning_ideas/81_root_bvh_time_wider/GRADUATION.md, README.md (Outcome)")
    o_rel = rel(OUTD)
    source = (f"Source (<m> = {mesh}): mesh external/downloads/objaverse/meshes/<m>.obj (sha256 checked against "
              f"configs/sweep.json); picks {o_rel}/02_picks/<m>/picks.npz{EQ81 if turbo else ''}; per-view "
              f"timings {o_rel}/03_time/<m>/timing.csv and timing_trees.csv; planes and side counts "
              f"{rel(P78)}/<m>/x75_planes.csv (side counts re-done by triangle centroid and checked); views "
              f"{rel(P78)}/<m>/poses.csv; per-mesh ratios "
              f"{rel(os.path.join(OUTD, '04_score', 'scores.json'))}"
              f"{' and ' + rel(os.path.join(W81, '04_score', 'scores.json')) if turbo else ''} (this mesh's pooled ratios "
              f"re-done from timing.csv and equal); record {src_rec}. Mesh picked by a stated rule: the lower of the two "
              f"middle meshes by recorded pick / plain bvh-index time. Views drawn along each recorded camera direction "
              f"(orthographic, framed to fit the mesh box); panel 1 is a fixed three-quarter view. Meshes drawn in "
              f"matplotlib (painter's order, every triangle).")
    bottom_lines(over, result, source)
    fig.savefig(OUT, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", OUT)


LIGHT_FC = "#FDE2C8"

if __name__ == "__main__":
    build("81")
