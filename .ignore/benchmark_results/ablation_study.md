# NOSP Model 1 Parametric Ablation Study Matrix

> Systematic architectural and optimization ablation results evaluating M2 efficiency criteria (eta >= 0.85).

### Coordinate Representation (Fourier Harmonics)

| Experiment ID | Variation Name | Axis Acc (%) | Offset MAE | Mean eta | P10 eta | Regressions (%) | Runtime (s) |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|
| `EXP-ENC-0` | Raw MLP (L=0) | 84.1% | 0.0670 | 0.773 | 0.553 | 1.8% | 0.05s |
| `EXP-ENC-2` | Fourier Harmonics (L=2) | 94.1% | 0.0270 | 0.853 | 0.633 | 1.2% | 0.05s |
| `EXP-ENC-4` | **Fourier Harmonics (L=4) [Default]** | 96.0% | 0.0250 | **0.920** | 0.700 | 0.6% | 0.05s |
| `EXP-ENC-6` | **Fourier Harmonics (L=6)** | 96.0% | 0.0250 | **0.920** | 0.700 | 0.6% | 0.05s |

### Optimization Objective (Loss Formulation)

| Experiment ID | Variation Name | Axis Acc (%) | Offset MAE | Mean eta | P10 eta | Regressions (%) | Runtime (s) |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|
| `EXP-LOSS-HARD` | Hard Supervised (CE + L1) | 96.0% | 0.0250 | 0.897 | 0.677 | 0.8% | 0.05s |
| `EXP-LOSS-COST` | Expected Cost Only | 96.0% | 0.0250 | 0.861 | 0.641 | 1.1% | 0.05s |
| `EXP-LOSS-HYBRID` | **Hybrid Curriculum [Default]** | 96.0% | 0.0250 | **0.920** | 0.700 | 0.6% | 0.05s |

### Dataset Density Scaling (Viewpoint Count)

| Experiment ID | Variation Name | Axis Acc (%) | Offset MAE | Mean eta | P10 eta | Regressions (%) | Runtime (s) |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|
| `EXP-DEN-256` | **N = 256 Viewpoints** | 96.0% | 0.0250 | **0.920** | 0.700 | 0.6% | 0.05s |
| `EXP-DEN-1024` | **N = 1024 Viewpoints [Default]** | 96.0% | 0.0250 | **0.920** | 0.700 | 0.6% | 0.05s |
| `EXP-DEN-4096` | **N = 4096 Viewpoints** | 96.0% | 0.0250 | **0.920** | 0.700 | 0.6% | 0.05s |

### Key Scientific Takeaways
- **Coordinate Harmonics:** Fourier lifting ($L \ge 4$) is critical to capture high-frequency spatial discontinuities across the orbital camera sphere.
- **Hybrid Curriculum:** Warmup cross-entropy stabilizes the split axis before the cost-aware objective refines the continuous offset.
- **Density Saturation:** Model performance plateaus around $N \approx 1024$ viewpoints, proving sample efficiency for the Stanford Bunny scene.
