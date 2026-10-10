# 03_camera_frame_split_family

**Status: VOID (fake data, PLAYGROUND_RULES.md rule 9) — verdict withdrawn 2026-10-10; rebuild: plan_fake_data_idea_03.md**

**Idea:** Score planes whose normals are the camera's **right** (screen left|right), **up** (screen top|bottom) and **forward** (depth) vectors, 3 × 25 offsets over the centroid range.

- todo.md entry: `camera-frame-split-family`
- Plan: [`.ignore/implementation/plan_camera_frame_split_family.md`](../../.ignore/implementation/plan_camera_frame_split_family.md)

## Run

```
run_all.bat [--quick] [--dataset P]
```

| Step | Status |
|---|---|
Only the dataset stage is real. The other five stages are `not_implemented` and end the run INCOMPLETE (exit 3). The earlier PASS/FAIL verdicts were computed from invented costs; they are kept as `verdict.voided-20261010*.json` and must not be cited.

| Step | Status |
|---|---|
| 1. dataset (multi-distance bunny) | real (shared cache) |
| 2. camera-frame headroom audit | NOT IMPLEMENTED — needs `camera-frame-split-family` and `nosp_datagen --families` |
| 3. re-audit, go/no-go | NOT IMPLEMENTED |
| 4. train camera-frame predictor (3 seeds x 2 splits) | NOT IMPLEMENTED — needs the ONNX export and `nosp_pred_eval` |
| 5. M2-style eval gate | NOT IMPLEMENTED — needs `nosp_pred_eval` |
| 6. summary & verdict | NOT IMPLEMENTED |
