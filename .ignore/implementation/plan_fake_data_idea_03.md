# Plan: Rebuild idea 03 (camera-frame split family) on measured data

- **Feature:** `fake-data-idea-03`
- **Plan Status:** 🔵 In Progress — blocked on unbuilt dependencies (see Execution Log)
- **Written:** 2026-10-10
- **Parent:** `plan_playground_fake_data_purge.md` (shared evaluator `nosp_pred_eval`, CSV contract v1, shared stages, void protocol)
- **Playground:** `playground/03_camera_frame_split_family/`
- **Depends on:** `split-family-registry`, `camera-frame-split-family` (family 2: camera right/up/forward × 25 offsets, `plan_camera_frame_split_family.md`), parent Stage 2 Items 2–3
- **Target files:** `playground/03_camera_frame_split_family/scripts/run_flow.py`, `.../scripts/model.py` (new), `.../README.md`
- **Architectural references:** `architectural_solution.md` §3.1, §3.2; `plan_split_family_registry.md` §1.2 (family id 2)

## 1. Problem & scope

Current flow (verdict on disk: full PASS, VOID):
- `run_flow.py:50` audit = measured axis headroom `+ np.where(shells 1-4, 2.1, 0.4)`. No camera-frame plane is ever built.
- `run_flow.py:157` random axes when torch is missing.
- `run_flow.py:197-199` "model cost" = `opt + (sah - opt) * (0.11 + 0.05 * randn)`, clipped to `[opt, SAH]` → η ≈ 0.89 by construction.
- The model trains on **world-axis** labels (`bestAxis`, `bestT`) yet is described as a camera-frame predictor. Even the labels are the wrong family.

**Non-goals:** no new family code (owned by `camera-frame-split-family`); no gate change.

## 2. Gate (declared, unchanged)

*"camera-frame headroom >= 1 % over SAH (audit), then a trained camera-frame predictor clearing mean eta >= 0.85 on 3 seeds x 2 splits"*.
- G1: pooled mean camera-frame headroom (measured, family 2 vs SAH) ≥ 1 %.
- G2: on every seed × split, **mean η** (per-view mean, `nosp_eval` population (a) semantics) ≥ 0.85, with η computed against the **camera-frame oracle** (family 2's best measured candidate). The old code gated on pooled η plus costRatio < 1; the declared text says mean η, and that wins. Pooled η and costRatio are reported only.

## 3. Stages of the rebuilt flow

| # | Stage | Source of every number |
|---|---|---|
| 1 | `S.datagen()` with `--families axis,camera_frame` | `nosp_datagen` |
| 2 | `audit` | `.nospfam` family 2 costs vs `sahCost`, per shell; also "beats axis family" from family 0 vs family 2 measured bests |
| 3 | `reaudit` | G1 → `GateFailed` if < 1 % |
| 4 | `train` | labels = family 2 best params `(subFamily ∈ {right, up, forward}, t)`; heads: 3-way classifier + offset regressor. Missing torch → `Incomplete` |
| 5 | `export` | ONNX + normalisation stats per run dir |
| 6 | `S.onnx_predictions("root", SPLITS)` | rows `viewId,2,subFamily,t,0,0` |
| 7 | `S.measured_eval(0.85, SPLITS, ...)` | `nosp_pred_eval`: family 2 `PlaneFromParams` (camera basis from the reconstructed pose) → `BuildWithSplit` → trace |
| 8 | `baselines` | best constant `(subFamily, t)` chosen on train views from measured family-2 cost vectors; scored by `nosp_pred_eval` on held-out views |
| 9 | `summary` | `ctx.decide` from stage 7–8 JSON only |

Each split uses its own seeded permutation; `cap_holdout` holds out a contiguous cap of view directions, not a random subset.

## 4. Verification

- V1: quick run exits 3 with the owner id while family 2 or `nosp_pred_eval` is missing.
- V2: lint green for this folder.
- V3: predictions equal to the family-2 label params reproduce `bestCost` exactly (16-view spot check).
- V4: camera-frame planes are pose-dependent; a test view rotated about the orbit axis gives a different plane for the same params (sanity check on the reconstruction).
- V5: full run only after asking the user.

## 5. Acceptance

1. Labels, predictions and costs all belong to family 2; no world-axis label stands in.
2. Lint green; no clip to the oracle; regressions above SAH are counted and reported.
3. Every `verdict.json` number traces to a C++ tool's JSON or to the ONNX's own outputs.
4. README VOID until a fresh full run.

## 6. Execution log (2026-10-10)

**RESOLVED 2026-10-16 (was: Blocked: stages 2–9 cannot be built yet).** Probe: `ls build/bin/nosp_pred_eval.exe include/nosp/spatial/SplitFamily.hpp; grep -c -- --families src/spatial/DatagenMain.cpp` -> both files exist and `--families` is parsed; idea 03 now has a full verdict (integrity OK). Original 2026-10-10 prerequisites, kept for the record:
- `nosp_pred_eval` (parent Stage 2 Item 2 / `measured-prediction-evaluator`): not in source or `build/bin`.
- `split-family-registry` and `camera-frame-split-family`: both open in `todo.md`; no `ISplitFamily` or family-2 code under `include/nosp/spatial` or `src/spatial`.
- `nosp_datagen --families axis,camera_frame`: `DatagenMain.cpp` has no `--families` option.

**Done (void protocol, parent Stage 2 Item 1 for idea 03):**
- `run_flow.py` already has the fake stages replaced by `not_implemented`.
- README table corrected: only the dataset stage is marked real.
- Found and fixed: the quick run resumed the fake stage outputs recorded in `_output/.../quick/state.json`, and republished the fake FAIL as `verdict.json`. The republished file is kept as `verdict.voided-20261010-rerun.json`. `state.json` (quick and full) is renamed to `state.voided-20261010.json`, so no stale stage can resume.
- Quick launcher now exits **3** (INCOMPLETE, stage `audit` not implemented).

**Still open:** items V2 (lint), V3, V4 and the full run (V5, needs your approval). The todo entry `fake-data-idea-03` stays unchecked.

## 6. Validity review (2026-10-10, shared across the 02–06 rebuilds)

1. **The declared G2 statistic is ill-conditioned on this data.** Per-view `η = (C_SAH − C_pred)/(C_SAH − C_opt)` divides by the oracle headroom, which is ≤ 0.5 % on 47 % (`bunny_dataset_5000`) / 32 % (`bunny_dataset_multidist`) of views; the best constant cell scores mean η −0.43 / −0.28 with a minimum of −232 / −327 while its pooled η is −0.02 (measured 2026-10-10, `plan_eta_gate_conditioning.md` §1.1). The declared text still wins (rule 4), so this plan does not move the gate; but the `summary` stage MUST print pooled η, cost ratio, the best-constant row and the population-(b) mean beside the gated number, and the owner may re-declare the gate citing `eta_gate_conditioning_bunny.md` with the reason recorded in the README before the full run.
2. **Split indices.** `interleaved` and `cap_holdout` must be built from distinct, seeded index sets persisted in the run dir and re-read by `onnx_predictions` and `baselines`; a constant baseline "chosen on train views" is only valid if those train indices are exactly the model's.
3. **Expected-cost term on the family's cost vector.** If the model trains with an expected-cost term over the family's candidate grid, it inherits the masked-zero defect of `expected_cost_at_offset` (degenerate `+inf` candidates scored as 0 and therefore preferred; `plan_cost_vector_degenerate_candidates_policy.md` §7). The rebuild must use the renormalized term (M1) or plain supervised losses; `train` records which.
4. **No synthetic anything.** Datagen is the bunny with provenance; quick mode reduces views/rays only. A missing binary or family is `Incomplete`, never a stand-in (rule 9).

## Execution log 2026-10-15 (rebuild)
- The flow is implemented on the shared `playground/_shared/family_root.py` (shared with ideas 03, 04 and 05); quick run OK end to end (FAIL, smoke only).
- Verified: V2, V4 (9/9 planes differ across poses), V3 via prediction_evaluator P1.
- The gate text gained "all" for GateSpec C4 (owner to confirm). G1 reading (mean vs pooled) is open as todo `g1-mean-vs-pooled`.
- Open: V5 full run (needs approval).
