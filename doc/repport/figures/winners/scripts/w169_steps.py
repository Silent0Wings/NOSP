"""Steps figure for winner 169 (scene shadow tables, one fixed sun): one row of 5 panels on idea 166's real scene S10,
the real sun of the gate's worst seed at S10 and the real stored sun tables of every mesh.

  (1) the scene and the sun: every object is a caster; the sun's orthographic frustum covers the whole scene box, so
      the tuned check (winner 162's kernel, per group) keeps every group here and only costs time;
  (2) each object turns the sun direction into its own frame and finds its octahedral cell (16 x 16);
  (3) the cell's stored row of that object's mesh: the groups that can own a shadow texel for sun directions in and
      around the cell;
  (4) the shadow pass from the sun: the listed groups drawn (the map), and what was skipped (the dropped groups alone);
  (5) the cost of the pass on this run, the three scene sizes, and the recorded result.

Data (read, never written):
  scene   playground/_output/169_scene_shadow_tables/full/01_source/S10.scene.txt (equal to idea 168's), mesh table
          playground/169_scene_shadow_tables/configs/meshes_sun_tables.txt (rig centre, unit, sun table per mesh)
  tables  playground/_output/169_scene_shadow_tables/tables/<mesh>.sun.bin (X169SUN1: 256 cells x groups)
  sun     playground/169_scene_shadow_tables/configs/scene_shadow_tables.json (sun_seed_dirs; AZ from +z towards +x,
          EL above the x-z plane)
  run     playground/_output/169_scene_shadow_tables/full/05_timing/runs/S10_fixed_mix_1_seed<S>.stats.csv and .csv,
          06_score/scores.json, 07_summary/gate_summary.md; winning_ideas/169_scene_shadow_tables/GRADUATION.md
  meshes  as w168_steps.py (idea 95's OBJ files, idea 109's group maps checked against idea 95's groups.csv)
Writes doc/repport/figures/winners/w169_steps.png.
"""
import csv
import json
import os
import sys
import textwrap

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w146_steps as W  # noqa: E402
import w168_steps as S  # noqa: E402
from w146_steps import (plt, Rectangle, Line2D, ORANGE, RUST, SLATE, GREY, DARK, GREEN, KEPT,  # noqa: E402
                        rgb, relo, add_legend, panel_text, titles, strip_canvas, source_block)

REPO = W.REPO
P169 = os.path.join(REPO, "playground", "_output", "169_scene_shadow_tables", "full")
CFG = os.path.join(REPO, "playground", "169_scene_shadow_tables", "configs")


def sun_dir(az, el):
    a, e = np.radians(az), np.radians(el)
    return np.array([np.cos(e) * np.sin(a), np.sin(e), np.cos(e) * np.cos(a)])


def octa_uv(d):
    d = np.asarray(d, np.float64)
    inv = 1.0 / np.abs(d).sum()
    px, py = d[0] * inv, d[1] * inv
    if d[2] < 0:
        px, py = (1 - abs(py)) * (1 if px >= 0 else -1), (1 - abs(px)) * (1 if py >= 0 else -1)
    return px, py


def octa_cell(d, n=16):
    px, py = octa_uv(d)
    iu = int(np.clip(np.floor((px * 0.5 + 0.5) * n), 0, n - 1))
    iv = int(np.clip(np.floor((py * 0.5 + 0.5) * n), 0, n - 1))
    return iv * n + iu, iu, iv


def read_sun(path):
    raw = np.fromfile(path, np.uint8)
    assert bytes(raw[:8]) == b"X169SUN1"
    cells, groups, sub, margin = raw[8:24].view(np.int32)
    return raw[24:24 + cells * groups].reshape(cells, groups).astype(bool), int(sub), int(margin)


def stats_csv(path):
    head = {}
    rows = []
    for ln in open(path, encoding="utf-8"):
        if ln.startswith("#"):
            if "=" in ln:
                k, v = ln[1:].strip().split("=", 1)
                head[k.strip()] = v.strip()
            continue
        rows.append(ln)
    return head, {r["arm"]: r for r in csv.DictReader(rows) if r.get("arm")}


def main():
    out = os.path.normpath(os.path.join(HERE, "..", "w169_steps.png"))
    SIZE = "S10"
    scores = json.load(open(os.path.join(P169, "06_score", "scores.json")))
    per = scores["cells"][SIZE]["shadow_all"]["per_seed"]
    seed = max(per, key=lambda s: per[s]["median"])          # the gate's worst sun at S10
    cfg = json.load(open(os.path.join(CFG, "scene_shadow_tables.json")))
    az, el = (float(x) for x in cfg["sun_seed_dirs"][seed].split(","))
    sun = sun_dir(az, el)
    sc = S.Scene(P169, SIZE, "mix_1", os.path.join(CFG, "meshes_sun_tables.txt"))
    stats_path = os.path.join(P169, "05_timing", "runs", f"{SIZE}_fixed_mix_1_seed{seed}.stats.csv")
    time_path = os.path.join(P169, "05_timing", "runs", f"{SIZE}_fixed_mix_1_seed{seed}.csv")
    head, st = stats_csv(stats_path)
    assert abs(float(head["sun_az_deg"]) - az) < 1e-3 and abs(float(head["sun_el_deg"]) - el) < 1e-3
    tables = {}
    info = []
    for i, o in enumerate(sc.objects):
        sp = sc.spec[o["mesh"]]
        if o["mesh"] not in tables:
            tables[o["mesh"]] = read_sun(os.path.join(REPO, sp["table"]))
        tab, sub, margin = tables[o["mesh"]]
        d = np.linalg.solve(o["M"][:3, :3], sun)
        d /= np.linalg.norm(d)
        cell, iu, iv = octa_cell(d)
        m = sc.mesh(o["mesh"])
        row = tab[cell]
        assert len(row) == m.G
        info.append({"i": i, "mesh": m.name, "d": d, "cell": cell, "iu": iu, "iv": iv, "row": row, "G": m.G,
                     "kept": int(row.sum()), "tri_kept": int(np.bincount(m.group_of, minlength=m.G)[row].sum()),
                     "tri": len(m.f)})
    g_all = sum(r["G"] for r in info)
    g_kept = sum(r["kept"] for r in info)
    t_kept = sum(r["tri_kept"] for r in info)
    t_all = sum(r["tri"] for r in info)
    assert g_kept == int(float(st["t_sun"]["groups_drawn_per_frame"])), (g_kept, st["t_sun"])
    assert abs(t_kept - float(st["t_sun"]["triangles_drawn_per_frame"])) <= 0.5e-5 * t_kept + 10, (t_kept, st["t_sun"])
    print(f"seed {seed} sun {az},{el}: groups {g_kept}/{g_all}, triangles {t_kept:,}/{t_all:,} (run: "
          f"{st['t_sun']['groups_drawn_per_frame']}, {st['t_sun']['triangles_drawn_per_frame']})")
    # timed medians of the pass on this run
    trs = [r for r in csv.DictReader(ln for ln in open(time_path) if not ln.startswith("#")) if r["phase"] == "timed"]
    med = {}
    for arm in ("shadow_all", "grp_frustum_tuned", "t_sun"):
        rr = [r for r in trs if r["arm"] == arm]
        med[arm] = {k: float(np.median([float(r[k]) for r in rr])) / 1000 for k in
                    ("gpu_ns_per_frame", "submit_ns_per_frame", "decide_ns_per_frame", "frame_ns")}
    print(med)

    fig, over, PX, PW = strip_canvas(5, gap=0.009)
    titles(over, PX, ["1  Scene under one sun", "2  Sun in each frame", "3  Each object's row",
                      "4  Shadow pass", "5  The pass cost"],
           [f"real scene {SIZE}, sun {az:.1f} / {el:.1f} deg", "16 x 16 octahedral cells",
            "stored sun table of its mesh", "orthographic, from the sun", f"{SIZE}, sun of seed {seed}, per frame"],
           fs=12.6)
    top, h_img = 0.52, 0.345
    # panel 1: plan view with the sun direction
    a1 = fig.add_axes([PX[0] + 0.006, top, PW - 0.012, h_img])
    S.plan_view(a1, sc, np.ones(len(sc.objects), bool), 0, labels=lambda i: str(i), step=2, fov=None)
    lo = np.min([o["lo"] for o in sc.objects], 0)
    hi = np.max([o["hi"] for o in sc.objects], 0)
    c = (lo + hi) / 2
    h2 = np.array([sun[0], sun[2]]) / max(np.hypot(sun[0], sun[2]), 1e-9)
    L = (hi - lo)[[0, 2]].max() * 0.42
    a1.annotate("", xy=(c[0] - h2[0] * L * 0.15, c[2] - h2[1] * L * 0.15), xytext=(c[0] + h2[0] * L, c[2] + h2[1] * L),
                arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=2.2, mutation_scale=16), zorder=8)
    a1.plot([c[0] + h2[0] * L], [c[2] + h2[1] * L], marker="o", ms=13, mfc="#FDE047", mec=DARK, zorder=9)
    a1.add_patch(Rectangle((lo[0], lo[2]), hi[0] - lo[0], hi[2] - lo[2], fill=False, ec=ORANGE, lw=1.0, ls="--"))
    panel_text(over, PX[0], 0.497, [f"{len(sc.objects)} objects, {t_all:,} triangles,",
                                    f"{g_all:,} groups. The sun's frustum",
                                    "covers the scene box: the tuned",
                                    "check keeps every group and",
                                    "only adds time (1.26 x draw-everything)."])
    add_legend(over, [Line2D([], [], marker="s", ls="", color=GREEN, ms=7, alpha=0.6),
                      Line2D([], [], marker="o", ls="", mfc="#FDE047", mec=DARK, ms=9),
                      Line2D([], [], color=ORANGE, lw=1.0, ls="--")],
               ["object (vertices, from above)", "sun (azimuth; light falls along arrow)", "scene box the map covers"],
               PX[0] + 0.004, W.LEG_Y)
    # panel 2: the octahedral grid with each object's sun direction
    a2 = fig.add_axes([PX[1] + 0.012, top, PW - 0.024, h_img])
    n = 16
    a2.add_patch(Rectangle((-1, -1), 2, 2, fc="#F8FAFC", ec=SLATE, lw=1.0))
    from matplotlib.patches import Polygon
    a2.add_patch(Polygon([(0, 1), (1, 0), (0, -1), (-1, 0)], closed=True, fc="#EEF2F7", ec=GREY, lw=1.0, ls="--"))
    for k in range(1, n):
        x = -1 + 2 * k / n
        a2.plot([x, x], [-1, 1], color=GREY, lw=0.4)
        a2.plot([-1, 1], [x, x], color=GREY, lw=0.4)
    for r in info:
        x0, y0 = -1 + 2 * r["iu"] / n, -1 + 2 * r["iv"] / n
        a2.add_patch(Rectangle((x0, y0), 2 / n, 2 / n, fc=ORANGE, ec=RUST, lw=0.8, alpha=0.75, zorder=4))
        px, py = octa_uv(r["d"])
        a2.plot([px], [py], "o", ms=5, mfc="#FDE047", mec=DARK, zorder=5)
    bycell = {}
    for r in info:
        bycell.setdefault(r["cell"], []).append(r)
    for cell, rs_ in bycell.items():
        x0, y0 = -1 + 2 * rs_[0]["iu"] / n, -1 + 2 * rs_[0]["iv"] / n
        a2.text(x0 + 2 / n + 0.01, y0 + 1 / n, ", ".join(str(r["i"]) for r in rs_), fontsize=9, fontweight="bold",
                color=DARK, va="center", zorder=6, bbox=dict(fc="white", ec="none", alpha=0.8, pad=0.5))
    ius = [r["iu"] for r in info]
    ivs = [r["iv"] for r in info]
    span = max(max(ius) - min(ius), max(ivs) - min(ivs)) + 6
    cu, cv = (max(ius) + min(ius)) / 2 + 1, (max(ivs) + min(ivs)) / 2 + 0.5
    u0 = np.clip(cu - span / 2, 0, n - span) if span < n else 0
    v0 = np.clip(cv - span / 2, 0, n - span) if span < n else 0
    span = min(span, n)
    a2.set_xlim(-1 + 2 * u0 / n, -1 + 2 * (u0 + span) / n)
    a2.set_ylim(-1 + 2 * v0 / n, -1 + 2 * (v0 + span) / n)
    a2.set_title(f"shown: {span:.0f} x {span:.0f} of the 16 x 16 cells", fontsize=9, color=SLATE, pad=2)
    a2.set_aspect("equal")
    a2.axis("off")
    ncell = len({r["cell"] for r in info})
    panel_text(over, PX[1], 0.497, ["Objects are turned, so one sun",
                                    "hits each from its own direction:",
                                    f"{len(info)} objects -> {ncell} different cells.",
                                    "The sun is fixed: the cell is found",
                                    "once, and stays (a stored list)."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=ORANGE, ec=RUST, alpha=0.75),
                      Line2D([], [], marker="o", ls="", mfc="#FDE047", mec=DARK, ms=7),
                      Line2D([], [], color=GREY, ls="--")],
               ["a cell, with its objects' numbers", "sun direction in an object frame", "diamond: sun above (z > 0)"],
               PX[1] + 0.004, W.LEG_Y)
    # panel 3: rows
    y = 0.872
    hstep = 0.345 / len(info)
    for r in info:
        over.text(PX[2] + 0.008, y, f"{r['i']} {r['mesh']}, cell {r['cell']}", fontsize=9, color=DARK, va="top")
        ax = fig.add_axes([PX[2] + PW * 0.53, y - hstep * 0.62, PW * 0.30, hstep * 0.5])
        ax.imshow(np.where(r["row"][None, :, None], rgb(GREEN), rgb("#D1D5DB")), aspect="auto", interpolation="nearest")
        ax.axis("off")
        over.text(PX[2] + PW * 0.845, y - hstep * 0.37, f"{100 * r['kept'] / r['G']:.0f} %", fontsize=9, color=RUST,
                  va="center")
        y -= hstep
    panel_text(over, PX[2], 0.497, ["Row = groups that own a texel when",
                                    f"the mesh is drawn alone, for {sub} x {sub}",
                                    f"sun directions in the cell and its",
                                    f"neighbours ({margin} cell margin).",
                                    f"Listed: {g_kept:,} of {g_all:,} groups."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=GREEN), Rectangle((0, 0), 1, 1, fc="#D1D5DB")],
               ["listed: drawn into the map", "not listed: skipped"], PX[2] + 0.004, W.LEG_Y)
    over.text(PX[2] + 0.008, W.LEG_Y - 0.06, "strip: one column per group; % listed", fontsize=9, color=SLATE, va="top")
    # panel 4: the shadow map from the sun: listed groups, then the skipped groups alone
    ctr = (lo + hi) / 2
    rad = np.linalg.norm(hi - lo) / 2
    eye = ctr + sun * (2 * rad + 1)
    bas = W.basis_of(eye, ctr, ref=np.array([0.0, 1.0, 0.0]))

    def render(keep_listed):
        xs, zs, cols, nrms = [], [], [], []
        for r in info:
            P, m = sc.world(r["i"])
            T = P[m.f]
            nrm = W.tri_normals(T)
            sel = (nrm @ sun > 0) & (r["row"][m.group_of] == keep_listed)
            xy, z = W.project(T[sel].reshape(-1, 3), eye, bas, None)
            xs.append(xy.reshape(-1, 3, 2))
            zs.append(z.reshape(-1, 3).mean(1))
            nrms.append(nrm[sel])
        xy = np.concatenate(xs)
        z = np.concatenate(zs)
        nr = np.concatenate(nrms)
        return xy, z, nr
    xy1, z1, n1 = render(True)
    xy0, z0, n0 = render(False)
    allp = np.concatenate([xy1.reshape(-1, 2), xy0.reshape(-1, 2)])
    lo2, hi2 = allp.min(0), allp.max(0)
    cc, hh = (lo2 + hi2) / 2, (hi2 - lo2).max() / 2 * 1.03
    ext = (cc[0] - hh, cc[0] + hh, cc[1] - hh, cc[1] + hh)
    lt = sun
    imgs = []
    for xy, z, nr, colr in ((xy1, z1, n1, KEPT), (xy0, z0, n0, "#475569")):
        tid = W.id_buffer(xy, z, np.arange(len(z)), ext, 900)
        img = np.ones(tid.shape + (3,))
        msk = tid >= 0
        shade = 0.45 + 0.55 * np.clip(nr @ (lt + bas[1] * 0.4) / np.linalg.norm(lt + bas[1] * 0.4), 0, 1)
        img[msk] = np.clip(rgb(colr) * shade[tid[msk], None], 0, 1)
        imgs.append((img, msk))
    # zoom: the 150 px square (of 900) with the most skipped-group pixels
    zw = 150
    sk = imgs[1][1]
    ii = np.pad(sk.astype(np.int64).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    win = ii[zw:, zw:] - ii[:-zw, zw:] - ii[zw:, :-zw] + ii[:-zw, :-zw]
    zy0, zx0 = np.unravel_index(int(np.argmax(win)), win.shape)
    zimg = np.ones(sk.shape + (3,))
    dm = imgs[0][1]
    zimg[dm] = 1 - 0.35 * (1 - imgs[0][0][dm])          # the drawn map, pale
    zimg[sk] = imgs[1][0][sk]                            # the skipped groups on top
    half = (PW - 0.020) / 2
    for k, (img, t) in enumerate(((imgs[0][0], "the map"),
                                  (zimg[zy0:zy0 + zw, zx0:zx0 + zw], "zoom: skipped"))):
        ax = fig.add_axes([PX[3] + 0.006 + k * (half + 0.008), 0.600, half, 0.250])
        ax.imshow(img, interpolation="lanczos")
        ax.set_xticks([])
        ax.set_yticks([])
        for sp_ in ax.spines.values():
            sp_.set_color(GREY)
        ax.set_title(t, fontsize=9.5, color=SLATE, pad=2)
        if k == 0:
            ax.add_patch(Rectangle((zx0, zy0), zw, zw, fill=False, ec=DARK, lw=1.0))
    over.text(PX[3] + PW / 2, 0.553, f"{g_kept:,} of {g_all:,} groups drawn\n{t_kept:,} triangles "
              f"({100 * t_kept / t_all:.0f} %)", ha="center", va="center", fontsize=11, fontweight="bold", color=RUST)
    panel_text(over, PX[3], 0.497, ["Skipped groups are those no sun",
                                    "direction of the cell reaches first.",
                                    "The run's check on this sun: 0",
                                    "wrongly dropped casters, 0 texels",
                                    "differing from the full map."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=KEPT, ec=GREEN), Rectangle((0, 0), 1, 1, fc="#475569")],
               ["drawn into the shadow map", "skipped (zoom: over the pale map)"], PX[3] + 0.004, W.LEG_Y)
    # panel 5: cost of the pass on this run
    a5 = fig.add_axes([PX[4] + 0.058, 0.575, PW - 0.068, 0.285])
    arms = [("shadow_all", "draw-\neverything"), ("grp_frustum_tuned", "tuned check"), ("t_sun", "table")]
    ys = np.arange(len(arms))[::-1]
    for yy, (arm, _) in zip(ys, arms):
        g = max(med[arm]["gpu_ns_per_frame"], med[arm]["submit_ns_per_frame"])
        dcs = med[arm]["decide_ns_per_frame"]
        a5.barh(yy, g, color="#94A3B8", height=0.62)
        a5.barh(yy, dcs, left=g, color=ORANGE, height=0.62)
        a5.text(g + dcs + 6, yy, f"{med[arm]['frame_ns']:.0f}", va="center", fontsize=9.5,
                color=RUST if arm == "t_sun" else DARK, fontweight="bold" if arm == "t_sun" else "normal")
    a5.set_yticks(ys)
    a5.set_yticklabels([nm for _, nm in arms], fontsize=9.5)
    a5.set_xlim(0, max(m["frame_ns"] for m in med.values()) * 1.25)
    a5.set_xlabel("us per shadow pass (median)", fontsize=9, color=SLATE)
    a5.tick_params(axis="x", labelsize=9, colors=SLATE)
    plt.setp(a5.spines.values(), color=GREY)
    a5.spines["top"].set_visible(False)
    a5.spines["right"].set_visible(False)
    rs = scores["cells"]
    panel_text(over, PX[4], 0.497, ["Worst sun per size, table / draw-",
                                    "everything: " + " / ".join(f"{rs[s]['shadow_all']['worst_median']:.2f}"
                                                               for s in ("S10", "S40", "S160")),
                                    "(S10 / S40 / S160); / tuned check:",
                                    " / ".join(f"{rs[s]['grp_frustum_tuned']['worst_median']:.2f}" for s in
                                               ("S10", "S40", "S160")) + ".",
                                    "Decision 0.47 to 4.81 us per pass."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc="#94A3B8"), Rectangle((0, 0), 1, 1, fc=ORANGE)],
               ["max(GPU, submit)", "host decision"], PX[4] + 0.004, W.LEG_Y)
    over.text(0.006, 0.246, "\n".join(textwrap.wrap(
        "Per shadow pass: each object's stored list for the fixed sun (looked up once), then one draw of the listed groups "
        "into the 4096 x 4096 depth map; every cost inside the timed pass. Recorded (full run 2026-11-20, worst of 3 suns per "
        "size): the shadow step 27 to 29 % faster than draw-everything (0.7148 / 0.7330 / 0.7339 at S10 / S40 / S160) and "
        "42 to 43 % faster than the tuned check (0.5667 / 0.5802 / 0.5801). Only one fixed sun is gated; moving suns (0.1 "
        "and 1.0 degree per frame) are reported and also beat both.", 190)),
        fontsize=10, color=DARK, va="top", linespacing=1.3)
    source_block(over, 0.165, (
        f"Source (paths under playground/_output/ unless noted): scene {relo(sc.scene_path)}; mesh table "
        f"playground/169_scene_shadow_tables/configs/meshes_sun_tables.txt; sun tables 169_scene_shadow_tables/tables/"
        f"<mesh>.sun.bin; sun {az} / {el} deg (seed {seed}, configs/scene_shadow_tables.json sun_seed_dirs); meshes "
        f"95_occlusion_mesh_size_tiers/full/04_merge/<mesh>.obj with groups 109_shadow_caster_culling/full/03_tree/<mesh>/"
        f"groups_group_of.bin (checked against 95's groups.csv); drawn groups and triangles checked against "
        f"{relo(stats_path)} ({g_kept} groups, equal); pass times {relo(time_path)} (15 timed rounds); ratios "
        f"169_scene_shadow_tables/full/06_score/scores.json and 07_summary/gate_summary.md; winning_ideas/"
        f"169_scene_shadow_tables/GRADUATION.md. Seed {seed} is the worst sun at S10 (the gate's). Object-frame sun and "
        f"cell re-made with the tool's rule (inverse of the object's rotation, 146's octahedral folding, 16 x 16). The "
        f"shadow map is drawn in matplotlib (orthographic from the sun over the scene box, faces towards the sun, every "
        f"triangle, shading for display only); the plan view shows every 2nd vertex; the sun arrow shows its azimuth only; the zoom is the 150 px square (of 900) with the most skipped-group pixels, the skipped groups drawn on top of the pale map to show where they are."))
    fig.savefig(out, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    main()
