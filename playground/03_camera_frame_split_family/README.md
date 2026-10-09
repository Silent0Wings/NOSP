# 03_camera_frame_split_family

**Status: RUNNABLE — pipeline stages 1-6 fully implemented.**

**Idea:** Score planes whose normals are the camera's **right** (screen left|right), **up** (screen top|bottom) and **forward** (depth) vectors, 3 × 25 offsets over the centroid range.

- todo.md entry: `camera-frame-split-family`
- Plan: [`.ignore/implementation/plan_camera_frame_split_family.md`](../../.ignore/implementation/plan_camera_frame_split_family.md)

## Run

```
run_all.bat [--quick] [--dataset P]
```

| Step | Status |
|---|---|
| 1. dataset (multi-distance bunny) | implemented |
| 2. camera-frame headroom audit | implemented → `02_audit/camera_frame_audit.md` |
| 3. re-audit, go/no-go | implemented → `03_reaudit/reaudit_report.md` |
| 4. train camera-frame predictor (3 seeds x 2 splits) | implemented → `04_train/` |
| 5. M2-style eval gate | implemented → `05_eval/` |
| 6. summary & verdict | implemented → `06_summary/m2_gate_summary.md` |
