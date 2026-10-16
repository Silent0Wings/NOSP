# 03_camera_frame_split_family

**Status: FAIL (full run 2026-10-15, measured): G1 not met; the flow stops before training.** Output: `playground/_output/03_camera_frame_split_family/full/` (verdict.json, `02_audit/camera_frame_audit.md`). The stage folders `04_train` … `06_summary` in that directory are leftovers of the voided 2026-10-10 runs, not of this run.

**Idea:** Score root planes along the camera's right / up / forward axes (family 2: 3 × 25 offsets), and train a pose → (subFamily, t) predictor.

- todo.md entries: `camera-frame-split-family`, `fake-data-idea-03`
- Plan: [`plan_fake_data_idea_03.md`](../../.ignore/implementation/plan_fake_data_idea_03.md)

## Gate (declared)

*camera-frame headroom >= 1 % over SAH (audit), then a trained camera-frame predictor clearing mean eta >= 0.85 on all 3 seeds x 2 splits.*

- **G1** is the mean per-view family-2 headroom over SAH, measured from the `.nospfam` sidecar. It is decided in `reaudit`.
- **G2** is `meanEta` from `nosp_pred_eval` against the family-2 oracle. The tool rebuilds the camera basis from each view's pose, then rebuilds and traces the model's own predicted plane. Every seed × split must reach it.
- The word "all" was added on 2026-10-15 for the GateSpec quantifier check (C4); the meaning is unchanged.

## Run

```
run_all.bat [--quick] [--dataset P]
```

The stages are the shared root-split flow in [`_shared/family_root.py`](../_shared/family_root.py):

1. **dataset:** `nosp_datagen --families camera_frame`
2. **audit:** G1, broken down per shell
3. **reaudit:** G1 go/no-go
4. **train:** an MLP with 3 normal logits plus 3 offsets, for 3 seeds × {interleaved, cap_holdout}; exported to ONNX
5. **predict:** runs each ONNX on its split's held-out views
6. **eval:** `nosp_pred_eval`
7. **baselines:** the best constant (subFamily, t) chosen on the train views
8. **summary:** `08_summary/gate_summary.md`

## Full-run result (2026-10-15)

Data: 6000 views (1000 directions × 6 distance shells, 64×64 rays).

- **G1 (mean per-view camera-frame headroom over SAH):** −0.812 %, required ≥ 1 %, so **FAIL**. The pooled value is −1.385 %, so both readings fail.
- **Axis family on the same views:** +1.231 % mean. The camera-frame oracle beats the axis oracle on 254/6000 views.

## Quick-run observations (2026-10-15, smoke only, never a result)

- On 240 views, G1 passes under its mean reading (mean headroom +1.266 %). The pooled headroom is −0.333 %, so **the choice between the mean and the pooled reading decides G1 here**. The owner chose the mean reading (2026-10-15); at full scale both readings fail anyway.
- The 5-epoch quick models reach meanEta between −1.29 and −0.86. All of them are costlier than the best constant (normal 2 = forward, t 0.70).
