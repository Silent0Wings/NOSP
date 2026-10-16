# 05_pca_split_family

**Status: FAIL (full run 2026-10-15, measured): G1 not met; the flow stops before training.** Output: `playground/_output/05_pca_split_family/full/` (verdict.json, `02_audit/pca_audit.md`).

**Idea:** Score root planes along the mesh's principal axes (family 4: 3 PCA axes × 25 offsets) under the shared metric, and train a pose → (pcaAxis, t) predictor.

- todo.md entries: `pca-split-family`, `fake-data-idea-05`
- Plans: [`plan_pca_split_family.md`](../../.ignore/implementation/plan_pca_split_family.md), [`plan_fake_data_idea_05.md`](../../.ignore/implementation/plan_fake_data_idea_05.md)

## Gate (declared)

*PCA headroom >= 1 % over SAH (audit), then a trained PCA predictor clearing mean eta >= 0.85 on all 3 seeds x 2 splits.*

- **G1** is the mean per-view family-4 headroom over SAH, measured from the `.nospfam` sidecar. It is decided in `reaudit`; below 1 % the flow ends with FAIL.
- **G2** is `meanEta` from `nosp_pred_eval`: the per-view mean η against the family-4 oracle, computed from the rebuilt and traced tree of the model's own ONNX predictions. Every seed × split must reach it.
- The word "all" was added on 2026-10-15 to make the quantifier explicit (GateSpec C4). The meaning is unchanged: the old text "on 3 seeds x 2 splits" already meant all six runs.

## Run

```
run_all.bat [--quick] [--dataset P]
```

The stages are the shared root-split flow in [`_shared/family_root.py`](../_shared/family_root.py); the frame-stability line is idea 05's audit extra.

| # | Stage | What it does |
|---|---|---|
| 1 | dataset | `nosp_datagen --families pca` (multi-distance bunny + `PATH.nospfam`) |
| 2 | audit | family-4 oracle headroom vs SAH, per shell; frame stability recomputed from the mesh → `02_audit/pca_audit.md` |
| 3 | reaudit | G1 go/no-go |
| 4 | train | MLP (10D pose: direction, log-distance, rot-6D) → 3 axis logits + 3 offsets; CE + MSE; 3 seeds × {interleaved, cap_holdout}; ONNX stamped with the dataset sha |
| 5 | predict | runs each ONNX on its split's held-out views → CSV v1 |
| 6 | eval | `nosp_pred_eval` (rebuild + trace) per seed × split |
| 7 | baselines | the best constant (pcaAxis, t) on the train views, scored the same way |
| 8 | summary | `08_summary/gate_summary.md`: meanEta (gate), etaPooled, costRatio, oracleCostRatio, population (b), model vs best constant |

## Full-run result (2026-10-15)

Data: 6000 views (1000 directions × 6 distance shells, 64×64 rays), `bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8_fam-pca.nospds`.

- **G1 (mean per-view PCA headroom over SAH):** −2.052 %, required ≥ 1 %, so **FAIL**. The pooled value is −3.061 %.
- **Axis family on the same views:** +1.231 % mean. The PCA oracle beats the axis oracle on 27/6000 views.
- **Per shell:** the PCA headroom is negative on shells 0–4 (−2.95 … −0.50 %) and +0.33 % on the farthest shell.
- **Frame stability:** 0.1751. The bunny's principal frame is well separated, so instability is not the cause.

## Quick-run observations (2026-10-15, smoke only, never a result)

- On 240 views (40 × 6 shells, 16 rays), the family-4 oracle is costlier than SAH on average. Mean headroom is −0.142 % and pooled headroom −2.19 %, while the axis oracle reaches +3.72 %. The quick run therefore ends at G1 with FAIL.
- When the oracle is costlier than SAH, η's denominator is ≤ 0 and η stops measuring quality. The summary prints a warning in that case.
