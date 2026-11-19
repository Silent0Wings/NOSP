# Idea 157: grid classifier with offset bins, baselines (bunny, measured)

Gated set: 600 of 600 held-out views (offset_bins and PCA both non-degenerate). Every cost is nosp_pred_eval's rebuild + ray trace.

| Arm | Views | Mean traversal cost | cost / AA-SAH (own views) | cost / PCA | role |
|---|---:|---:|---:|---:|---|
| AA-SAH (tool SAH baseline) | 600 | 54626.813 | 1.0000 | 0.9700 | baseline |
| PCA family (best offset per view) | 600 | 56317.863 | 1.0310 | 1.0000 | baseline |
| Exhaustive family-3 search (oracle) | 600 | 54003.013 | 0.9886 | 0.9589 | reported |
| **offset_bins (21 normals + 21 x 25 offset bins)** | 600 | **54135.267** | **0.9910** | **0.9612** | gated |
| grid_21x25 (one joint softmax) | 600 | - | 0.9904 | - | reported |
| always most common class (ablation) | 600 | - | 1.0091 | - | reported |
| offset_bins vs ablation on the same views | 600 | - | nosp 0.9910, ablation 1.0091 | - | unearned check |
| idea 130 (its finished full run, per-class sigmoid offset; read, not re-run) | 600 | - | 1.0019 | - | reference |

- Cost above the oracle (share of the AA-SAH cost): 0.24 %, of which direction 0.07 % and offset 0.17 %; idea 130 on the same views: direction 0.09 %, offset 1.24 %.
- One native decision (hand-written AVX2 + FMA MLP, 1 thread, batch 1, fallback used: False): mean **1.260 us** (gated, < 100 us), p50 1.242, p95 1.302, p99 **1.553** (gated, < 20.0 us); A/A p50 ratio 1.177.
- Of which feature building: p50 0.070, p95 0.090, p99 0.100 us; network + decode: p50 1.172, p95 1.222, p99 1.353 us. Timed region: feature_ns: the 30 view features from the camera pose; network_ns: forward + argmax normal + that normal's bin logits + argmax bin + grid offset.
- Training device: cuda (NVIDIA GeForce RTX 3080 Laptop GPU), torch 2.8.0+cu126 (cuda 12.6), fp32 (TF32 off); CPU fallback: False.
- Network on the CPU (declared in the config): stage latency and the run-time decision: nosp_x157_infer, one native call per view (AVX2 + FMA, scalar fallback), CPU, batch 1; stages export_onnx, guard and predict: ONNX Runtime on the CPU, one batched call each (100 validation rows, 600 held-out rows, per arm; 1500 network rows in all).
- View smoothness (gate wording) is a training term, weight 0.2: reported, not gated.
