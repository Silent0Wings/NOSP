# 02 — View-depth shift model

**Status: FAIL (full run 2026-10-15, measured): G1 not met; the flow stops before training.** Output: `playground/_output/02_view_depth_shift/full/`.

**Idea:** one split plane that always faces the camera (normal = view direction). The model predicts a single number: how far that plane sits from the camera.

- todo.md entries: `view-depth-shift-predictor`, `view-depth-camera-to-object-slide`, `fake-data-idea-02`
- Plans: [`plan_view_depth_camera_to_object_slide.md`](../../.ignore/implementation/plan_view_depth_camera_to_object_slide.md) (data side), [`plan_fake_data_idea_02.md`](../../.ignore/implementation/plan_fake_data_idea_02.md) (flow)

## Gate (declared)

*wide-band view-depth headroom >= 1 % over SAH (audit), then a trained depth-shift model beating SAH and the best constant shift on all 3 seeds x 2 splits.*

- **G1** is the mean per-view headroom of the best camera-to-far station over SAH. Degenerate (one-sided) stations are never the oracle.
- **G2:** on every seed × split, the model's measured per-view mean C/C_SAH must be < 1 **and** below the best constant shift's mean on the same held-out views. η is reported, not gated.
- "x 2 splits" and "all" were added on 2026-10-15. The plan already reads G2 per seed × split, and the GateSpec check (C4) needs the quantifier and unit spelled out. Owner to confirm.

## Run

```
run_all.bat [--quick] [--dataset P]
```

| # | Stage | What it does |
|---|---|---|
| 1 | dataset | `nosp_datagen --families view_depth --view-depth-range camera_to_far --view-depth-steps 64` |
| 2 | precheck | narrow-band (19-step) stored headroom, for reference; checks that the dense mode is present |
| 3 | audit | G1 from the 64-station sidecar, per shell; share of degenerate stations |
| 4 | reaudit | G1 go/no-go |
| 5 | train | MLP pose → r = bestDistance / \|camera − AABB centre\| (smooth-L1), 3 seeds × {interleaved, cap_holdout}; ONNX |
| 6 | predict | ONNX on held-out views; distance = r × \|camera − centre\| per view |
| 7 | eval | `nosp_pred_eval` (family 1, dense mode read from the provenance token) |
| 8 | baselines | the best constant r out of 41 candidates. Each candidate is scored on the train views by `nosp_pred_eval`; the winner is then scored on the held-out views |
| 9 | summary | `09_summary/gate_summary.md` |

The target is r rather than the plan's tObject. The decoder must turn the prediction back into a distance, and tObject needs each view's zNear and zFar, which depend on the camera's look direction. r needs only the pose and the provenance AABB.

## Full-run result (2026-10-15)

Data: 6000 views (1000 directions × 6 distance shells, 64×64 rays), camera-to-far mode with 64 stations.

- **G1 (mean per-view headroom of the best camera-to-far station over SAH):** −2.244 %, required ≥ 1 %, so **FAIL**. The pooled value is −2.595 %.
- **Narrow 19-step band (stored label):** mean −2.728 %. Widening the slide to the full camera-to-far range gains 0.48 points and stays negative.
- **Axis family on the same views:** +1.231 % mean. The view-depth oracle beats it on 44/6000 views.
- **Degenerate stations:** 77.8 % are one-sided, kept as +inf and never the oracle.

## Quick-run observations (2026-10-15, smoke only, never a result)

- 240 views: G1 FAIL. Mean headroom of the best camera-to-far station is −0.919 % (pooled −1.725 %); the narrow band's stored mean is −1.029 %. The axis oracle reaches +3.72 %, and the view-depth oracle beats it on only 5/240 views. 77.8 % of stations are one-sided.
- The post-G1 stages run (`--only`). Many predictions land on one-sided stations and are scored as the SAH fallback (ratio exactly 1).
