# 04_free_oriented_split_family

**Status: FAIL (full run 2026-10-15, measured): G1 missed narrowly (mean +0.969 % < 1 %); the flow stops before training.** Output: `playground/_output/04_free_oriented_split_family/full/`.

**Idea:** Score root planes along 21 icosphere-hemisphere normals (family 3: 21 × 25 offsets; the three world axes are among the 21), and train a pose → (normal, t) predictor.

- todo.md entries: `free-oriented-split-family`, `fake-data-idea-04`
- Plan: [`plan_fake_data_idea_04.md`](../../.ignore/implementation/plan_fake_data_idea_04.md)

## Gate (declared)

*free-oriented headroom >= 1 % over SAH (audit), then a trained free-oriented predictor clearing mean eta >= 0.85 on all 3 seeds x 2 splits.*

- **G1** is the mean per-view family-3 headroom over SAH, from the `.nospfam` sidecar.
- **G2** is `meanEta` from `nosp_pred_eval` against the family-3 oracle.
- The word "all" was added on 2026-10-15 for the GateSpec quantifier check (C4); the meaning is unchanged.

## Run

```
run_all.bat [--quick] [--dataset P]
```

The stages are the shared root-split flow in [`_shared/family_root.py`](../_shared/family_root.py), with one extra stage, `ordering_residual`, run before the audit.

An oriented root orders its children by the plane normal's dominant axis only. For each view, the stage scores the oracle plane through `nosp_pred_eval` and reads `order_mismatch_frac`: the fraction of rays that visit the far child first. The audit header prints this residual beside G1, as a caveat when more than 5 % of a view's rays are affected. The same stage also checks that every oracle plane reproduces the sidecar `bestCost` exactly.

## Full-run result (2026-10-15)

Data: 6000 views (1000 directions × 6 distance shells, 64×64 rays).

- **G1 (mean per-view free-oriented headroom over SAH):** +0.969 %, required ≥ 1 %, so **FAIL** by 0.031 points.
- **Pooled reading:** 1 − ΣC_opt/ΣC_SAH = +1.215 %, which would pass. The owner fixed G1 to the mean reading (2026-10-15), so the verdict stays FAIL.
- **Axis family on the same views:** +1.231 % mean. The free-oriented oracle beats the axis oracle on 1218/6000 views but is lower on average.
- **Ordering residual on the oracle planes:** mean 1.0 % of rays visit the far child first, max 71 %, 225/6000 views over 5 % (a caveat, printed beside G1).
- **Oracle reproduction:** 6000/6000 planes reproduce the sidecar bestCost through `nosp_pred_eval`.

## Quick-run observations (2026-10-15, smoke only, never a result)

- On 240 views, every oracle plane reproduces `bestCost` exactly.
- The ordering residual averages 3.22 % of rays and peaks at 71.1 %; 25 of 240 views are over 5 %.
- G1: mean 3.564 %, pooled 2.643 %.
- The 5-epoch quick models are all costlier than the best constant (normal 20, t 0.38).
- **The plan's V3 premise does not hold.** The world-axis members of family 3 are *not* the planes of family 0 at the same t. The sweep families take t over the triangle-centroid range, while family 0 uses the vertex AABB, so `d` differs on all 75 pairs measured. This is pinned in `split_families_ext`.
