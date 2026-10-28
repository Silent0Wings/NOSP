# 16_view_conditioned_parameter_predictor

**Status: VOID (fake data, PLAYGROUND_RULES.md rule 9) — verdict withdrawn 2026-10-10; see `audits/audit_20261010-154335_Playground_Rule9_Ideas_09_17.md`.** Its PASS came from a hand-written cost formula (`occlusion_benefit = 1 - 0.25 cos`) on a generated 400-point cloud: no tree built, no ray traced, not the bunny. The dataset and baseline-evaluation stages are now `not_implemented`; the flow ends INCOMPLETE (exit 3).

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
(outputs)            results & five_baseline_report.md in playground/_output/16_view_conditioned_parameter_predictor/<mode>/ (not in the code folder)
```
