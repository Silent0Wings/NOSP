"""Steps figure for winner 220 (opacity stop on real splat scenes): one row of 4 panels, one state of the method each,
on the real Bonsai scene and the view the run itself picked as its median-quality view (3006).

  (1) the full sort's picture: every blob behind a pixel is blended, with the view's real counts;
  (2) the stop ladder on this view: blend steps against picture quality for each stop the run tried, 0.03 marked;
  (3) the stop at 0.03: its picture and where it differs from the full sort (difference x8);
  (4) the frame time by part (view test, emit, sort, blend), full sort against the stop, and every timed view's ratio.

Data (read, never written):
  pictures  playground/_output/220_opacity_stop_real_scenes/full/03_quality_bonsai/bonsai/dumps/view3006_*.f32 (the
            renderer's own float pictures, 512 x 512 x 3, as the run's run_flow.py _load_f32 reads them)
  counts    playground/_output/220_opacity_stop_real_scenes/full/03_quality_bonsai/bonsai/quality.csv
  timing    winning_ideas/_output/220_opacity_stop_real_scenes/full/07_time_bonsai/timing_bonsai.csv
  record    winning_ideas/220_opacity_stop_real_scenes/GRADUATION.md and full/reports/summary.md
The splat helpers here (read_csv, load_f32, psnr, parts) are reused by w231_steps.py, w232_steps.py, w238_steps.py.
Writes doc/repport/figures/winners/w220_steps.png (16 x 7 inches, 220 dpi).
"""
import csv
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w183_steps as B  # noqa: E402  (helpers only; its main() is not run)
from w183_steps import REPO, ORANGE, RUST, SLATE, GREY, DARK, GREEN, FS_SMALL, Rectangle, Line2D, rel  # noqa: E402

PARTS = (("frustum_ns", "view test", "#CBD5E1"), ("emit_ns", "emit", GREY), ("sort_ns", "sort", SLATE),
         ("blend_ns", "blend", ORANGE))


def read_csv(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def load_f32(path, res=512):
    d = np.fromfile(path, dtype=np.float32)
    assert d.size == res * res * 3, (path, d.size)
    return d.reshape(res, res, 3)


def psnr(a, b):
    mse = float(np.mean((np.asarray(a, np.float64) - np.asarray(b, np.float64)) ** 2))
    return 200.0 if mse == 0 else 10 * np.log10(1.0 / mse)


def parts(rows, view, arm, keys=("total_ns",) + tuple(p[0] for p in PARTS)):
    """Median over the repeats of one view and arm, in milliseconds."""
    r = [x for x in rows if int(x["view_id"]) == view and x["arm"] == arm]
    return {k: float(np.median([float(x[k]) for x in r])) / 1e6 for k in keys}


def ratios(rows, arm, base):
    views = sorted({int(x["view_id"]) for x in rows})
    return np.array([parts(rows, v, arm, ("total_ns",))["total_ns"] / parts(rows, v, base, ("total_ns",))["total_ns"]
                     for v in views])


def time_bars(ax, rows_parts, labels):
    """Stacked horizontal bars of the frame's parts, one bar per arm (top to bottom)."""
    y = np.arange(len(rows_parts))[::-1]
    for y_, pp in zip(y, rows_parts):
        left = 0.0
        for k, _, c in PARTS:
            if k in pp:
                ax.barh(y_, pp[k], left=left, color=c, height=0.62)
                left += pp[k]
        ax.text(left * 1.01 + 1, y_, f"{pp['total_ns']:.0f} ms", va="center", fontsize=8.5, color=DARK)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=8.5)
    ax.set_xlim(0, max(pp["total_ns"] for pp in rows_parts) * 1.28)
    ax.tick_params(labelsize=7.5, colors=SLATE)
    ax.set_xlabel("ms per frame (one CPU core)", fontsize=8.5, color=SLATE, labelpad=1)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)


def main():
    out = os.path.normpath(os.path.join(HERE, "..", "w220_steps.png"))
    SCENE, VIEW = "bonsai", 3006
    Q = os.path.join(REPO, "playground", "_output", "220_opacity_stop_real_scenes", "full", "03_quality_bonsai", SCENE)
    T = os.path.join(REPO, "winning_ideas", "_output", "220_opacity_stop_real_scenes", "full", "07_time_bonsai",
                     "timing_bonsai.csv")
    q = {r["arm"]: r for r in read_csv(os.path.join(Q, "quality.csv")) if int(r["view_id"]) == VIEW}
    full = load_f32(os.path.join(Q, "dumps", f"view{VIEW}_full.f32"))
    stop = load_f32(os.path.join(Q, "dumps", f"view{VIEW}_stop_t03.f32"))
    p = psnr(stop, full)
    assert abs(p - float(q["stop_t03"]["psnr_vs_full"])) < 0.05, (p, q["stop_t03"]["psnr_vs_full"])
    print(f"view {VIEW}: psnr recomputed {p:.2f} dB (record {float(q['stop_t03']['psnr_vs_full']):.2f})")
    trows = read_csv(T)
    pf, ps = parts(trows, VIEW, "full"), parts(trows, VIEW, "stop_t03")
    rr = ratios(trows, "stop_t03", "full")
    print(f"timed views {len(rr)}; median ratio {np.median(rr):.4f} (record 0.7454); this view "
          f"{ps['total_ns'] / pf['total_ns']:.4f}")
    allq = read_csv(os.path.join(Q, "quality.csv"))
    ps_all = np.array([float(r["psnr_vs_full"]) for r in allq if r["arm"] == "stop_t03"])
    bo_full = int(q["full"]["blend_ops"])

    titles = ["1  Full sort: every blob blended", "2  Stop each pixel at 97 % solid", "3  Picture with the stop",
              "4  Where the time goes"]
    subs = [f"real Bonsai scene, 866,002 splats, view {VIEW}", "the stops the run tried, on this view",
            "stop at 0.03 against the full sort", "this view, median of 4 timed repeats"]
    sp = B.Strip(4, titles, subs)

    # ---- panel 1
    a1 = sp.axes(0, 0.12, 0.49, 0.76, 0.38)
    a1.imshow(np.clip(full, 0, 1))
    a1.axis("off")
    sp.text(0, 0.472, [f"{int(q['full']['splats_after_frustum']):,} blobs pass the view test, giving",
                       f"{int(q['full']['tile_keys']):,} tile entries to sort by depth.",
                       f"Each pixel then blends every blob behind it,",
                       f"front to back: {bo_full / 1e6:.2f} million blend steps,",
                       "even where the pixel is already solid."])
    sp.legend(0, [Rectangle((0, 0), 1, 1, fc="#CBD5E1"), Rectangle((0, 0), 1, 1, fc=GREY),
                  Rectangle((0, 0), 1, 1, fc=SLATE), Rectangle((0, 0), 1, 1, fc=ORANGE)],
              ["view test", "emit to tiles", "depth sort", "blend (panel 4)"], 0.300, ncol=2)

    # ---- panel 2: the ladder on this view
    a2 = sp.axes(1, 0.16, 0.545, 0.78, 0.315)
    arms = ["stop_t01", "stop_t02", "stop_t03", "stop_t05", "stop_t10"]
    stops = [0.01, 0.02, 0.03, 0.05, 0.10]
    bo = np.array([int(q[a]["blend_ops"]) for a in arms]) / 1e6
    db = np.array([float(q[a]["psnr_vs_full"]) for a in arms])
    a2.axhspan(20, 35, color="#FEE2E2", alpha=0.7, lw=0)
    a2.axhline(35, color=RUST, lw=1.0, ls="--")
    a2.plot(bo, db, "-", color=GREY, lw=1.2)
    for b_, d_, s_, a_ in zip(bo, db, stops, arms):
        on = a_ == "stop_t03"
        a2.plot(b_, d_, "o", ms=9 if on else 6, mfc=ORANGE if on else "white", mec=RUST if on else SLATE, zorder=4)
        a2.text(b_ + 0.12, d_ + 0.7, f"{s_:.2f}", fontsize=8.5, color=RUST if on else SLATE,
                fontweight="bold" if on else "normal")
    a2.plot([bo_full / 1e6], [56], marker=">", ms=7, color=DARK)
    a2.text(bo_full / 1e6 - 0.1, 57.5, f"full sort {bo_full / 1e6:.1f} M (exact)", ha="right", fontsize=8, color=DARK)
    a2.set_xlim(5.6, 12.6)
    a2.set_ylim(28, 60)
    a2.set_xlabel("blend steps (millions)", fontsize=8.5, color=SLATE, labelpad=1)
    a2.set_ylabel("PSNR against full sort (dB)", fontsize=8.5, color=SLATE, labelpad=1)
    a2.tick_params(labelsize=7.5, colors=SLATE)
    for s_ in ("top", "right"):
        a2.spines[s_].set_visible(False)
    sp.text(1, 0.462, ["A pixel stops once the light still passing",
                       "through it is under the stop (0.03 = 97 %",
                       f"solid). At 0.03: {bo[2]:.2f} M blend steps, {100 * (1 - bo[2] * 1e6 / bo_full):.0f} % fewer, at",
                       f"{db[2]:.1f} dB. Looser stops save more but drop",
                       "under the 35 dB bar on some views."])
    sp.legend(1, [Line2D([], [], marker="o", ls="", mfc="white", mec=SLATE, ms=6),
                  Line2D([], [], marker="o", ls="", mfc=ORANGE, mec=RUST, ms=8),
                  Line2D([], [], color=RUST, ls="--"), Rectangle((0, 0), 1, 1, fc="#FEE2E2")],
              ["a stop the run tried", "stop 0.03 (the method)", "35 dB bar", "below the bar"], 0.300, ncol=2)

    # ---- panel 3: picture and difference
    a3 = sp.axes(2, 0.02, 0.555, 0.47, 0.31)
    a3.imshow(np.clip(stop, 0, 1))
    a3.axis("off")
    a3.set_title("stop at 0.03", fontsize=FS_SMALL, color=SLATE, pad=2)
    a3d = sp.axes(2, 0.51, 0.555, 0.47, 0.31)
    a3d.imshow(np.clip(np.abs(stop - full) * 8.0, 0, 1))
    a3d.axis("off")
    a3d.set_title("difference x8", fontsize=FS_SMALL, color=SLATE, pad=2)
    sp.over.text(sp.PX[2] + sp.PW / 2, 0.522, f"{p:.1f} dB against the full sort", ha="center", fontsize=11,
                 fontweight="bold", color=RUST)
    sp.text(2, 0.492, ["The faint blobs that were cut sit behind",
                       "solid surfaces, so the picture barely moves:",
                       "the difference is dark almost everywhere.",
                       f"All 96 judged views of Bonsai: {ps_all.min():.1f} to {np.median(ps_all):.1f} dB",
                       "(worst to median), the bar is 35 dB."])
    sp.legend(2, [Rectangle((0, 0), 1, 1, fc="black", ec=GREY), Rectangle((0, 0), 1, 1, fc="#BBBBBB")],
              ["no change", "colour changed (x8 for display)"], 0.300)

    # ---- panel 4: time by part
    a4 = sp.axes(3, 0.18, 0.66, 0.78, 0.18)
    time_bars(a4, [pf, ps], ["full sort", "stop 0.03"])
    a4r = sp.axes(3, 0.18, 0.515, 0.78, 0.07)
    a4r.scatter(rr, np.random.default_rng(1).uniform(-0.3, 0.3, len(rr)), s=10, color=SLATE, lw=0)
    a4r.scatter([ps["total_ns"] / pf["total_ns"]], [0], s=40, color=ORANGE, ec=RUST, zorder=4)
    a4r.axvline(1.0, color=GREY, lw=0.8)
    a4r.set_xlim(0.6, 1.02)
    a4r.set_ylim(-0.6, 0.6)
    a4r.set_yticks([])
    a4r.tick_params(labelsize=7.5, colors=SLATE)
    a4r.set_xlabel("stop / full sort, each of the 32 timed views", fontsize=8.5, color=SLATE, labelpad=1)
    for s_ in ("top", "right", "left"):
        a4r.spines[s_].set_visible(False)
    sp.text(3, 0.43, [f"Only the blend part shrinks: {pf['blend_ns']:.0f} -> {ps['blend_ns']:.0f} ms;",
                      f"view test, emit and sort stay ({pf['frustum_ns'] + pf['emit_ns'] + pf['sort_ns']:.0f} ms).",
                      f"Frame {pf['total_ns']:.0f} -> {ps['total_ns']:.0f} ms ({100 * (1 - ps['total_ns'] / pf['total_ns']):.0f} % faster here)."])
    sp.legend(3, [Line2D([], [], marker="o", ls="", color=SLATE, ms=4),
                  Line2D([], [], marker="o", ls="", mfc=ORANGE, mec=RUST, ms=6)],
              ["one timed view", f"view {VIEW}"], 0.300, ncol=2)

    result = ("Per frame: the same view test, tile emit and depth sort as the full sort; each pixel then blends front "
              "to back and stops once less than 3 % of its light still passes. Recorded (full run 2026-11-28, Turbo, "
              "512 x 512, one-core CPU reference renderer): 25 to 32 % faster than the full sort (Bonsai 25.46, Truck "
              "32.25, Garden 30.40, Stump 28.61 %, every 95 % upper end below 0.75), with 96 of 96 judged views per "
              "scene at 35 dB or more (worst 37.00 dB).")
    source = (f"Source: pictures {rel(os.path.join(Q, 'dumps'))}/view{VIEW}_full.f32 and _stop_t03.f32 (the renderer's "
              f"float output, PSNR recomputed here {p:.2f} dB, as the record); counts and the other stops "
              f"{rel(os.path.join(Q, 'quality.csv'))}; times {rel(T)}; result "
              f"winning_ideas/220_opacity_stop_real_scenes/GRADUATION.md and full/reports/summary.md. View picked: "
              f"the view the run itself chose as Bonsai's median-quality view (run_flow.py picks['median']). Nothing is "
              f"schematic; the difference is multiplied by 8 for display only.")
    sp.footer(result, source)
    sp.save(out)


if __name__ == "__main__":
    main()
