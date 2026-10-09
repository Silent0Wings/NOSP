# 02 — View-depth shift model

**Status: OPEN — steps 1-2 implemented; `run_all.bat` exits 3 (INCOMPLETE) after them.**

**Idea:** one split plane that always faces the camera (normal = view
direction). The model predicts a single number: how far that plane slides
toward or away from the camera.

## Run

```
run_all.bat [--quick] [--dataset P]
```

| Step | Status |
|---|---|
| 1. dataset (multi-distance bunny) | implemented |
| 2. pre-check of the EXISTING narrow-band view-depth labels | implemented → `reports/precheck_narrow_band.md` |
| 3. wide camera-to-object sweep (`plan_view_depth_camera_to_object_slide.md`) | not implemented |
| 4. re-audit, go/no-go | not implemented |
| 5. train `depth_head`, 3 seeds + kNN baseline | not implemented |
| 6. M2-style eval gate | not implemented |

## Known so far

The existing labels only sweep inside the object's own depth extent (19
stations) and never sample the camera-to-object gap. Measured on the full
datasets: mean headroom **−4.43 %** (single distance) and **−2.73 %**
(multi-distance) vs SAH — worse than SAH on average. Step 3 decides whether
the idea has headroom at all; training waits for it.

Lead, not a result: a 240-view smoke run showed positive narrow-band
headroom on the far shells (2×, 4×). Check on the full dataset before using it.

- todo.md entries: `view-depth-shift-predictor`, `view-depth-camera-to-object-slide`
- Plan: `.ignore/implementation/plan_view_depth_camera_to_object_slide.md` (data side); model-side plan not written yet
