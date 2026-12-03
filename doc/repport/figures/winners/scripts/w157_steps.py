"""Steps figure for winner 157 (grid classifier with offset bins): one row of 4 panels, one state of the method each,
on the real bunny, one real held-out view, the network's real outputs and the measured costs of every candidate split.

  (1) the bunny seen from one held-out camera; the 30 view features the network reads are built from that pose;
  (2) the network's real outputs for that view: 21 tilts (family-3 icosphere normals) with their probabilities, then the
      25 offset bins of the picked tilt;
  (3) the measured counted cost of all 21 x 25 candidate root splits of that view, over the AA-SAH cost; the network's
      pick and the cheapest cell marked;
  (4) the picked root split on the mesh (both sides), and the pooled result over the 600 held-out views.

View rule: among the 600 held-out views (seed 1337, the worst seed for cost), the view whose cost / AA-SAH is closest to
the pooled ratio (0.991), so the example saves what the method saves on average.

Data (read, never written):
  mesh        external/3d/bunny.obj.txt
  dataset     playground/_cache/datasets/bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8_fam-free_oriented.nospds and its
              .nospfam sidecar (poses, AA-SAH cost, the measured cost of all 21 x 25 candidates), read with
              playground/_shared/family_root.load_labels
  split       winning_ideas/_output/157_grid_classifier_offset_bins/full/04_split/split_indices.json
  outputs     .../full/10_latency/confirm_s1337_outputs_0.f32 and confirm_s1337_decisions.csv (the native AVX2 network's
              logits and decisions, row = held-out view)
  scored      .../full/12_eval/offset_bins_s1337_views.csv, grid_21x25_s1337_views.csv, pca_views.csv (measured cost per
              view; the picked cell's cost in the sidecar is checked equal to it)
  record      winning_ideas/157_grid_classifier_offset_bins/GRADUATION.md (Evidence and Correction 2026-12-02),
              .../full/breakdown.json

Writes doc/repport/figures/winners/w157_steps.png (220 dpi).
"""
import csv
import json
import os
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle, Circle  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from w075_steps import (REPO, ORANGE, RUST, SLATE, GREY, DARK, GREEN, LOW_RGB, HIGH_RGB, rel, load_obj,  # noqa: E402
                        draw_mesh, overlay_poly, plane_box_polygon, box_edges, project, new_strip, panel_text,
                        bottom_lines, add_legend)

O = os.path.join(REPO, "winning_ideas", "_output", "157_grid_classifier_offset_bins", "full")
DS = os.path.join(REPO, "playground", "_cache", "datasets",
                  "bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8_fam-free_oriented.nospds")
K, NN = 25, 21
T_LO, T_HI = 0.02, 0.98


def icosphere_hemisphere(level=1):
    """nosp::math::IcosphereHemisphere: icosphere vertices, sign-canonical, antipodes merged, axes added, sorted."""
    phi = (1 + 5 ** 0.5) / 2
    v = [np.array(p, np.float64) for p in ((-1, phi, 0), (1, phi, 0), (-1, -phi, 0), (1, -phi, 0), (0, -1, phi),
                                           (0, 1, phi), (0, -1, -phi), (0, 1, -phi), (phi, 0, -1), (phi, 0, 1),
                                           (-phi, 0, -1), (-phi, 0, 1))]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
         (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
         (8, 6, 7), (9, 8, 1)]
    v = [p / np.linalg.norm(p) for p in v]
    for _ in range(level):
        mid = {}
        nf = []
        for a, b, c in f:
            ids = []
            for x, y in ((a, b), (b, c), (c, a)):
                key = (min(x, y), max(x, y))
                if key not in mid:
                    s = v[x] + v[y]
                    v.append(s / np.linalg.norm(s))
                    mid[key] = len(v) - 1
                ids.append(mid[key])
            nf += [(a, ids[0], ids[2]), (b, ids[1], ids[0]), (c, ids[2], ids[1]), tuple(ids)]
        f = nf
    out = []
    for p in list(v) + [np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0])]:
        p = p.copy()
        for k in range(3):
            if abs(p[k]) > 1e-9:
                if p[k] < 0:
                    p = -p
                break
        if not any(np.all(np.abs(q - p) < 1e-9) for q in out):
            out.append(p)
    out.sort(key=lambda p: tuple(p))
    return np.array(out, np.float32).astype(np.float64)


def read_views(path):
    with open(path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    return {int(r["view_id"]): r for r in rows}


def main():
    OUT = os.path.normpath(os.path.join(HERE, "..", "w157_steps.png"))
    for p in ("playground/_shared", "tools/training"):
        sys.path.insert(0, os.path.join(REPO, p))
    import family_root as F  # noqa: E402

    lab = F.load_labels(__import__("pathlib").Path(DS), F.FREE_ORIENTED)
    assert lab.offset_count == K and lab.costs.shape[1] == NN * K
    split = json.load(open(os.path.join(O, "04_split", "split_indices.json")))
    test = np.array(split["test"], np.int64)
    out = np.fromfile(os.path.join(O, "10_latency", "confirm_s1337_outputs_0.f32"), "<f4").reshape(len(test), NN + K)
    with open(os.path.join(O, "10_latency", "confirm_s1337_decisions.csv"), newline="") as fh:
        dec = sorted((r for r in csv.DictReader(fh) if r["variant"] == "avx2#0"), key=lambda r: int(r["row"]))
    cls = np.array([int(r["class"]) for r in dec])
    binp = np.array([int(r["bin"]) for r in dec])
    assert np.array_equal(cls, out[:, :NN].argmax(1)) and np.array_equal(binp, out[:, NN:].argmax(1))
    ev = read_views(os.path.join(O, "12_eval", "offset_bins_s1337_views.csv"))
    grid = read_views(os.path.join(O, "12_eval", "grid_21x25_s1337_views.csv"))
    pca = read_views(os.path.join(O, "12_eval", "pca_views.csv"))
    pred = np.array([float(ev[v]["pred_cost"]) for v in test])
    aa = np.array([float(ev[v]["sah_cost_dataset"]) for v in test])
    opt = np.array([float(ev[v]["opt_cost"]) for v in test])
    cube = lab.costs[test].reshape(len(test), NN, K).astype(np.float64)
    picked = cube[np.arange(len(test)), cls, binp]
    assert np.max(np.abs(picked / pred - 1)) < 1e-6, "sidecar cost of the decoded cell differs from the scored cost"
    r_aa = pred.sum() / aa.sum()
    r_pca = pred.sum() / sum(float(pca[v]["pred_cost"]) for v in test)
    r_grid = sum(float(grid[v]["pred_cost"]) for v in test) / aa.sum()
    r_opt = opt.sum() / aa.sum()
    r_pca_aa = sum(float(pca[v]["pred_cost"]) for v in test) / aa.sum()
    bd = json.load(open(os.path.join(O, "breakdown.json")))
    assert abs(r_aa - bd["cost"]["model_vs_aa"]) < 1e-9 and abs(r_opt - bd["cost"]["oracle_vs_aa"]) < 1e-6, (r_aa, r_opt)
    print(f"pooled over {len(test)} views: net/AA {r_aa:.6f}, net/PCA {r_pca:.6f}, grid/AA {r_grid:.6f}, "
          f"oracle/AA {r_opt:.6f} (net and oracle equal breakdown.json)")

    ratio = pred / aa
    i = int(np.argmin(np.abs(ratio - r_aa)))
    view = int(test[i])
    pose = lab.records["pose"][view]
    eye = np.array([pose["posX"], pose["posY"], pose["posZ"]], np.float64)
    prov = json.load(open(DS + ".provenance.json"))
    lo_b = np.array([prov[f"aabb_min_{a}"] for a in "xyz"])
    hi_b = np.array([prov[f"aabb_max_{a}"] for a in "xyz"])
    target = (lo_b + hi_b) / 2
    up = np.array([0.0, 1.0, 0.0])
    normals = icosphere_hemisphere(1)
    assert len(normals) == NN
    v, f = load_obj(os.path.join(REPO, "external", "3d", "bunny.obj.txt"))
    assert np.allclose(v.min(0), lo_b, atol=1e-5) and np.allclose(v.max(0), hi_b, atol=1e-5)
    cen = v[f].mean(1)
    c_i, b_i = int(cls[i]), int(binp[i])
    t_i = T_LO + (T_HI - T_LO) * b_i / (K - 1)
    n_i = normals[c_i]
    proj = cen @ n_i
    d_i = proj.min() + t_i * (proj.max() - proj.min())
    side = proj - d_i >= 0
    cv = cube[i] / aa[i]
    best = np.unravel_index(np.nanargmin(np.where(np.isfinite(cv), cv, np.inf)), cv.shape)
    lp = out[i, :NN] - out[i, :NN].max()
    prob = np.exp(lp) / np.exp(lp).sum()
    lb = out[i, NN:] - out[i, NN:].max()
    pbin = np.exp(lb) / np.exp(lb).sum()
    print(f"view {view} (row {i}): pick normal {c_i} bin {b_i} (t {t_i:.2f}), cost/AA {ratio[i]:.4f}; cheapest "
          f"normal {best[0]} bin {best[1]} at {np.nanmin(cv):.4f}; finite cells {int(np.isfinite(cv).sum())}")

    # ---------------------------------------------------------------- figure
    widths = [0.214, 0.250, 0.272, 0.226]
    titles = ["1  One held-out camera", "2  The network decides", "3  What every choice costs",
              "4  Split the root, build"]
    subs = [f"real bunny, 4,968 triangles; view {view} of 6,000",
            "21 tilts, then 25 positions of that tilt", "measured: 21 x 25 root splits of this view",
            "the picked root split, and 600 held-out views"]
    fig, over, X = new_strip(4, widths, titles, subs)
    corners = np.array([[(hi_b if (k >> a) & 1 else lo_b)[a] for a in range(3)] for k in range(8)])

    # ---- panel 1: the camera's view of the bunny
    a1 = fig.add_axes([X[0] + 0.008, 0.470, widths[0] - 0.016, 0.400])
    b1, _ = draw_mesh(a1, v, f, eye, target, up, np.tile(np.array(matplotlib.colors.to_rgb("#CBD5E1")), (len(f), 1)),
                      None, extra_pts=corners, frame=1.04)
    for e0, e1 in box_edges(lo_b, hi_b):
        xy = project(np.array([e0, e1]), eye, b1)[0]
        a1.plot(xy[:, 0], xy[:, 1], color=GREY, lw=0.7, zorder=3)
    dist = np.linalg.norm(eye - target) / np.linalg.norm(hi_b - lo_b) * 2
    panel_text(over, X[0], 0.455, [
        "Seen along this camera's direction.",
        "From its pose (position, turn, field of",
        "view) the native code builds the 30 view",
        "features the network reads (0.07 us).",
        f"Camera at {dist:.1f} box half-diagonals from",
        "the centre; split views: 4,800 training,",
        f"600 validation, {len(test)} held out (this one)."])
    add_legend(over, [Line2D([], [], color=GREY, lw=0.8)], ["mesh box (the root's box)"], loc="upper left",
               bbox_to_anchor=(X[0] + 0.003, 0.245), fontsize=9, frameon=False, handlelength=1.2)

    # ---- panel 2: the network's outputs
    a2 = fig.add_axes([X[1] + 0.012, 0.560, 0.105, 0.290])
    right, upv, fwd = b1
    a2.add_patch(Circle((0, 0), 1.0, fc="#F8FAFC", ec=SLATE, lw=1.0))
    cmap = matplotlib.colormaps["Oranges"]
    for k, n in enumerate(normals):
        nn = n if n @ (-fwd) >= 0 else -n
        x, y = nn @ right, nn @ upv
        a2.plot([0, x * 0.92], [0, y * 0.92], color=GREY, lw=0.4, zorder=1)
        a2.scatter([x], [y], s=30 + 260 * prob[k], color=cmap(0.25 + 0.75 * prob[k] / prob.max()), ec=RUST, lw=0.5,
                   zorder=3)
        if k == c_i:
            a2.scatter([x], [y], s=520, facecolor="none", ec=DARK, lw=1.8, zorder=4)
        if k == best[0]:
            a2.scatter([x], [y], s=70, marker="x", color=GREEN, lw=2.0, zorder=5)
    a2.set_xlim(-1.15, 1.15)
    a2.set_ylim(-1.15, 1.15)
    a2.set_aspect("equal")
    a2.axis("off")
    a2.set_title("21 tilts, as seen", fontsize=9.5, color=SLATE, pad=2)
    a2b = fig.add_axes([X[1] + 0.140, 0.580, widths[1] - 0.150, 0.250])
    tgrid = T_LO + (T_HI - T_LO) * np.arange(K) / (K - 1)
    cols = [ORANGE if k == b_i else "#FDBA74" for k in range(K)]
    a2b.bar(tgrid, pbin, width=0.032, color=cols)
    if best[0] == c_i:
        a2b.scatter([tgrid[best[1]]], [pbin[best[1]] + 0.04], marker="x", color=GREEN, s=50, lw=2.0)
    a2b.set_xlabel("position along the tilt (0 to 1)", fontsize=9, color=SLATE)
    a2b.set_title(f"tilt {c_i}: 25 positions, prob.", fontsize=9.5, color=SLATE, pad=2)
    a2b.tick_params(labelsize=9, colors=SLATE)
    for s_ in ("top", "right"):
        a2b.spines[s_].set_visible(False)
    panel_text(over, X[1], 0.455, [
        "Two layers of 128, then 21 tilt scores; the",
        f"best tilt ({c_i}, p = {prob[c_i]:.2f}) opens its row of 25",
        f"position scores; best bin {b_i}: t = {t_i:.2f}, always a",
        "measured candidate. About 26 k of 91 k weights",
        "read; 1.5 us per decision on one CPU core",
        "(mean, worst seed; 2.0 us at the 99th pct.)."])
    add_legend(over, [Line2D([], [], marker="o", ls="", mfc="#FDBA74", mec=RUST, ms=8),
                      Line2D([], [], marker="o", ls="", mfc="none", mec=DARK, ms=11, mew=1.6),
                      Line2D([], [], marker="x", ls="", color=GREEN, ms=8, mew=2),
                      Rectangle((0, 0), 1, 1, fc=ORANGE)],
               ["tilt (size, shade = probability)", "picked tilt", "cheapest measured", "picked position"],
               loc="upper left", bbox_to_anchor=(X[1] + 0.003, 0.272), fontsize=9, frameon=False, ncol=2,
               handlelength=1.0, columnspacing=0.6, labelspacing=0.3)

    # ---- panel 3: the measured cost grid
    a3 = fig.add_axes([X[2] + 0.040, 0.515, widths[2] - 0.055, 0.335])
    cm3 = matplotlib.colors.LinearSegmentedColormap.from_list("gr", ["#15803D", "#86EFAC", "#FFFFFF", "#FDBA74",
                                                                      "#9A3412"])
    nrm3 = matplotlib.colors.TwoSlopeNorm(vmin=0.98, vcenter=1.0, vmax=1.20)
    img = np.empty(cv.shape + (3,))
    fin = np.isfinite(cv)
    img[fin] = cm3(nrm3(cv[fin]))[:, :3]
    img[~fin] = matplotlib.colors.to_rgb("#D1D5DB")
    a3.imshow(img, aspect="auto", interpolation="nearest", extent=(-0.5, K - 0.5, NN - 0.5, -0.5))
    a3.add_patch(Rectangle((b_i - 0.5, c_i - 0.5), 1, 1, fill=False, ec=DARK, lw=2.0))
    a3.scatter([best[1]], [best[0]], marker="x", color=GREEN, s=60, lw=2.0, zorder=5)
    a3.set_xlabel("position bin (0 to 24)", fontsize=9, color=SLATE)
    a3.set_ylabel("tilt (0 to 20)", fontsize=9, color=SLATE)
    a3.set_yticks([0, 5, 10, 15, 20])
    a3.tick_params(labelsize=9, colors=SLATE)
    panel_text(over, X[2], 0.410, [
        "Each cell: the root split's measured counted",
        "cost (rebuild + 64 x 64 rays) over AA-SAH, an",
        f"axis-aligned SAH split search. Picked cell: {ratio[i]:.4f}",
        f"(cheapest: {np.nanmin(cv):.4f}). {int((~fin).sum())} of 525 cells are",
        "degenerate (a side too small) and never picked."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc="#15803D"), Rectangle((0, 0), 1, 1, fc="#FFFFFF", ec=GREY),
                      Rectangle((0, 0), 1, 1, fc="#9A3412"), Rectangle((0, 0), 1, 1, fc="#D1D5DB"),
                      Rectangle((0, 0), 1, 1, fill=False, ec=DARK, lw=2),
                      Line2D([], [], marker="x", ls="", color=GREEN, ms=8, mew=2)],
               ["2 % cheaper", "same as AA-SAH", "20 % dearer", "degenerate", "network's pick", "cheapest"],
               loc="upper left", bbox_to_anchor=(X[2] + 0.003, 0.268), fontsize=9, frameon=False, ncol=3,
               handlelength=1.0, columnspacing=0.6, labelspacing=0.3)

    # ---- panel 4: the split on the mesh and the pooled result
    a4 = fig.add_axes([X[3] + 0.050, 0.600, 0.125, 0.245])
    rgb4 = np.where(side[:, None], HIGH_RGB, LOW_RGB)
    b4, _ = draw_mesh(a4, v, f, eye, target, up, rgb4, None, extra_pts=corners, frame=1.04)
    overlay_poly(a4, plane_box_polygon(n_i, d_i, lo_b, hi_b), eye, b4, None, alpha=0.22, lw=1.6)
    for e0, e1 in box_edges(lo_b, hi_b):
        xy = project(np.array([e0, e1]), eye, b4)[0]
        a4.plot(xy[:, 0], xy[:, 1], color=GREY, lw=0.6, zorder=3)
    a4.set_title(f"sides: {int((~side).sum()):,} and {int(side.sum()):,} triangles", fontsize=9.5, color=SLATE, pad=2)
    a5 = fig.add_axes([X[3] + 0.072, 0.400, widths[3] - 0.105, 0.150])
    names = ["AA-SAH", "PCA split", "network", "plain grid", "cheapest"]
    vals = [1.0, r_pca_aa, r_aa, r_grid, r_opt]
    colsb = [GREY, SLATE, ORANGE, "#FDBA74", "#CBD5E1"]
    a5.barh(range(5), vals, color=colsb, height=0.7)
    for k, val in enumerate(vals):
        a5.text(val + 0.001, k, f"{val:.3f}", va="center", fontsize=9, color=DARK)
    a5.set_xlim(0.98, 1.035)
    a5.set_yticks(range(5))
    a5.set_yticklabels(names, fontsize=9, color=DARK)
    a5.invert_yaxis()
    a5.tick_params(axis="x", labelsize=9, colors=SLATE)
    a5.set_title("cost / AA-SAH, 600 views", fontsize=9.5, color=SLATE, pad=2)
    for s_ in ("top", "right"):
        a5.spines[s_].set_visible(False)
    panel_text(over, X[3], 0.345, [
        "The builder splits the root there, then builds",
        f"below. {100 * (1 - r_aa):.1f} % below AA-SAH, {100 * (1 - r_pca):.1f} % below PCA;",
        f"the plain 21 x 25 grid (the ablation, no bins)",
        f"is {100 * (r_aa - r_grid):.2f} points better still."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=ORANGE, alpha=0.4, ec=RUST), Rectangle((0, 0), 1, 1, fc=LOW_RGB),
                      Rectangle((0, 0), 1, 1, fc=HIGH_RGB)], ["picked root plane", "one side", "other side"],
               loc="upper left", bbox_to_anchor=(X[3] + 0.003, 0.240), fontsize=9, frameon=False, ncol=3,
               handlelength=1.0, columnspacing=0.6)

    result = ("Per view rebuild: 30 features + the network + decoding, 1.5 us mean (2.0 us at the 99th percentile, worst "
              "of 3 seeds) on one CPU core; the builder then splits the root at the decoded plane. Recorded (full run "
              "2026-11-19, PASS 3/3 seeds, counted cost on one mesh, not a frame time): 0.9 % cheaper than AA-SAH "
              "(ratio 0.991, 95 % upper 0.993) and 3.9 % cheaper than the PCA split; the added offset bins did not beat "
              "the plain 21 x 25 grid (correction of 2026-12-02).")
    source = (f"Source: mesh external/3d/bunny.obj.txt (box checked); poses, AA-SAH "
              f"and all 525 measured candidate costs from {rel(DS)} and its .nospfam sidecar (family_root.load_labels); "
              f"held-out split {rel(os.path.join(O, '04_split', 'split_indices.json'))}; network outputs and decisions "
              f"{rel(os.path.join(O, '10_latency'))}/confirm_s1337_outputs_0.f32 and confirm_s1337_decisions.csv (AVX2 "
              f"path; argmax checked equal); scored costs {rel(os.path.join(O, '12_eval'))}/offset_bins_s1337_views.csv, "
              f"grid_21x25_s1337_views.csv, pca_views.csv (decoded cell's cost equal; pooled ratios equal "
              f"breakdown.json); record winning_ideas/157_grid_classifier_offset_bins/GRADUATION.md. View "
              f"picked by a stated rule: cost / AA-SAH closest to the pooled ratio (seed 1337, the worst seed). The 21 "
              f"normals are re-done from nosp::math::IcosphereHemisphere(1), the plane from SweepNormals (projection range "
              f"of triangle centroids); panel 2's disk shows each normal turned toward the camera (schematic layout, real "
              f"probabilities). Meshes drawn along the camera direction (orthographic).")
    bottom_lines(over, result, source)
    fig.savefig(OUT, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
