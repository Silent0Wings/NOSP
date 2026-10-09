"""
Idea 02 — view-aligned depth-shift model: one camera-facing split plane,
predict only how far it slides toward / away from the camera.

  1. dataset    multi-distance bunny dataset (nosp_datagen, 6 shells)       [implemented]
  2. precheck   headroom of the EXISTING narrow-band view-depth labels      [implemented]
  3. wide sweep camera-to-object slide (plan_view_depth_camera_to_object_slide.md) [NOT YET]
  4. re-audit   go/no-go on the wide-band headroom                          [NOT YET]
  5. train      depth_head on the wide-band label, 3 seeds + kNN baseline   [NOT YET]
  6. eval       M2-style gate report                                        [NOT YET]

Exits 3 after the last implemented step so an unfinished flow is never
mistaken for a finished one.

Usage (via run_all.bat):  run_all.bat [--quick] [--dataset PATH]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import flow_common as fc  # noqa: E402
import dataset_preprocessor as dp  # noqa: E402  (tools/training, added by flow_common)

NOT_IMPLEMENTED = ["3/6 wide camera-to-object sweep", "4/6 re-audit (go/no-go)",
                   "5/6 train depth_head", "6/6 eval gate"]


def precheck(dataset: Path, out: Path) -> None:
    _, rec = dp.read_dataset(dataset)
    stats = dp.compute_norm_stats(rec)
    shells = dp.detect_shells(dp.compute_radii(rec, stats))
    vh = np.asarray(rec["viewDepthHeadroomPct"], dtype=np.float64)
    ah = np.asarray(rec["headroomPct"], dtype=np.float64)

    def row(name, m):
        return (f"| {name} | {m.sum()} | {vh[m].mean():.3f} % | {np.median(vh[m]):.3f} % | "
                f"{(vh[m] > 0).mean() * 100:.1f} % | {(vh[m] > 1).mean() * 100:.1f} % | "
                f"{(vh[m] > ah[m]).mean() * 100:.1f} % |")

    lines = ["# Pre-check: existing narrow-band view-depth labels", "",
             f"dataset: `{dataset}` ({len(rec)} records)", "",
             "Headroom = (C_SAH - C_viewdepth_best) / C_SAH. The narrow band only sweeps "
             "t in [0.05, 0.95] of the object's own depth extent (19 stations); it never "
             "samples the camera-to-object gap.", "",
             "| group | views | mean | median | > 0 | > 1 % | beats axis family |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for s in range(int(shells.max()) + 1):
        lines.append(row(f"shell {s}", shells == s))
    lines.append(row("**pooled**", np.ones(len(rec), bool)))
    verdict = "NEGATIVE (worse than SAH on average)" if vh.mean() < 0 else "POSITIVE"
    lines += ["", f"**Narrow-band verdict: {verdict}.** Training on these labels is not "
              "justified; step 3 (wide sweep) decides whether the idea has headroom at all.", ""]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


def main() -> int:
    p = argparse.ArgumentParser(description="Idea 02: view-depth shift, flow")
    p.add_argument("--quick", action="store_true")
    p.add_argument("--dataset", type=Path, default=None)
    a = p.parse_args()
    data, runs, reports = IDEA / "data", IDEA / "runs", IDEA / "reports"
    for d in (data, runs, reports):
        d.mkdir(parents=True, exist_ok=True)

    fc.banner("1/6 dataset")
    dataset = fc.ensure_dataset(
        data / ("bunny_multidist_quick.nospds" if a.quick else "bunny_multidist.nospds"),
        views=40 if a.quick else 1000, radius_scales="0.4,0.6,1,2,4,8",
        rays=16 if a.quick else 64, seed=1337, existing=a.dataset, log_dir=runs / "logs")

    fc.banner("2/6 precheck narrow-band labels")
    precheck(dataset, reports / "precheck_narrow_band.md")

    print("\nFLOW INCOMPLETE — not implemented yet:")
    for step in NOT_IMPLEMENTED:
        print(f"  - {step}")
    print("See .ignore/todo/todo.md -> view-depth-shift-predictor")
    _, rec = dp.read_dataset(dataset)
    vh = np.asarray(rec["viewDepthHeadroomPct"], dtype=np.float64)
    return fc.write_verdict(
        IDEA, "INCOMPLETE", gate=GATE, mode="quick" if a.quick else "full", dataset=dataset,
        key_metrics={"narrow_band_mean_headroom_pct": round(float(vh.mean()), 3)},
        report="reports/precheck_narrow_band.md",
        detail="steps 1-2 of 6 implemented; missing: " + ", ".join(NOT_IMPLEMENTED))


GATE = ("wide-band view-depth headroom >= 1 % over SAH (audit), then a trained depth-shift "
        "model beating SAH and the best constant shift, 3 seeds (gate to be finalized in step 6)")

if __name__ == "__main__":
    fc.run_main(IDEA, GATE, main)
