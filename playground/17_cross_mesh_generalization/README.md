# 17_cross_mesh_generalization

**Status: CLOSED — Gate evaluated (Verdict: FAIL, Exit 4).**

**Idea:** Condition the neural spatial partition predictor on invariant geometry descriptors concatenated with camera viewpoint so that one model generalizes across multiple meshes.

- **Backlog entry:** `cross-mesh-generalization` in `.ignore/todo/todo.md` (§Phase 5)
- **Plan:** `.ignore/implementation/plan_cross_mesh_generalization.md`
- **Gate:** Mean LOMO efficiency ratio $\eta \ge 0.20$ and cost ratio $\le 1.05$ across 5 held-out meshes
- **Latest Full Result:** `FAIL` (mean $\eta = -13.7643$, pooled $\eta = -4.0758$, cost ratio $= 1.1916$, regression rate $= 81.8\%$)

---

## Architecture & Workflow

1. **Multi-Mesh Suite (5 geometries):**
   - `bunny`: canonical Stanford Bunny (`external/3d/bunny.obj.txt`)
   - `elongated_diagonal`: thin prism along $(1,0,1)$ diagonal (`assets/models/elongated_diagonal.obj.txt`)
   - `high_depth_complexity`: parallel stacked plates along $Y$ (`assets/models/high_depth_complexity.obj.txt`)
   - `curved_torus`: closed manifold ring (`assets/models/curved_torus.obj.txt`)
   - `ellipsoid_cluster`: triaxial anisotropic ellipsoid (`assets/models/ellipsoid_cluster.obj.txt`)

2. **Invariant Geometric Descriptors (8D):**
   - Extent aspect ratios: $\Delta y / \Delta x$, $\Delta z / \Delta x$
   - Compactness: $\text{Volume}_{\text{AABB}} / \text{Volume}_{\text{Sphere}}$
   - Normalized PCA eigenvalues: $\lambda_1, \lambda_2, \lambda_3$
   - Log triangle count & density factor

3. **Conditioned Predictor:**
   - Input: $[\mathbf{v}_{6}, \mathbf{g}_{8}] \in \mathbb{R}^{14}$ (6D normalized viewpoint + 8D geometry descriptors)
   - Trunk: 3-block ResMLP (hidden width 128, LayerNorm)
   - Output heads: split axis $\{X, Y, Z\}$ and split offset $t \in [0.1, 0.9]$

4. **Leave-One-Mesh-Out (LOMO) Cross Validation:**
   - 5 folds: for each mesh $m$, train on the other 4 meshes and evaluate zero-shot on held-out mesh $m$.

---

## Layout

```
run_all.bat            A-to-Z entry point (obeying PLAYGROUND_RULES.md)
scripts/run_flow.py    Pipeline declaration (assets -> datasets -> audits -> LOMO eval -> summary)
configs/               Idea configuration (cross_mesh.yaml)
(outputs)              Not in the code folder: playground/_output/17_cross_mesh_generalization/<mode>/ (verdict.json, 05_summary/lomo_summary.md)
```

## Results Summary

| Held-Out Mesh | Views | $\eta_{\text{pooled}}$ | Mean $\eta$ | Median $\eta$ | Cost Ratio ($C_{\text{pred}}/C_{\text{opt}}$) | SAH Ratio ($C_{\text{pred}}/C_{\text{SAH}}$) | Regr % | Status |
|:---|---:|---:|---:|---:|---:|---:|---:|:---:|
| `bunny` | 80 | -1.4950 | -2.8151 | -0.8017 | 1.0328 | 1.0194 | 90.0% | FAIL |
| `elongated_diagonal` | 80 | -2.4017 | -6.9736 | -0.4055 | 1.0571 | 1.0396 | 80.0% | FAIL |
| `high_depth_complexity` | 80 | -13.5158 | -44.4570 | -23.0941 | 1.7562 | 1.6693 | 71.2% | FAIL |
| `curved_torus` | 80 | -2.3063 | -13.8560 | -0.9609 | 1.0480 | 1.0330 | 90.0% | FAIL |
| `ellipsoid_cluster` | 80 | -0.6603 | -0.7197 | -0.6831 | 1.0637 | 1.0244 | 77.5% | FAIL |

- **Report:** `playground/_output/17_cross_mesh_generalization/full/05_summary/lomo_summary.md`
- **Verdict:** `playground/_output/17_cross_mesh_generalization/full/verdict.json`
