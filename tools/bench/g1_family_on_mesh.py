"""G1 pre-check of the family ideas on ANY collected dataset (owner decision 2026-10-17:
run the per-view ideas' G1 on high_depth_complexity without touching the playground
flows or their bunny verdicts).

It imports the flows' OWN label loader and family definitions read-only
(`playground/_shared/family_root.py`, idea 02's `model.py`) and computes exactly the
G1 numbers `family_root.audit` reports:

    per-view headroom = (sahCost - family best cost) / sahCost * 100   (valid views)
    G1 (mean)         = mean of the per-view headroom
    pooled            = 100 * (1 - sum(best) / sum(sah))

A G1 below 1 % is the flows' "nothing to learn" stop. The flows' threshold is 1 %.

    python tools/bench/g1_family_on_mesh.py --dataset D.nospds --family camera_frame --out report.md
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "playground" / "_shared"))
sys.path.insert(0, str(REPO / "tools" / "training"))
sys.path.insert(0, str(REPO / "playground" / "02_view_depth_shift" / "scripts"))

import family_root as F  # noqa: E402

FAMILIES = {"camera_frame": F.CAMERA_FRAME, "free_oriented": F.FREE_ORIENTED, "pca": F.PCA}
G1_MIN_PCT = 1.0


def family(name: str):
    if name == "view_depth":
        import model as M  # idea 02's family definition
        return M.VIEW_DEPTH
    return FAMILIES[name]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--family", required=True, choices=["view_depth", *FAMILIES])
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)

    fam = family(a.family)
    lab = F.load_labels(Path(a.dataset), fam)
    sah = lab.records["sahCost"].astype(np.float64)
    best = lab.best_cost.astype(np.float64)
    ok = lab.valid & np.isfinite(best) & (sah > 0)
    safe = np.where(sah > 0, sah, 1.0)
    hr = np.where(ok, (sah - best) / safe * 100.0, np.nan)
    axis_hr = (sah - lab.records["bestCost"].astype(np.float64)) / safe * 100.0
    g1 = float(np.nanmean(hr))
    pooled = float(100.0 * (1.0 - best[ok].sum() / sah[ok].sum()))
    verdict = "LEARNABLE (>= 1 %)" if g1 >= G1_MIN_PCT else "NOTHING TO LEARN (< 1 %)"
    md = (f"# G1 pre-check: {fam.label} on `{Path(a.dataset).name}`\n\n"
          f"views {len(sah)} ({int(ok.sum())} with a valid family-{fam.id} oracle)\n\n"
          f"- **G1 mean per-view {fam.label} headroom over SAH: {g1:.3f} %** -> {verdict}\n"
          f"- pooled: {pooled:.3f} %\n"
          f"- axis family on the same views (reference): mean {float(np.nanmean(axis_hr)):.3f} %\n"
          f"- computed with `family_root.load_labels` (the flows' own loader), not the flows' outputs\n")
    Path(a.out).write_text(md, encoding="utf-8")
    print(json.dumps({"family": a.family, "views": int(len(sah)), "valid": int(ok.sum()), "g1_mean_pct": round(g1, 4),
                      "pooled_pct": round(pooled, 4), "axis_mean_pct": round(float(np.nanmean(axis_hr)), 4),
                      "verdict": verdict}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
