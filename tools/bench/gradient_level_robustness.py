"""
Robustness audit of the per-depth-level Gate 1 gain (todo: playground-issue-idea-10).

Read-only analysis of an existing partitioner-gradient records.bin. Answers: is the
best-level net oracle gain (W_cull 5.0172 % at the closest shell) robust, given that
it is the max over 6 levels of one workload on one mesh?

Steps (all deterministic, seed 1337, B=2000):
  1. Recompute the gain from raw counters exactly as src/spatial/GradientTournament.cpp
     (no-baseline path): per pose, oracle = sum over cells of min over slots of
     cost(counts + overhead); global = cost of the single slot with the lowest total
     over the WHOLE dataset; net = 1 - sum(oracle)/sum(global). ASSERT it reproduces
     the recorded numbers before anything else is reported.
  2. Per level: bootstrap over poses (percentile CI), one-sided p for "gain >= threshold".
  3. Selection bias of the max: bootstrap the max over levels, a Westfall-Young
     max-statistic null (all levels at the threshold) and a label-permutation null.
  4. Holm-adjusted verdict of "best level >= threshold" (Bonferroni also reported).

Usage:
  python tools/bench/gradient_level_robustness.py [--records DIR_OR_FILE] [--out MD]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "training"))
from nosp_gradient_schema import read_gradient_records  # noqa: E402

B_DEFAULT = 2000
SEED = 1337
DEFAULT_RECORDS = (REPO / "playground/_output/10_partitioner_gradient_whole_view/full/"
                   "01_collect/whole-view_both")
DEFAULT_OUT = REPO / ".ignore/benchmark_results/partitioner_gradient/level_robustness.md"


class ReproductionError(AssertionError):
    pass


def pose_costs(ds, workload: str):
    """Per-pose (oracle, global) cost arrays [P] plus the global best slot (C++ semantics)."""
    cost = ds.costs(workload)                       # [P, C, n], overhead included
    per_slot_pose = cost.sum(axis=1)                # [P, n]
    pooled = per_slot_pose.sum(axis=0)              # [n]
    best = int(np.argmin(pooled))                   # first minimum, like the C++ strict '<'
    oracle = cost.min(axis=2).sum(axis=1)           # [P]
    return oracle, per_slot_pose[:, best].copy(), best


def gain_pct(oracle_sum, global_sum):
    return 100.0 * (1.0 - oracle_sum / global_sum) if global_sum > 0 else 0.0


def level_gains(oracle, glob, levels):
    out = {int(l): gain_pct(oracle[levels == l].sum(), glob[levels == l].sum())
           for l in np.unique(levels)}
    return out, gain_pct(oracle.sum(), glob.sum())


def check_reproduction(gains: Dict[int, float], pooled: float, best_level: int,
                       expect_best: float, expect_pooled: float, tol: float = 1e-4):  # recorded at 4 decimals: rounding error alone is up to 5e-5
    best = gains[best_level]
    if abs(best - expect_best) > tol or abs(pooled - expect_pooled) > tol:
        raise ReproductionError(
            f"REPRODUCTION FAILED: level {best_level} {best:.6f} % vs recorded {expect_best}; "
            f"pooled {pooled:.6f} % vs recorded {expect_pooled} (tol {tol})")


def boot_level_gains(oracle, glob, levels, B, rng):
    """[B, L] bootstrap gains (percent), resampling poses within each level, ascending level order."""
    ls = np.unique(levels)
    out = np.empty((B, len(ls)))
    for j, l in enumerate(ls):
        o, g = oracle[levels == l], glob[levels == l]
        idx = rng.integers(0, len(o), size=(B, len(o)))
        os_, gs = o[idx].sum(axis=1), g[idx].sum(axis=1)
        out[:, j] = np.where(gs > 0, 100.0 * (1.0 - os_ / np.where(gs > 0, gs, 1.0)), 0.0)
    return ls, out


def holm(pvals: np.ndarray) -> np.ndarray:
    m = len(pvals)
    order = np.argsort(pvals)
    adj = np.empty(m)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, (m - rank) * pvals[i])
        adj[i] = min(1.0, run)
    return adj


def analyse(ds, workload="W_cull", threshold=1.0, B=B_DEFAULT, seed=SEED, alpha=0.05) -> dict:
    oracle, glob, slot = pose_costs(ds, workload)
    levels = ds.poses["depthLevel"].astype(int)
    gains, pooled = level_gains(oracle, glob, levels)
    ls = np.array(sorted(gains))
    obs = np.array([gains[int(l)] for l in ls])
    jbest = int(np.argmax(obs))

    rng = np.random.default_rng(seed)
    _, boot = boot_level_gains(oracle, glob, levels, B, rng)
    lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
    # one-sided bootstrap p for H0 gain <= thr: share of resamples at/below thr (+1 smoothing)
    p_level = (1 + (boot <= threshold).sum(axis=0)) / (B + 1)
    p_holm, p_bonf = holm(p_level), np.minimum(1.0, p_level * len(ls))

    # selection bias of the max (bootstrap): E*[max_l g*_l] - max_l g_l
    boot_max = boot.max(axis=1)
    sel_bias = float(boot_max.mean() - obs.max())

    # Westfall-Young max-T: centre each level at the threshold (every null level on the
    # boundary), p = P*(max_l (g*_l - g_l + thr) >= observed max)
    null_max = (boot - obs + threshold).max(axis=1)
    p_maxT = (1 + (null_max >= obs.max()).sum()) / (B + 1)

    # label permutation: shuffle poses across levels (sizes kept); null = levels exchangeable.
    prng = np.random.default_rng(seed + 1)
    perm_max = np.empty(B)
    for b in range(B):
        sh = prng.permutation(levels)
        perm_max[b] = max(gain_pct(oracle[sh == l].sum(), glob[sh == l].sum()) for l in ls)
    p_perm = (1 + (perm_max >= obs.max()).sum()) / (B + 1)

    return dict(
        workload=workload, threshold=threshold, B=B, seed=seed, alpha=alpha,
        global_best_slot=slot, global_best_label=ds.slot_labels[slot],
        levels=[int(l) for l in ls], poses=[int((levels == l).sum()) for l in ls],
        gain=obs.tolist(), pooled=pooled, ci_lo=lo.tolist(), ci_hi=hi.tolist(),
        p_level=p_level.tolist(), p_holm=p_holm.tolist(), p_bonf=p_bonf.tolist(),
        best_level=int(ls[jbest]), best_gain=float(obs[jbest]),
        boot_max_mean=float(boot_max.mean()), selection_bias=sel_bias,
        boot_max_ci=[float(x) for x in np.percentile(boot_max, [2.5, 97.5])],
        p_maxT=float(p_maxT), p_perm=float(p_perm),
        perm_max_mean=float(perm_max.mean()), perm_max_p95=float(np.percentile(perm_max, 95)),
        verdict_holm=bool(p_holm[jbest] < alpha), verdict_bonf=bool(p_bonf[jbest] < alpha),
        verdict_maxT=bool(p_maxT < alpha),
        nonzero_gain_poses=[int(((oracle < glob)[levels == l]).sum()) for l in ls],
    )


def render(r: dict, ds, expect) -> str:
    L = []
    a = L.append
    a("# Gate 1 per-level robustness audit (idea 10, W_cull, whole-view)\n")
    a(f"Source: `{ds.path}` (sha256 `{ds.sha256[:16]}...`), {ds.pose_count} poses, "
      f"{ds.cell_count} cell(s), slots {list(ds.slot_labels)}. Workload `{r['workload']}`, "
      f"global-best slot {r['global_best_slot']} (`{r['global_best_label']}`).")
    a(f"Bootstrap: B={r['B']}, seed={r['seed']}, resampling poses within each level (percentile 95 % CI). "
      f"Threshold for the verdict: net gain >= {r['threshold']} %, alpha = {r['alpha']}.\n")
    a("## Reproduction (asserted before reporting)\n")
    a(f"Recomputed from raw counters: level {r['best_level']} = **{r['best_gain']:.4f} %** "
      f"(recorded {expect[0]}), pooled = **{r['pooled']:.4f} %** (recorded {expect[1]}). PASS.\n")
    a("## Per level\n")
    a("| level | poses | poses with oracle < global | net gain % | 95 % CI | p (gain <= thr) | Holm p | Bonferroni p |")
    a("|---:|---:|---:|---:|---|---:|---:|---:|")
    for i, l in enumerate(r["levels"]):
        a(f"| {l} | {r['poses'][i]} | {r['nonzero_gain_poses'][i]} | {r['gain'][i]:.4f} | "
          f"[{r['ci_lo'][i]:.4f}, {r['ci_hi'][i]:.4f}] | {r['p_level'][i]:.4f} | "
          f"{r['p_holm'][i]:.4f} | {r['p_bonf'][i]:.4f} |")
    a("")
    a("## Selection bias of the max over levels\n")
    a(f"- Observed max = {r['best_gain']:.4f} % (level {r['best_level']}); bootstrap mean of the max = "
      f"{r['boot_max_mean']:.4f} % (bias {r['selection_bias']:+.4f} pp), 95 % interval of the max "
      f"[{r['boot_max_ci'][0]:.4f}, {r['boot_max_ci'][1]:.4f}].")
    a(f"- Westfall-Young max-statistic null (all levels at {r['threshold']} %): p = {r['p_maxT']:.4f}.")
    a(f"- Label-permutation null (poses shuffled across levels, sizes kept): max-over-levels mean "
      f"{r['perm_max_mean']:.4f} %, 95th pct {r['perm_max_p95']:.4f} %; p(max >= observed) = {r['p_perm']:.4f}.\n")
    a(f"## Verdict: best level >= {r['threshold']:g} %\n")

    def yn(b):
        return "SUPPORTED" if b else "NOT supported"

    jb = r["levels"].index(r["best_level"])
    a(f"- Holm-adjusted ({len(r['levels'])} levels): {yn(r['verdict_holm'])} (adjusted p = {r['p_holm'][jb]:.4f}).")
    a(f"- Bonferroni: {yn(r['verdict_bonf'])}. Max-T: {yn(r['verdict_maxT'])}.\n")
    a("## Caveats\n")
    a("- One mesh, one workload family: every level's gain lives on the same bunny geometry; the "
      "audit covers sampling noise over poses, not workload/mesh generalisation.")
    a("- Poses are 1024 directions per shell on one sphere, and neighbouring directions are correlated; "
      "the pose bootstrap treats them as independent, so CIs are probably slightly optimistic (narrow).")
    a("- A gain of exactly 0 at a level means the oracle equals the global best on every pose there "
      "(degenerate bootstrap, CI [0, 0]); the multiplicity correction is then driven by the other levels.")
    a("- Bootstrap p-values are floored at 1/(B+1).")
    return "\n".join(L) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Per-level robustness audit of the Gate 1 gain")
    ap.add_argument("--records", type=Path, default=DEFAULT_RECORDS)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--workload", default="W_cull")
    ap.add_argument("--threshold", type=float, default=1.0)
    ap.add_argument("--expect-best", type=float, default=5.0172)
    ap.add_argument("--expect-pooled", type=float, default=0.8362)
    ap.add_argument("--B", type=int, default=B_DEFAULT)
    args = ap.parse_args(argv)

    ds = read_gradient_records(args.records)
    oracle, glob, _ = pose_costs(ds, args.workload)
    lv = ds.poses["depthLevel"].astype(int)
    gains, pooled = level_gains(oracle, glob, lv)
    check_reproduction(gains, pooled, max(gains, key=gains.get), args.expect_best, args.expect_pooled)
    r = analyse(ds, args.workload, args.threshold, args.B)
    md = render(r, ds, (args.expect_best, args.expect_pooled))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
