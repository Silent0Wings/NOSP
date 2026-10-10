# Plan: Rebuild idea 02 (view-depth shift) on measured data

- **Feature:** `fake-data-idea-02` (also the model-side plan of `view-depth-shift-predictor`, whose entry said "plan: not yet written")
- **Plan Status:** 🟡 Planned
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
