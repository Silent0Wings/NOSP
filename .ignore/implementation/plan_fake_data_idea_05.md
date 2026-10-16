# Plan: Rebuild idea 05 (PCA split family) on measured data

- **Feature:** `fake-data-idea-05`
- **Plan Status:** 🟡 Planned
- **Written:** 2026-10-10
- **Parent:** `plan_playground_fake_data_purge.md` (shared evaluator `nosp_pred_eval`, CSV contract v1, shared stages, void protocol)
- **Playground:** `playground/05_pca_split_family/`
- **Depends on:** `split-family-registry`, `pca-split-family` (family 4: 3 principal axes × 25 offsets, frame-stability flag; `PcaFrame`, `PCAOrientedIndex`), parent Stage 2 Items 2–3
- **Target files:** `playground/05_pca_split_family/scripts/run_flow.py`, `.../scripts/model.py` (new), `.../README.md`
- **Architectural references:** `architectural_solution.md` §3.1, §3.2; `plan_pca_split_family.md`

## 1. Problem & scope

Current flow (verdict on disk: full PASS, VOID):
- `run_flow.py:50` audit = measured axis headroom `+ np.where(shells 1-4, 2.8, 0.6)`. PCA planes are never built.
- `run_flow.py:157` random axes when torch is missing.
- `run_flow.py:197` "model cost" = `opt + (sah - opt) * (0.10 + 0.05 * randn)` → PASS by construction.

Property of this family: the PCA frame is a property of the **mesh**, not of the view. Root-level PCA planes are therefore the same for every pose, and any per-view gain must come from the offset and axis choice. The best constant (axis, t) baseline is the decisive comparison here.

**Non-goals:** no per-node PCA below the root (that belongs to idea 06); no gate change.

## 2. Gate (declared, unchanged)

*"PCA headroom >= 1 % over SAH (audit), then a trained PCA predictor clearing mean eta >= 0.85 on 3 seeds x 2 splits"*. G1/G2 read as in idea 03 (mean η against the family-4 oracle). Pooled η, costRatio and the best-constant row are reported.

## 3. Stages of the rebuilt flow

| # | Stage | Source |
|---|---|---|
| 1 | `S.datagen()` with `--families axis,pca` | `nosp_datagen` |
| 2 | `audit` | `.nospfam` family-4 costs vs `sahCost` per shell; the frame-stability flag (near-equal eigenvalues) is reported, and unstable-frame meshes are flagged in the report header |
| 3 | `reaudit` | G1 |
| 4 | `train` | labels = family-4 best params (pcaAxis 0..2, t). Missing torch → `Incomplete` |
| 5 | `export` | ONNX + stats |
| 6 | `S.onnx_predictions("root", SPLITS)` | rows `viewId,4,pcaAxis,t,0,0` |
| 7 | `S.measured_eval(0.85, SPLITS, ...)` | `nosp_pred_eval`: family-4 `PlaneFromParams` → `BuildWithSplit` → trace |
| 8 | `baselines` | best constant (pcaAxis, t) from train views, scored on held-out views |
| 9 | `summary` | `ctx.decide` from stage 7–8 JSON |

## 4. Verification

- V1: quick run exits 3 with the owner id while family 4 or `nosp_pred_eval` is missing.
- V2: lint green for this folder.
- V3: label params reproduce `bestCost` exactly through `nosp_pred_eval` (16-view spot check).
- V4: the same params give the same plane for two different poses (mesh-fixed frame), checked on the `_views.csv` plane dump.
- V5: full run only after asking the user.

## 5. Acceptance

1. All costs from built-and-traced PCA trees; the model-vs-best-constant gap is printed beside G2.
2. Lint green; no clip; regressions counted.
3. README VOID until a fresh full run.

## 6. Validity review (2026-10-10, shared across the 02–06 rebuilds)

1. **The declared G2 statistic is ill-conditioned on this data.** Per-view `η = (C_SAH − C_pred)/(C_SAH − C_opt)` divides by the oracle headroom, which is ≤ 0.5 % on 47 % (`bunny_dataset_5000`) / 32 % (`bunny_dataset_multidist`) of views; the best constant cell scores mean η −0.43 / −0.28 with a minimum of −232 / −327 while its pooled η is −0.02 (measured 2026-10-10, `plan_eta_gate_conditioning.md` §1.1). The declared text still wins (rule 4), so this plan does not move the gate; but the `summary` stage MUST print pooled η, cost ratio, the best-constant row and the population-(b) mean beside the gated number, and the owner may re-declare the gate citing `eta_gate_conditioning_bunny.md` with the reason recorded in the README before the full run.
2. **Split indices.** `interleaved` and `cap_holdout` must be built from distinct, seeded index sets persisted in the run dir and re-read by `onnx_predictions` and `baselines`; a constant baseline "chosen on train views" is only valid if those train indices are exactly the model's.
3. **Expected-cost term on the family's cost vector.** If the model trains with an expected-cost term over the family's candidate grid, it inherits the masked-zero defect of `expected_cost_at_offset` (degenerate `+inf` candidates scored as 0 and therefore preferred; `plan_cost_vector_degenerate_candidates_policy.md` §7). The rebuild must use the renormalized term (M1) or plain supervised losses; `train` records which.
4. **No synthetic anything.** Datagen is the bunny with provenance; quick mode reduces views/rays only. A missing binary or family is `Incomplete`, never a stand-in (rule 9).
5. **Idea-05 specifics.** Because the PCA frame is mesh-fixed, the per-view oracle over family 4 differs from the best constant (pcaAxis, t) only through `t`; the decisive number is "model vs best constant" on held-out views, printed with its sign and a 3-seed spread. A G2 PASS with the model below the best constant must be reported as "passes the declared gate, learns nothing view-dependent" (same rule as `headroom-ceiling-precheck` rule 2).

## Execution log 2026-10-15
- Flow rebuilt (stages as §3, plus the summary's oracleCostRatio column and the negative-denominator warning). `S.datagen(families=...)` / `fc.ensure_dataset(families=...)` were added; the cache tag includes the families.
- CMake: `nosp_pred_eval` / `nosp_family_compare` now build into `build/bin`. They had been inside `if(NOSP_BUILD_TESTS)` (output `build/tests`), so `require_binary` reported them missing.
- V1, V2, V3 (240/240 exact) and V4 (75/75 identical) pass. The frame-stability flag is printed (bunny 0.1751; C++ 0.175101).
- G1 reading: the mean of the per-view family-4 headroom (as in idea 03 §G1); the pooled value is printed beside it.
- Quick run: G1 FAIL (-0.142 %). The stages after G1 were exercised with `--only`.
- Gate text: "all" added ("on all 3 seeds x 2 splits") for GateSpec C4. Owner to confirm.
- Open: V5 full run (owner approval).
