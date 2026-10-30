# 16_view_conditioned_parameter_predictor

**Status: REBUILT, NOT YET RUN (2026-10-30).** The flow now runs on the bunny with measured costs (family-3 labels from `nosp_datagen --families free_oriented`, every cost from `nosp_pred_eval`). The earlier PASS (hand formula on a generated 400-point cloud) stays void; see `audits/audit_20261010-154335_Playground_Rule9_Ideas_09_17.md`. No full verdict exists until `run_all.bat` is run. The median baseline is `not_implemented` (reason in the report); the exported ONNX stays under `playground/_output` and never overwrites `assets/neural/`.

**Idea:** Implement neural parameter proposal network predicting oriented split parameters wrapped around deterministic C++ partition builder

- **todo.md entry:** `view-conditioned-parameter-predictor`
- **Plan:** `.ignore/implementation/plan_view_conditioned_parameter_predictor.md`
- **Spec:** `.ignore/Spatial partitioning/view_conditioned_parameter_predictor.md`

## Gate

> **Gate:** NOSP-oriented beats AA-SAH and PCA (pooled cost ratio <= 1.00) on the bunny, with the predicted normal snapped to the 21 family-3 icosphere normals; inference latency < 0.1 ms (100 us, onnxruntime batch 1); and view-smoothness regularized (training property, not measured).

## 5-Baseline Traversal Comparison (§6 of Spec)
1. **Axis-Aligned SAH (AA-SAH):** Standard static axis-aligned surface area heuristic.
2. **Spatial Median Split:** Cut along largest spatial dimension.
3. **PCA-Oriented Split:** Dominant eigenvector alignment via $\mathcal{O}(N)$ cyclic Jacobi covariance solve.
4. **Exhaustive Angular Search (Oracle):** Offline sweep across 24 hemisphere icosphere normals $\times$ offsets.
5. **NOSP Neural Parameter Proposal:** Real-time multi-head inference predicting $(\mathbf{n}, d, p_{\text{split}})$ in $< 0.1\text{ ms}$.

## Layout

```
run_all.bat          A-to-Z entry point
scripts/run_flow.py  the flow: dataset -> pca_dataset -> geometry_features -> train_proposal -> export_onnx -> predict -> eval -> eval_baselines -> verdict
scripts/oriented_bunny.py  pure pieces (icosphere normals, snapping, features, targets, training); tests in tests/
(outputs)            results & five_baseline_report.md in playground/_output/16_view_conditioned_parameter_predictor/<mode>/ (not in the code folder)
```
