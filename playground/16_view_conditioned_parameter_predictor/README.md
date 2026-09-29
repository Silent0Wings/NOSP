# 16_view_conditioned_parameter_predictor

**Status: IMPLEMENTED & READY**

**Idea:** Implement neural parameter proposal network predicting oriented split parameters wrapped around deterministic C++ partition builder

- **todo.md entry:** `view-conditioned-parameter-predictor`
- **Plan:** `.ignore/implementation/plan_view_conditioned_parameter_predictor.md`
- **Spec:** `.ignore/Spatial partitioning/view_conditioned_parameter_predictor.md`

## Gate

> **Gate:** NOSP-oriented beats AA-SAH and PCA (mean cost ratio <= 1.00), inference latency < 0.1 ms (100 µs), and continuous view-smoothness regularized.

## 5-Baseline Traversal Comparison (§6 of Spec)
1. **Axis-Aligned SAH (AA-SAH):** Standard static axis-aligned surface area heuristic.
2. **Spatial Median Split:** Cut along largest spatial dimension.
3. **PCA-Oriented Split:** Dominant eigenvector alignment via $\mathcal{O}(N)$ cyclic Jacobi covariance solve.
4. **Exhaustive Angular Search (Oracle):** Offline sweep across 24 hemisphere icosphere normals $\times$ offsets.
5. **NOSP Neural Parameter Proposal:** Real-time multi-head inference predicting $(\mathbf{n}, d, p_{\text{split}})$ in $< 0.1\text{ ms}$.

## Layout

```
run_all.bat          A-to-Z entry point
scripts/run_flow.py  the flow: dataset -> geometry_features -> train_proposal -> export_onnx -> eval_baselines -> verdict
reports/             results & five_baseline_report.md
```
