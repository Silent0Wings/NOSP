# Idea 185 summary (quick run): splat cutoff at matched quality

**Scope.** Bunny-derived splats at 256^2, fov 45 deg, one mesh. No claim about real captures. Counted tile keys only; no wall-clock claim from the renders.

**Verdict (gate A, deciding): FAIL. at least one network arm must satisfy frac_views_at_40db >= 0.99 and min_psnr_db >= 35 and key_reduction_vs_b0 >= 0.15 and beats_base_const >= 1 and beats_base_teleport >= 1 and beats_base_table >= 1: 0/2 pass**

## Network arms (gated)

| arm | views at 40 dB | min PSNR (dB) | key reduction vs b0 | fewer keys than base_const (5 %) | fewer keys than base_teleport (5 %) | fewer keys than base_table (5 %) | mean eta (reported) |
|---|---:|---:|---:|---|---|---|---:|
| model_scalar | 1.0000 | 200.000 | 0.0000 | no | no | no | 0.0000 |
| model_grid | 1.0000 | 200.000 | 0.0000 | no | no | no | 0.0000 |

## Baselines (same margin procedure, not gated)

| arm | views at 40 dB | min PSNR (dB) | key reduction vs b0 | mean eta |
|---|---:|---:|---:|---:|
| base_const | 1.0000 | 200.000 | 0.0000 | 0.0000 |
| base_teleport | 1.0000 | 200.000 | 0.0000 | 0.0000 |
| base_table | 1.0000 | 200.000 | 0.0000 | 0.0000 |

## Notes

- Test views: 4; polar cap test views: 1. Teleport partner and table use the same margin procedure as the model.
- Margins: {"model_scalar": 0.4583824872970581, "model_grid": 0.5375844240188599}. Calibration level 0.995.
- Chosen fit: fit_t0.60_s2.pt (lowest selection score: mean of clip(prediction + conformal margin at level 0.995, selection views only); ties: lower tau, then lower seed).
- ONNX parity max abs error 5.96e-08.
- Pose-table, ONNX per-pose CPU times: see 06_infer_cost/infer_cost.json (not gated).
- model_scalar: 1.0000 of the 1 polar-cap test views at 40 dB or more
- model_grid: 1.0000 of the 1 polar-cap test views at 40 dB or more
