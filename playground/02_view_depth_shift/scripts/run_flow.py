"""
Idea 02 — view-depth shift model, declared on the shared pipeline engine.
One camera-facing split plane; predict only how far it slides toward/away
from the camera. Stages 3-6 are not implemented yet -> verdict INCOMPLETE.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import stages as S  # noqa: E402
from pipeline import Params, Pipeline, Stage  # noqa: E402
import dataset_preprocessor as dp  # noqa: E402  (tools/training, on sys.path via flow_common)


def precheck(ctx):
    """Headroom of the EXISTING narrow-band view-depth labels, per shell and pooled."""
    _, rec = dp.read_dataset(ctx.out["dataset"])
    stats = dp.compute_norm_stats(rec)
    shells = dp.detect_shells(dp.compute_radii(rec, stats))
    vh = np.asarray(rec["viewDepthHeadroomPct"], dtype=np.float64)
    ah = np.asarray(rec["headroomPct"], dtype=np.float64)

    def row(name, m):
        return (f"| {name} | {m.sum()} | {vh[m].mean():.3f} % | {np.median(vh[m]):.3f} % | "
                f"{(vh[m] > 0).mean() * 100:.1f} % | {(vh[m] > 1).mean() * 100:.1f} % | "
                f"{(vh[m] > ah[m]).mean() * 100:.1f} % |")

    lines = ["# Pre-check: existing narrow-band view-depth labels", "",
             f"dataset: `{ctx.out['dataset']}` ({len(rec)} records)", "",
             "Headroom = (C_SAH - C_viewdepth_best) / C_SAH. The narrow band only sweeps t in "
             "[0.05, 0.95] of the object's own depth extent (19 stations); it never samples the "
             "camera-to-object gap.", "",
             "| group | views | mean | median | > 0 | > 1 % | beats axis family |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    lines += [row(f"shell {s}", shells == s) for s in range(int(shells.max()) + 1)]
    lines.append(row("**pooled**", np.ones(len(rec), bool)))
    lines += ["", f"**Narrow-band verdict: {'NEGATIVE' if vh.mean() < 0 else 'POSITIVE'}.** "
              "Training waits for the wide sweep (stage 3).", ""]
    report = ctx.stage_dir / "precheck_narrow_band.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    ctx.metrics["narrow_band_mean_headroom_pct"] = round(float(vh.mean()), 3)
    return {"precheck_report": str(report)}


PIPE = Pipeline(
    IDEA,
    gate=("wide-band view-depth headroom >= 1 % over SAH (audit), then a trained depth-shift model "
          "beating SAH and the best constant shift on 3 seeds (finalized in stage 'eval')"),
    params=Params(
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337),
        full=dict(views=1000, rays=64),
        quick=dict(views=40, rays=16),
    ),
    stages=[
        S.datagen(),
        Stage("precheck", precheck, "headroom of the existing narrow-band labels"),
        S.not_implemented("wide_sweep", "camera-to-object sweep (plan_view_depth_camera_to_object_slide.md)"),
        S.not_implemented("reaudit", "go/no-go on wide-band headroom"),
        S.not_implemented("train", "depth_head on the wide-band label, 3 seeds + kNN baseline"),
        S.not_implemented("eval", "M2-style gate for the depth shift"),
    ],
)

if __name__ == "__main__":
    PIPE.main()
