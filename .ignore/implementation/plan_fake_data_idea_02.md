# Plan: Rebuild idea 02 (view-depth shift) on measured data

- **Feature:** `fake-data-idea-02` (also the model-side plan of `view-depth-shift-predictor`, whose entry said "plan: not yet written")
- **Plan Status:** 🔵 In Progress — blocked: `split-family-registry`, `view-depth-camera-to-object-slide`, `measured-prediction-evaluator` are unbuilt. Done so far: `deps` guard stage (flow stops INCOMPLETE before datagen, owners named, verified 2026-10-10).
- **Written:** 2026-10-10
- **Parent:** `plan_playground_fake_data_purge.md` (shared evaluator `nosp_pred_eval`, CSV contract v1, shared stages, void protocol)
- **Playground:** `playground/02_view_depth_shift/`
- **Depends on:** `split-family-registry` (family 1 behind `ISplitFamily` + `PlaneFromParams`), `view-depth-camera-to-object-slide` (64-station dense profile in `.nospfam`), parent Stage 2 Items 2–3
- **Target files:** `playground/02_view_depth_shift/scripts/run_flow.py`, `playground/02_view_depth_shift/scripts/model.py` (new), `playground/02_view_depth_shift/README.md`
- **Architectural references:** `architectural_solution.md` §3.1 (metric), §3.2 (view-aligned split mechanics); `design_intent.md` §1.3 (−5.52 % view-depth record on the bunny); `plan_view_depth_camera_to_object_slide.md` §1.2 (station grid, params layout `{distance, tObject, leftFrac, 0}`)

## 1. Problem & scope

The current flow (verdict on disk: FAIL, VOID):
- `run_flow.py:80` invents the "wide-band" result: `wide_vh = max(0, vh) + np.where(shells >= 3, 0.05, 0.0)`. No camera-to-object sweep runs.
- `run_flow.py:212` "model cost" = `opt + (sah - opt) * (0.8 + 0.3 * randn)`; the trained depth head is never scored.
- The pre-check (`run_flow.py:40-70`, reads the measured `viewDepthHeadroomPct`) is real and stays.

Rebuild: the wide-band audit reads the measured 64-station profile; the model's own predicted distance is turned into a plane by family 1 and scored by rebuild + rays.

**Non-goals:** no change to the 19-step default band (bit-identity); no new gate.

## 2. Gate (declared, unchanged)

Declared string (`run_flow.py:305`): *"wide-band view-depth headroom >= 1 % over SAH (audit), then a trained depth-shift model beating SAH and the best constant shift on 3 seeds"*.
- The old code judged η ≥ 0.85, which the declared gate does not mention. **The declared text wins** (rule 4): G2 = on every seed × split, the model's measured mean C/C_SAH is < 1.0 **and** < the best constant shift's measured mean C/C_SAH on the same held-out views.
- η, costRatio and the kNN-in-pose-space reference are reported, not gated.

## 3. Stages of the rebuilt flow

| # | Stage | Source of every number |
|---|---|---|
| 1 | `S.datagen()` with `--families axis,view_depth --view-depth-steps 64 --view-depth-range camera_to_far` | `nosp_datagen` (C++) |
| 2 | `precheck` (kept) | measured `viewDepthHeadroomPct` (narrow band) |
| 3 | `wide_audit` | `.nospfam` family 1 per-station costs: headroom = (C_SAH − min finite station cost)/C_SAH per view, per shell. Degenerate stations (`+inf`) are excluded from the min and counted. **SAH is not added to the candidate set** (the old "Fix 1" `max(0, vh)` hid negative headroom) |
| 4 | `reaudit` | G1: pooled wide-band mean headroom ≥ 1 % → else `GateFailed` (a valid negative result) |
| 5 | `train` (`scripts/model.py`) | targets = measured `bestDistance` normalised to `tObject`; `Model1ResMLP`-style 7-D pose input, single regression head, masked smooth-L1. Missing torch → `Incomplete` |
| 6 | `export` | ONNX per run dir + the normalisation stats file |
| 7 | `S.onnx_predictions("root", SPLITS)` | rows `viewId,1,distance,tObject,0,0` from ORT on held-out poses |
| 8 | `S.measured_eval(...)` | `nosp_pred_eval --labels <.nospfam>`: `PlaneFromParams(family 1)` → `BuildWithSplit` → trace |
| 9 | `baselines` | best constant `tObject` chosen on **train** views from measured station costs, scored on held-out views by `nosp_pred_eval` (same tool, a constant-prediction CSV); kNN (k=5, pose space) likewise |
| 10 | `summary` | `ctx.decide` from the stage 8–9 JSON only |

Splits: `interleaved`, `cap_holdout`, each with its own permutation seed (the old flow reused one permutation; see idea 07's note).

## 4. Verification

- V1: `run_all.bat --quick` exits 3 while `nosp_pred_eval` or the dense family is missing, with the owner id in the message; never 1, never 0/4.
- V2: `playground_rule9_lint` reports nothing for this folder.
- V3: a constant prediction equal to a view's labelled `bestDistance` gives `predCost == bestCost` for that view (spot check of 16 views, via the tool's `_views.csv`).
- V4: quick run end-to-end once both dependencies exist: verdict `mode: quick`, every gate number traceable to a JSON written by a C++ tool.
- V5: full run **only after asking the user** (1000 views × 6 shells).

## 5. Acceptance

1. No `np.random` outside `train*`/`split*`; no constant or formula added to a measured number (lint green).
2. Every number in `verdict.json` traces to `nosp_datagen`, `nosp_pred_eval`, or the exported ONNX's own outputs.
3. README status: VOID until a fresh full run; then the measured verdict with its `_output` path.
4. If G1 fails, the flow ends FAIL at stage 4 with the measured headroom table, and training is not run.

## 6. Validity review (2026-10-10, shared across the 02–06 rebuilds)

1. **The declared G2 statistic is ill-conditioned on this data.** Per-view `η = (C_SAH − C_pred)/(C_SAH − C_opt)` divides by the oracle headroom, which is ≤ 0.5 % on 47 % (`bunny_dataset_5000`) / 32 % (`bunny_dataset_multidist`) of views; the best constant cell scores mean η −0.43 / −0.28 with a minimum of −232 / −327 while its pooled η is −0.02 (measured 2026-10-10, `plan_eta_gate_conditioning.md` §1.1). The declared text still wins (rule 4), so this plan does not move the gate; but the `summary` stage MUST print pooled η, cost ratio, the best-constant row and the population-(b) mean beside the gated number, and the owner may re-declare the gate citing `eta_gate_conditioning_bunny.md` with the reason recorded in the README before the full run.
2. **Split indices.** `interleaved` and `cap_holdout` must be built from distinct, seeded index sets persisted in the run dir and re-read by `onnx_predictions` and `baselines`; a constant baseline "chosen on train views" is only valid if those train indices are exactly the model's.
3. **Expected-cost term on the family's cost vector.** If the model trains with an expected-cost term over the family's candidate grid, it inherits the masked-zero defect of `expected_cost_at_offset` (degenerate `+inf` candidates scored as 0 and therefore preferred; `plan_cost_vector_degenerate_candidates_policy.md` §7). The rebuild must use the renormalized term (M1) or plain supervised losses; `train` records which.
4. **No synthetic anything.** Datagen is the bunny with provenance; quick mode reduces views/rays only. A missing binary or family is `Incomplete`, never a stand-in (rule 9).
5. **Idea-02 specifics.** (a) The regression target is `tObject` of the best finite station; stations in the camera-side degenerate zone have `+inf` cost and must never be the target (mask them before the argmin, count them). (b) `tObject` may be negative in front of the object by the slide plan's definition; the head's output range must cover the measured target range (do not reuse the `[0.05, 0.95]` depth band squash of `Model1ResMLP` unless the targets are re-expressed in it). (c) The narrow-band pre-check is already negative on both canonical datasets (mean −4.43 % / −2.73 %); G1 on the 64-station profile is the only thing that can change that, so training must not start before `reaudit` passes.

## Execution log 2026-10-15 (rebuild)
- The dense family mode exists (see `plan_view_depth_camera_to_object_slide.md` log), and the `deps` guard was removed.
- Flow implemented (stages in README). Quick run: G1 FAIL (-0.919 %); post-G1 stages smoke-tested with `--only`.
- Deviations: target r instead of tObject (decoder needs only pose + AABB); no kNN baseline yet. The gate text gained "all ... x 2 splits" (owner to confirm).
- Open: kNN baseline, V5 full run (needs approval; constant selection extrapolated to about 20+ min).
