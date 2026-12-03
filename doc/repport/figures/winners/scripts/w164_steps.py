"""Steps figure for winner 164 (tile light lists from a wide pose table): one row of 5 panels on the real mesh, the real
128 point lights, one real held-out view and the cell lists the table really serves for it.

  (1) the frame: the real mesh T100k_1 from a held-out far cap view, its 128 point lights (moved by the view's offset) and
      the 16 x 16 grid of 64-pixel tiles;
  (2) the usual way, rebuilt every frame (the binned build): every light against the column and row boundary planes,
      a light set per column and per row, each tile the AND of the two; the exact light count per tile;
  (3) the camera pose picks a stored cell: the view direction about the light ball (cube cell, 12 x 12 per face), the
      log distance (6 bands) and the view axis shift (6 x 6), packed into one key;
  (4) the cell's stored lists copied out: light count per tile, conservative for every pose of the cell (no light missed,
      but longer lists);
  (5) the frame cost of every arm on this view, every part counted (lookup, lists and the per-tile light loop, upload).

Data (read, never written):
  mesh, scene  playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/T100k_1.obj; idea 106's
               playground/_output/106_tiled_light_lists/full/02_scene/T100k_1/{lights,held_out_cameras,held_out_offsets,
               train_cameras,train_offsets}.csv (read through idea 164's state.json)
  run          playground/_output/164_tiled_lights_wide_pose_table/full/state.json (table spec, region radius),
               04_time/T100k_1/seed<S>/run_lights.csv (pairs, tiles, key, path, time per arm and view) and
               run_phases_view.csv (lookup, build and loop, upload per arm and view), 08_summary/gate_summary.md
  record       winning_ideas/164_tiled_lights_wide_pose_table/GRADUATION.md
The table file itself (413 MiB) was not kept by the run (keep_table_files false); the lists of the picked cell are re-made
here with the numpy mirror of the tool's FillTable from idea 164's own tests (tests/test_wide.py, _table_lists_of_cell) and
checked against the run's recorded pair and tile counts for this view.
Writes doc/repport/figures/winners/w164_steps.png.
"""
import json
import math
import os
import sys
import textwrap

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w146_steps as W  # noqa: E402
from w146_steps import (plt, Rectangle, Line2D, ORANGE, RUST, SLATE, GREY, DARK, GREEN, BLUE,  # noqa: E402
                        rgb, relo, add_legend, panel_text, titles, strip_canvas, source_block)
from matplotlib.patches import Circle  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

REPO = W.REPO
P164 = os.path.join(REPO, "playground", "_output", "164_tiled_lights_wide_pose_table", "full")
P106 = os.path.join(REPO, "playground", "_output", "106_tiled_light_lists", "full")
C = W.load_by_path("idea164_core_fig", os.path.join(REPO, "playground", "164_tiled_lights_wide_pose_table", "scripts",
                                                     "binned_core.py"))
MESH = "T100k_1"
WIDTH = HEIGHT = 1024
TILE = 64
CMAP = LinearSegmentedColormap.from_list("cnt", ["#FFF7ED", "#FDBA74", "#EA580C", "#7C2D12"])


def csvnum(path, width):
    return np.loadtxt(path, delimiter=",", skiprows=1).reshape(-1, width)


def read_csv_rows(path):
    import csv
    with open(path, newline="") as fh:
        lines = [ln for ln in fh if not ln.startswith("#")]
    return list(csv.DictReader(lines))


def table_lists_of_cell(spec, lights_rel, key, samples, radius, abs_eps, margin):
    """Idea 164's numpy mirror of the tool's FillTable for one cell (tests/test_wide.py, _table_lists_of_cell): the cell's
    centre pose, the lattice of poses of the cell, the growth of every light, and the binned lists of the grown lights in
    the centre pose's frame. Returns the (tiles, lights) mask."""
    e_c, f_c = C.pose_from_cell(spec, radius, key, [0.5] * 5)
    rho_c = float(np.linalg.norm(e_c))
    xyz = lights_rel[:, :3]
    centre = C.camera_space(e_c, f_c, xyz)
    grids = np.linspace(0.0, 1.0, samples)
    deltas = np.zeros(lights_rel.shape[0])
    for code in np.ndindex(*([samples] * 5)):
        e_p, f_p = C.pose_from_cell(spec, radius, key, [grids[c] for c in code])
        k = rho_c / float(np.linalg.norm(e_p))
        v = k * C.camera_space(e_p, f_p, xyz) - centre
        deltas = np.maximum(deltas, np.linalg.norm(v, axis=1) + np.maximum(0.0, (k - 1.0) * lights_rel[:, 3]))
    grown = np.column_stack([centre, lights_rel[:, 3] + margin * deltas + abs_eps * radius])
    tan_y = math.tan(math.radians(float(spec["fovy"])) / 2.0)
    view = {"eye": np.zeros(3), "forward": np.array([0.0, 0.0, 1.0]), "right": np.array([1.0, 0.0, 0.0]),
            "up": np.array([0.0, 1.0, 0.0]), "tan_y": tan_y, "tan_x": tan_y}
    xn, yn = C.boundary_planes(view, WIDTH, HEIGHT, TILE)
    cols = C.slab_sets(xn, grown[:, :3], grown[:, 3])
    rows = C.slab_sets(yn, grown[:, :3], grown[:, 3])
    return (rows[:, None, :] & cols[None, :, :]).reshape(rows.shape[0] * cols.shape[0], grown.shape[0])


def tile_grid(ax, n=16, color="#475569", lw=0.35):
    for k in range(n + 1):
        x = -1 + 2 * k / n
        ax.plot([x, x], [-1, 1], color=color, lw=lw, zorder=4)
        ax.plot([-1, 1], [x, x], color=color, lw=lw, zorder=4)


def heat(ax, counts, vmax, alpha=1.0, n=16):
    img = counts.reshape(n, n).astype(float)
    m = np.ma.masked_where(img == 0, img)
    ax.imshow(m, extent=(-1, 1, -1, 1), cmap=CMAP, vmin=0.5, vmax=vmax, interpolation="nearest", alpha=alpha, zorder=3)


def main():
    out = os.path.normpath(os.path.join(HERE, "..", "w164_steps.png"))
    st = json.load(open(os.path.join(P164, "state.json")))["stages"]
    src = st["source"]["outputs"]["src"]
    scene = src["scene"][MESH]
    rig = np.asarray(src["meshes"][MESH]["rig_centre"], np.float64)
    radius = float(scene["region_radius"])
    spec = st["time"]["outputs"]["tables"][MESH]["wide"]["spec"]
    stats = st["time"]["outputs"]["tables"][MESH]["wide"]["stats"]
    mib = st["time"]["outputs"]["tables"][MESH]["wide"]["mib"]
    cfg = json.load(open(os.path.join(REPO, "playground", "164_tiled_lights_wide_pose_table", "configs",
                                      "tiled_wide_pose_table.json")))
    lay = cfg["layouts"]["table"]
    lights_path = os.path.join(P106, scene["lights"])
    cams_path = os.path.join(P106, scene["held_out"]["cameras"])
    offs_path = os.path.join(P106, scene["held_out"]["offsets"])
    lights = csvnum(lights_path, 4)
    cams = csvnum(cams_path, 7)
    offs = csvnum(offs_path, 3)
    # the seed: the worst of the three (wide table / binned, pooled), as the gate takes it
    ratios = {}
    runs = {}
    for seed in (1337, 2024, 7):
        rows = read_csv_rows(os.path.join(P164, "04_time", MESH, f"seed{seed}", "run_lights.csv"))
        runs[seed] = rows
        t = sum(float(r["median_ns"]) for r in rows if r["arm"] == "table_wide")
        b = sum(float(r["median_ns"]) for r in rows if r["arm"] == "binned")
        ratios[seed] = t / b
    seed = max(ratios, key=ratios.get)
    lights_csv = os.path.join(P164, "04_time", MESH, f"seed{seed}", "run_lights.csv")
    phases_csv = os.path.join(P164, "04_time", MESH, f"seed{seed}", "run_phases_view.csv")
    rows = runs[seed]
    by = {(int(r["view"]), r["arm"]): r for r in rows}
    V = len(cams)
    # the view: the median per-view time ratio (table / binned) among the views the table serves
    hit = [v for v in range(V) if by[(v, "table_wide")]["path"] == "table"]
    r = {v: float(by[(v, "table_wide")]["median_ns"]) / float(by[(v, "binned")]["median_ns"]) for v in hit}
    order = sorted(hit, key=lambda v: (r[v], v))
    view = order[len(order) // 2]
    cam = cams[view]
    ball = rig + offs[view]
    lt = lights.copy()
    lt[:, :3] += offs[view]
    exact = C.binned_mask(cam, lt, WIDTH, HEIGHT, TILE)
    rb = by[(view, "binned")]
    rt = by[(view, "table_wide")]
    assert int(exact.sum()) == int(rb["kept_pairs"]) and int(exact.any(1).sum()) == int(rb["lit_tiles"])
    key = int(C.pose_key(cam[None, :], ball, radius, spec)[0])
    assert key == int(rt["key"]), (key, rt["key"])
    rel_lights = np.column_stack([lights[:, :3] - rig, lights[:, 3]])
    tab = table_lists_of_cell(spec, rel_lights, key, int(lay["samples_per_axis"]), radius, float(lay["abs_eps"]),
                              float(lay["margin_scale"]))
    assert int(tab.sum()) == int(rt["kept_pairs"]) and int(tab.any(1).sum()) == int(rt["lit_tiles"]), \
        (int(tab.sum()), rt["kept_pairs"], int(tab.any(1).sum()), rt["lit_tiles"])
    missed = int((exact & ~tab).sum())
    assert missed == int(rt["missed"]) == 0
    print(f"seed {seed} (worst, {ratios}); view {view} ratio {r[view]:.3f}; key {key}; exact {int(exact.sum())} pairs "
          f"{int(exact.any(1).sum())} tiles; table {int(tab.sum())} pairs {int(tab.any(1).sum())} tiles; missed {missed}")
    ph = {(int(p["view"]), p["arm"]): p for p in read_csv_rows(phases_csv)}
    f = C.pose_features(cam[None, :], ball, radius)
    ps, nb, na = int(spec["per_side"]), int(spec["bands"]), int(spec["angle_cells"])
    ib, k_ = key % na, key // na
    ia, k_ = k_ % na, k_ // na
    band, cube = k_ % nb, k_ // nb
    face, rem = cube // (ps * ps), cube % (ps * ps)
    fu, fv = rem // ps, rem % ps

    fig, over, PX, PW = strip_canvas(5, gap=0.009)
    titles(over, PX, ["1  The frame and its lights", "2  Usual: rebuild the lists", "3  Camera pose -> a cell",
                      "4  Copy the cell's lists", "5  Every cost counted"],
           [f"real mesh {MESH}, held-out view {view}", "binned build, every frame", "one stored key, no network",
            f"wide table, {stats['cells']:.0f} cells, {mib:.0f} MiB", f"this view, seed {seed}, per call"], fs=12.6)
    top, h_img = 0.52, 0.345
    # panel 1: the mesh from the view, the lights, the tile grid
    v_, f_ = W.load_obj(os.path.join(W.P95, "04_merge", f"{MESH}.obj"))
    vw = W.View(v_, f_, cam[:3], cam[3:6], fovy=float(cam[6]))
    lit_t = np.flatnonzero((tab | exact).any(1))
    rr0, cc0 = np.divmod(lit_t, 16)
    lo_t = max(0, min(rr0.min(), cc0.min()) - 1)
    hi_t = min(16, max(rr0.max(), cc0.max()) + 2)
    nt = hi_t - lo_t
    cx0, cy1 = -1 + lo_t / 8, 1 - lo_t / 8        # crop: tiles lo_t .. hi_t - 1 in both directions (square)
    CROP = (cx0, cx0 + nt / 8, cy1 - nt / 8, cy1)
    vw.ext = CROP
    tid = vw.render(np.ones(len(f_), bool), px=560)
    img = W.compose(tid, np.tile(rgb("#CBD5E1"), (len(f_), 1)), vw.light)
    a1 = fig.add_axes([PX[0] + 0.008, top, PW - 0.016, h_img])
    a1.imshow(img, extent=CROP, interpolation="lanczos", zorder=1)
    xy, z = W.project(lt[:, :3], cam[:3], vw.basis, float(cam[6]))
    s = 1.0 / np.tan(np.radians(float(cam[6])) / 2)
    lit_lights = exact.any(0)
    for i in np.flatnonzero(z > 0):
        rr = lt[i, 3] * s / z[i]
        a1.add_patch(Circle(xy[i], rr, fc=(1.0, 0.88, 0.28, 0.35) if lit_lights[i] else "none", ec="#A16207", lw=0.6,
                            zorder=5))
    tile_grid(a1)
    a1.set_xlim(CROP[0], CROP[1])
    a1.set_ylim(CROP[2], CROP[3])
    a1.set_aspect("equal")
    a1.set_xticks([])
    a1.set_yticks([])
    n_on = int(lit_lights.sum())
    panel_text(over, PX[0], 0.497, ["1024 x 1024 pixels = 16 x 16 tiles",
                                    f"of 64 pixels (shown: the centre {nt} x {nt};",
                                    "the rest hold no light); 128 lights.",
                                    f"{n_on} lights reach a tile on this view;",
                                    "each tile needs its own light list."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc="#FDE047", ec="#A16207"), Rectangle((0, 0), 1, 1, fc="none", ec="#A16207"),
                      Line2D([], [], color="#475569", lw=0.8)],
               ["light reaching a tile (its sphere)", "light reaching no tile", "tile borders"], PX[0] + 0.004, W.LEG_Y)
    # panel 2: the exact lists
    a2 = fig.add_axes([PX[1] + 0.008, top, PW - 0.016, h_img])
    cnt_e = exact.sum(1)
    cnt_t = tab.sum(1)
    vmax = max(cnt_t.max(), 1)
    a2.imshow(img, extent=CROP, interpolation="lanczos", alpha=0.35, zorder=1)
    heat(a2, cnt_e, vmax, alpha=0.92)
    tile_grid(a2)
    for t in np.flatnonzero(cnt_e):
        rr_, cc_ = divmod(t, 16)
        a2.text(-1 + (cc_ + 0.5) / 8, 1 - (rr_ + 0.5) / 8, str(cnt_e[t]), ha="center", va="center", fontsize=9,
                color="white" if cnt_e[t] > vmax * 0.45 else DARK, zorder=6)
    a2.set_xlim(CROP[0], CROP[1])
    a2.set_ylim(CROP[2], CROP[3])
    a2.set_xticks([])
    a2.set_yticks([])
    pb = ph[(view, "binned")]
    panel_text(over, PX[1], 0.497, [f"128 lights x (17 + 17) boundary",
                                    "planes -> a light set per column",
                                    "and per row; tile = column AND row.",
                                    f"Exact: {int(exact.sum())} pairs in {int(exact.any(1).sum())} tiles.",
                                    f"Build + loop {float(pb['build_ns']) / 1000:.2f} us, every frame."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=c, ec="none") for c in ("#FDBA74", "#EA580C", "#7C2D12")],
               ["few lights in the tile", "more", f"most (up to {vmax})"], PX[1] + 0.004, W.LEG_Y)
    over.text(PX[1] + 0.008, W.LEG_Y - 0.085, "numbers: lights per tile", fontsize=9, color=SLATE, va="top")
    # panel 3: the key
    gx = PX[2] + 0.012
    ax_c = fig.add_axes([gx, 0.655, 0.075, 0.075 * 16 / 7])
    for k in range(ps + 1):
        ax_c.plot([k, k], [0, ps], color=GREY, lw=0.4)
        ax_c.plot([0, ps], [k, k], color=GREY, lw=0.4)
    ax_c.add_patch(Rectangle((fv, ps - 1 - fu), 1, 1, fc=ORANGE, ec=RUST, lw=1.0))
    axis = face // 2
    a1_, a2_ = (axis + 1) % 3, (axis + 2) % 3
    u = f["u"][0]
    ax_c.plot([(u[a2_] / abs(u[axis]) + 1) * ps / 2], [ps - (u[a1_] / abs(u[axis]) + 1) * ps / 2], "o", ms=5,
              mfc="#FDE047", mec=DARK)
    ax_c.set_xlim(0, ps)
    ax_c.set_ylim(0, ps)
    ax_c.set_aspect("equal")
    ax_c.axis("off")
    ax_c.set_title(f"direction: face {face}\n12 x 12 cells", fontsize=9, color=SLATE, pad=2)
    ax_a = fig.add_axes([gx + 0.098, 0.655, 0.075, 0.075 * 16 / 7])
    for k in range(na + 1):
        ax_a.plot([k, k], [0, na], color=GREY, lw=0.5)
        ax_a.plot([0, na], [k, k], color=GREY, lw=0.5)
    ax_a.add_patch(Rectangle((ib, na - 1 - ia), 1, 1, fc=ORANGE, ec=RUST, lw=1.0))
    am = float(spec["amax"])
    ax_a.plot([(f["b"][0] + am) / (2 * am) * na], [na - (f["a"][0] + am) / (2 * am) * na], "o", ms=5, mfc="#FDE047",
              mec=DARK)
    ax_a.set_xlim(0, na)
    ax_a.set_ylim(0, na)
    ax_a.set_aspect("equal")
    ax_a.axis("off")
    ax_a.set_title("view axis shift\n6 x 6 cells", fontsize=9, color=SLATE, pad=2)
    ax_b = fig.add_axes([gx + 0.004, 0.560, PW - 0.032, 0.035])
    lo, hi = float(spec["lo"]), float(spec["hi"])
    for k in range(nb):
        ax_b.add_patch(Rectangle((k, 0), 1, 1, fc=ORANGE if k == band else "#F1F5F9", ec=GREY, lw=0.6))
    ax_b.plot([(f["logr"][0] - lo) / (hi - lo) * nb], [0.5], "o", ms=6, mfc="#FDE047", mec=DARK)
    ax_b.set_xlim(0, nb)
    ax_b.set_ylim(0, 1)
    ax_b.axis("off")
    ax_b.set_title(f"distance: 6 bands, {math.exp(lo):.1f} to {math.exp(hi):.1f} R (log)", fontsize=9, color=SLATE, pad=2)
    dist_R = float(np.exp(f["logr"][0]))
    panel_text(over, PX[2], 0.497, [f"Camera at {dist_R:.1f} R from the light ball,",
                                    f"face {face} cell ({fu}, {fv}), band {band},",
                                    f"shift ({ia}, {ib}) -> key {key:,}.",
                                    f"Lookup {float(ph[(view, 'table_wide')]['lookup_ns']):.0f} ns; the table serves",
                                    "98.5 % of the T100k held-out views."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=ORANGE, ec=RUST),
                      Line2D([], [], marker="o", ls="", mfc="#FDE047", mec=DARK, ms=7)],
               ["the view's cell", "the view's value"], PX[2] + 0.004, W.LEG_Y)
    # panel 4: the cell's stored lists
    a4 = fig.add_axes([PX[3] + 0.008, top, PW - 0.016, h_img])
    a4.imshow(img, extent=CROP, interpolation="lanczos", alpha=0.35, zorder=1)
    heat(a4, cnt_t, vmax, alpha=0.92)
    tile_grid(a4)
    for t in np.flatnonzero(cnt_e):
        rr_, cc_ = divmod(t, 16)
        a4.add_patch(Rectangle((-1 + cc_ / 8, 1 - (rr_ + 1) / 8), 1 / 8, 1 / 8, fill=False, ec=BLUE, lw=1.6, zorder=6))
    for t in np.flatnonzero(cnt_t):
        rr_, cc_ = divmod(t, 16)
        a4.text(-1 + (cc_ + 0.5) / 8, 1 - (rr_ + 0.5) / 8, str(cnt_t[t]), ha="center", va="center", fontsize=9,
                color="white" if cnt_t[t] > vmax * 0.45 else DARK, zorder=7)
    a4.set_xlim(CROP[0], CROP[1])
    a4.set_ylim(CROP[2], CROP[3])
    a4.set_xticks([])
    a4.set_yticks([])
    pt = ph[(view, "table_wide")]
    panel_text(over, PX[3], 0.497, [f"Copied: {int(tab.sum())} pairs in {int(tab.any(1).sum())} tiles,",
                                    f"{int(tab.sum()) / int(exact.sum()):.1f} times the exact {int(exact.sum())}; missed: {missed}.",
                                    "Safe for every pose of the cell,",
                                    "so the lists are longer (the gate",
                                    "marks the pass unearned)."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc="#EA580C", ec="none"), Rectangle((0, 0), 1, 1, fc="none", ec=BLUE, lw=1.4)],
               ["lights per tile (stored list)", "tile with an exact light"], PX[3] + 0.004, W.LEG_Y)
    # panel 5: per-call cost split of this view
    a5 = fig.add_axes([PX[4] + 0.060, 0.575, PW - 0.070, 0.285])
    arms = [("plain", "no lists\n(plain)"), ("binned", "rebuild\n(binned)"), ("table_wide", "table"),
            ("oracle", "exact copy\n(best case)")]
    parts = [("lookup_ns", "lookup", BLUE), ("build_ns", "lists + light loop", ORANGE), ("upload_ns", "upload", DARK)]
    ys = np.arange(len(arms))[::-1]
    for y, (arm, _) in zip(ys, arms):
        x = 0.0
        for k, _, c in parts:
            w = float(ph[(view, arm)][k]) / 1000
            a5.barh(y, w, left=x, color=c, height=0.62, edgecolor="white", lw=0.5)
            x += w
        a5.text(x + 0.2, y, f"{float(by[(view, arm)]['median_ns']) / 1000:.2f}", va="center", fontsize=9.5,
                color=RUST if arm == "table_wide" else DARK, fontweight="bold" if arm == "table_wide" else "normal")
    a5.set_yticks(ys)
    a5.set_yticklabels([n for _, n in arms], fontsize=9.5)
    a5.set_xlim(0, 16.5)
    a5.set_xlabel("us per call (profiled split)", fontsize=9, color=SLATE)
    a5.tick_params(axis="x", labelsize=9, colors=SLATE)
    plt.setp(a5.spines.values(), color=GREY)
    a5.spines["top"].set_visible(False)
    a5.spines["right"].set_visible(False)
    panel_text(over, PX[4], 0.497, ["Numbers: timed median per call.",
                                    f"Table {float(rt['median_ns']) / 1000:.2f} us against",
                                    f"{float(rb['median_ns']) / 1000:.2f} us for the rebuild: the copy",
                                    "and the longer light loop cost",
                                    "less than the build."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=c) for _, _, c in parts], [n for _, n, _ in parts], PX[4] + 0.004,
               W.LEG_Y)
    over.text(0.006, 0.246, "\n".join(textwrap.wrap(
        f"Per frame: one key and one copy of the cell's lists (a miss runs the binned build), then the per-tile light loop "
        f"and the upload, all timed. On {MESH} (seed {seed}, mean of {V} views) the table takes 1.67 us per call against "
        f"2.97 us for the rebuild. Recorded (full run 2026-11-19, 9 meshes, worst of 3 seeds): 42 to 44 % faster than "
        f"rebuilding the light lists (43.8 / 42.5 / 42.0 % at T100k / T250k / T500k), no light missed; the stored lists "
        f"hold 4.6 to 4.8 times the exact pairs (359 to 379 % more), so the gate marks the pass unearned.", 190)),
        fontsize=10, color=DARK, va="top", linespacing=1.3)
    source_block(over, 0.165, (
        f"Source (paths under playground/_output/): mesh 95_occlusion_mesh_size_tiers/full/04_merge/{MESH}.obj; lights "
        f"{relo(lights_path)}, view {view} of {relo(cams_path)} and {relo(offs_path)}; table spec and region radius "
        f"164_tiled_lights_wide_pose_table/full/state.json; pairs, tiles, key, path and timed medians {relo(lights_csv)}; "
        f"phase split {relo(phases_csv)}; mean per-call times and result 164_tiled_lights_wide_pose_table/full/08_summary/"
        f"gate_summary.md and winning_ideas/164_tiled_lights_wide_pose_table/GRADUATION.md. Exact lists re-made with idea "
        f"164's binned_mask and checked against the run ({int(exact.sum())} pairs, {int(exact.any(1).sum())} tiles); the key "
        f"re-made with its pose_key (equal to the run's); the cell's stored lists re-made with idea 164's numpy mirror of "
        f"the fill (tests/test_wide.py), equal to the run's counts ({int(tab.sum())} pairs, {int(tab.any(1).sum())} tiles), "
        f"because the 413 MiB table file was not kept. Mesh {MESH} is the T100k tier's median mesh (ratio 0.5620); seed "
        f"{seed} its worst; view {view} the median per-view time ratio among the {len(hit)} served views. "
        f"Panels 1, 2 and 4 show the centre {nt} x {nt} tiles of the 16 x 16 grid (every lit tile inside). Light spheres "
        f"drawn with a projected radius (approximate at the screen edge); the profiled split (16 repeats) differs slightly "
        f"from the timed medians."))
    fig.savefig(out, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    main()
