# Idea 130: view-parameter grid classifier, baselines (bunny, measured)

Gated set: 600 of 600 held-out views (grid_classifier and PCA both non-degenerate). Every cost is nosp_pred_eval's rebuild + ray trace.

| Arm | Views | Mean traversal cost | cost / AA-SAH (own views) | cost / PCA | role |
|---|---:|---:|---:|---:|---|
| AA-SAH (tool SAH baseline) | 600 | 54626.813 | 1.0000 | 0.9700 | baseline |
| PCA family (best offset per view) | 600 | 56317.863 | 1.0310 | 1.0000 | baseline |
| Exhaustive family-3 search (oracle) | 600 | 54003.013 | 0.9886 | 0.9589 | reported |
| **grid_classifier (21-way + per-class offset)** | 600 | **54730.650** | **1.0019** | **0.9718** | gated |
| grid_21x25 (joint 21 x 25 grid) | 600 | - | 0.9904 | - | reported |
| always most common class (ablation) | 600 | - | 1.0091 | - | reported |
| grid_classifier vs ablation on the same views | 600 | - | nosp 1.0019, ablation 1.0091 | - | unearned check |
| regress_snap (idea 16, its finished run; sha256 8d62b1e9b70a604dd6c31e42c371f350d62bddc11a60a34245cca6ad91c04c67) | - | - | 1.016 | - | reference |

- Inference latency of grid_classifier, native per-view call (hand-written AVX2 MLP, 1 thread(s), provider none (native C++), fp32, batch 1, picked by p50 in stage latency): mean **2.370 us** (gated, < 100 us), p50 2.400, p95 2.700, p99 2.900; A/A p50 ratio 0.833. Timed region: features copy + forward + argmax + clipped offset of the class.
- Reported beside it: onnxruntime from Python (1 thread, batch 1, includes the binding overhead): mean 36.41 us, p50 29.50, p95 57.30, p99 66.10. Batched offline scoring (guard, predict) uses one batched onnxruntime call.
- Training device: cuda (NVIDIA GeForce RTX 3080 Laptop GPU), torch 2.8.0+cu126 (CUDA 12.6), fp32 (TF32 off); seeded; CUBLAS_WORKSPACE_CONFIG :4096:8; deterministic algorithms (warn_only); BF16 trial: off.
- The class is the argmax of the normal head; the reported offset is that class's own head.
- View smoothness (gate wording) is a training term: L2 between neighbour class distributions, weight 0.2 (config). It is a training property, reported, not gated.
