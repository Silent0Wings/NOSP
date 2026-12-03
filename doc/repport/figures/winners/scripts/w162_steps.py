"""Steps figure for winner 162 (winner 146's shadow table timed against the TUNED check): one row of 5 panels on the real
mesh, the real held-out light pose, the real stored table and the groups and times of 162's own timed run.

  (1) the tuned check: every group's box against the light's frustum (structure-of-arrays, AVX2), the groups it keeps;
  (2) the light's position picks a table cell (distance bin x 16 x 16 octahedral direction cells);
  (3) that cell's stored row AND the light frustum (the same tuned test, on the listed groups only);
  (4) the shadow pass draws only those groups (the light's view and the same pass from the side);
  (5) what the repeat changed: the baseline is the tuned check, not idea 146's plain loop; the frame cost split of every
      arm on this mesh, and the recorded result of both runs.

Data (read, never written): as w146_steps.py (whose functions are used here), with the run folder
  playground/_output/162_shadow_caster_table_tuned_baseline/full/ (07_table, 08_draw/<mesh>/run_keep_*.bin, run_shadow.csv,
  10_summary/gate_summary.md) and winning_ideas/162_shadow_caster_table_tuned_baseline/GRADUATION.md.
Writes doc/repport/figures/winners/w162_steps.png.
"""
import os
import sys
import textwrap

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w146_steps as W  # noqa: E402
from w146_steps import (plt, Rectangle, Line2D, ORANGE, RUST, SLATE, GREY, DARK, GREEN, PEACH_G, GHOST, KEPT, BLUE,  # noqa: E402
                        rgb, relo, add_legend, panel_text, titles, strip_canvas, source_block)

P162 = os.path.join(W.REPO, "playground", "_output", "162_shadow_caster_table_tuned_baseline", "full")


def main():
    out = os.path.normpath(os.path.join(HERE, "..", "w162_steps.png"))
    core162 = W.load_by_path("idea162_core_fig", os.path.join(W.REPO, "playground", "162_shadow_caster_table_tuned_baseline",
                                                              "scripts", "shadow_table_core.py"))
    d = W.ShadowData(P162, P162, "frustum_tuned", core=core162)
    p = d.pose
    fr, tb = d.baseline, d.arm
    n_row, n_fr, n_dr = int(d.row.sum()), int(d.frustum.sum()), int(d.drawn.sum())
    row_out = int((d.row & ~d.frustum).sum())
    fr_only = int((d.frustum & ~d.row).sum())
    tri_dr, tri_fr = int(d.at(tb, "kept_triangles")), int(d.at(fr, "kept_triangles"))
    assert tri_dr == int(d.tri_per_group[d.drawn].sum()) and n_dr == int(d.at(tb, "casters"))
    assert n_fr == int(d.at(fr, "casters")) == int(d.at("frustum", "casters"))
    print(f"seed {d.seed} (worst, {d.seed_ratio}); pose {p} ratio {d.pose_ratio:.3f}; cell {d.cell}; row {n_row}, "
          f"frustum {n_fr}, drawn {n_dr}, holes {d.holes} of {d.vis_n}")
    for a in ("full", "frustum", "frustum_tuned", tb):
        print(a, {k: round(v, 2) for k, v in d.mean_us[a].items()})

    fig, over, PX, PW = strip_canvas(5, gap=0.009)
    titles(over, PX, ["1  Tuned check: all boxes", "2  Light picks a cell", "3  Row AND frustum", "4  Draw only those",
                      "5  The gain held"],
           [f"real mesh {d.mesh}, held-out light pose {p}", f"{len(d.table['poses'])} cells: 2 distance bins x 16 x 16",
            f"stored table, seed {d.seed}", "one depth-only multi-draw", "same table, a stronger baseline"], fs=12.6)
    top, h_img = 0.52, 0.345
    # panel 1
    obs_eye = W.side_eye(d)
    pts = W.frustum_corner_points(d.eye, d.rig, d.fovy, np.linalg.norm(d.rig - d.eye) + 0.6 * d.R)
    view = W.View(d.v, d.f, obs_eye, d.rig, fovy=35, extra_points=pts, pad=1.04)
    grp = np.where(d.frustum[:, None], rgb(PEACH_G), rgb(GHOST))
    W.panel_observer(fig, over, [PX[0] + 0.006, top, PW - 0.012, h_img], d, view, grp)
    panel_text(over, PX[0], 0.497, [f"All {d.G} boxes vs the frustum,",
                                    "8 boxes per AVX2 step, stored",
                                    "as arrays per axis (no network).",
                                    f"{n_fr} pass; decision {d.at(fr, 'pick_ns_median') / 1000:.1f} us",
                                    f"(the plain loop: {d.at('frustum', 'pick_ns_median') / 1000:.1f} us)."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=PEACH_G, ec=DARK, lw=0.6), Rectangle((0, 0), 1, 1, fc=GHOST, ec=DARK, lw=0.6),
                      Line2D([], [], color=ORANGE, lw=1.4),
                      Line2D([], [], marker="o", ls="", mfc="#FDE047", mec=DARK, ms=8)],
               ["box meets the frustum", "outside: skipped", "light frustum (30 deg)", "the light"],
               PX[0] + 0.004, W.LEG_Y)
    # panel 2
    W.panel_cell(fig, [PX[1] + 0.018, top, PW - 0.036, h_img], d)
    panel_text(over, PX[1], 0.497, [f"Distance {d.dist_R:.2f} R -> bin {d.shell_bin}.",
                                    f"Direction -> column {d.iu}, row {d.iv}:",
                                    f"table cell {d.cell}.",
                                    f"{d.cell_poses} of 8192 training light",
                                    "poses fell in it. One index."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=ORANGE, ec=RUST), Line2D([], [], marker=".", ls="", color=SLATE, ms=5),
                      Line2D([], [], marker="o", ls="", color=BLUE, ms=5),
                      Line2D([], [], marker="o", ls="", mfc="#FDE047", mec=DARK, ms=8)],
               ["the light's cell", "training light poses", "held-out poses", "this held-out light"], PX[1] + 0.004, W.LEG_Y)
    # panel 3
    W.panel_row(fig, over, [PX[2] + 0.034, 0.775, PW - 0.042, 0.085], [PX[2] + 0.008, 0.515, PW - 0.016, 0.215], d, cols=44)
    over.annotate("", xy=(PX[2] + 0.024, 0.732), xytext=(PX[2] + 0.024, 0.775 + 0.085 * (1 - d.cell / len(d.table["poses"]))),
                  arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=1.3, mutation_scale=10))
    panel_text(over, PX[2], 0.497, [f"Row: {n_row} groups that owned a",
                                    f"shadow texel from the cell's {d.cell_poses}",
                                    "poses; the tuned test runs on",
                                    f"them only: {n_dr} kept, {row_out} fail.",
                                    f"{fr_only} of the check's groups dropped."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=GREEN), Rectangle((0, 0), 1, 1, fc="#A7D8B5"),
                      Rectangle((0, 0), 1, 1, fc=PEACH_G), Rectangle((0, 0), 1, 1, fc="#E5E7EB")],
               [f"row and frustum: drawn ({n_dr})", f"row, outside frustum ({row_out})",
                f"frustum only: dropped ({fr_only})", f"neither ({d.G - n_row - fr_only})"], PX[2] + 0.004, W.LEG_Y)
    # panel 4
    half = (PW - 0.022) / 2
    sv = W.View(d.v, d.f, obs_eye, d.rig, fovy=35, pad=1.04)
    a, b = W.panel_draw(fig, over, [PX[3] + 0.006, 0.600, half + 0.004, 0.250],
                        [PX[3] + 0.012 + half, 0.600, half + 0.004, 0.250], d, sv)
    a.set_title("light's view", fontsize=9.5, color=SLATE, pad=2)
    b.set_title("from the side", fontsize=9.5, color=SLATE, pad=2)
    over.text(PX[3] + PW / 2, 0.553, f"{n_dr} of {d.G} groups drawn\n{tri_dr:,} triangles ({100 * tri_dr / len(d.f):.0f} %)",
              ha="center", va="center", fontsize=11, fontweight="bold", color=RUST)
    panel_text(over, PX[3], 0.497, [f"The tuned check draws {tri_fr:,}.",
                                    f"Holes here: {d.holes} of {d.vis_n} light-",
                                    "visible groups dropped.",
                                    f"This pose: {d.at(tb, 'frame') / 1000:.1f} us per frame",
                                    f"against {d.at(fr, 'frame') / 1000:.1f} us for the check."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=KEPT, ec=GREEN), Rectangle((0, 0), 1, 1, fc=PEACH_G, ec=GREY),
                      Rectangle((0, 0), 1, 1, fc=GHOST, ec=GREY),
                      Line2D([], [], marker="o", ls="", mfc="#FDE047", mec=DARK, ms=8)],
               ["drawn into the shadow map", "in frustum, not in row", "outside frustum (ghost)", "the light"],
               PX[3] + 0.004, W.LEG_Y)
    # panel 5: frame cost split per arm on this mesh (mean over the held-out poses), and the two recorded results
    a5 = fig.add_axes([PX[4] + 0.062, 0.575, PW - 0.072, 0.285])
    arms = [("full", "whole-mesh draw"), ("frustum", "plain check\n(146's)"), ("frustum_tuned", "tuned check"),
            (tb, "table")]
    parts = [("gpu_ns_median", "GPU pass", "#94A3B8"), ("pick_ns_median", "CPU decision", ORANGE),
             ("submit_ns_median", "hand-off", DARK)]
    ys = np.arange(len(arms))[::-1]
    for y, (arm, _) in zip(ys, arms):
        x = 0.0
        for k, _, c in parts:
            w = d.mean_us[arm][k]
            a5.barh(y, w, left=x, color=c, height=0.62, edgecolor="white", lw=0.5)
            x += w
        a5.text(x + 0.4, y, f"{x:.1f}", va="center", fontsize=9.5, color=RUST if arm == tb else DARK,
                fontweight="bold" if arm == tb else "normal")
    a5.set_yticks(ys)
    a5.set_yticklabels([n for _, n in arms], fontsize=9.5)
    a5.set_xlim(0, max(d.mean_us[a]["frame"] for a, _ in arms) * 1.22)
    a5.set_xlabel("us per frame (mesh mean)", fontsize=9, color=SLATE)
    a5.tick_params(axis="x", labelsize=9, colors=SLATE)
    W.plt.setp(a5.spines.values(), color=GREY)
    a5.spines["top"].set_visible(False)
    a5.spines["right"].set_visible(False)
    m = d.mean_us
    panel_text(over, PX[4], 0.497, ["Winner 146 won against the plain",
                                    "loop. The tuned check cuts the",
                                    f"decision {m['frustum']['pick_ns_median']:.1f} -> {m['frustum_tuned']['pick_ns_median']:.1f} us (mesh);",
                                    "the table still wins: 33 to 46 %",
                                    "faster (146: 49 to 55 %)."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=c) for _, _, c in parts], [n for _, n, _ in parts], PX[4] + 0.004,
               W.LEG_Y)
    over.text(0.006, 0.246, "\n".join(textwrap.wrap(
        f"Per frame on {d.mesh} (mean of {d.V} held-out light poses): the tuned check {m[fr]['gpu_ns_median']:.2f} GPU + "
        f"{m[fr]['pick_ns_median']:.2f} decision + {m[fr]['submit_ns_median']:.2f} hand-off = {m[fr]['frame']:.2f} us; the "
        f"table {m[tb]['gpu_ns_median']:.2f} + {m[tb]['pick_ns_median']:.2f} + {m[tb]['submit_ns_median']:.2f} = "
        f"{m[tb]['frame']:.2f} us. Recorded (full run 2026-11-19, 9 meshes, worst of 3 seeds): 33 to 46 % faster than the "
        f"tuned check (32.7 / 38.7 / 46.3 % at T100k / T250k / T500k) and 46 to 58 % faster than the whole-mesh draw "
        f"(45.8 / 50.6 / 58.3 %). The same table against 146's plain loop was 48.7 / 50.7 / 54.7 % faster.", 190)),
        fontsize=10, color=DARK, va="top", linespacing=1.3)
    source_block(over, 0.165, (
        f"Source (paths under playground/_output/): mesh {relo(d.obj)}; groups and boxes {relo(d.group_of_path)} and "
        f"groups_boxes.bin (boxes checked against the mesh); light pose {p} of {relo(d.held_path)}; training poses "
        f"{relo(d.train_path)} and {relo(d.train_cells_path)} (162 reads 146's training labels); table "
        f"{relo(d.table_path)} (read with idea 162's read_table; cell checked against its cell_of); drawn groups "
        f"{relo(d.keep_path[tb])} and run_keep_frustum_tuned.bin (checked: drawn = row AND frustum); times "
        f"{relo(d.csv_path)} (arms full, frustum, frustum_tuned, {tb}); holes {relo(d.vis_path)}; record "
        f"winning_ideas/162_shadow_caster_table_tuned_baseline/GRADUATION.md and full/10_summary/gate_summary.md. Mesh "
        f"{d.mesh} is the T100k tier's median mesh (ratio 0.6726); seed {d.seed} is its worst seed (the gate's); pose {p} is "
        f"the median per-pose cost ratio (table / tuned check) among the {d.V} held-out poses. Meshes drawn in matplotlib "
        f"(front faces, painter's order, every triangle); the side views and the frustum length are for display only; "
        f"'8 boxes per AVX2 step' describes the tool's kernel (structure-of-arrays, plane-outer), not drawn here."))
    fig.savefig(out, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    main()
