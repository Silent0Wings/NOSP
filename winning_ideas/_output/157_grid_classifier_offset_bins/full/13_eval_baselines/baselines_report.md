# Idea 157: grid classifier with offset bins, baselines (bunny, measured)

Gated set: 600 of 600 held-out views (PCA and every seed's offset_bins plane non-degenerate; the same views for every seed). Every cost is nosp_pred_eval's rebuild + ray trace.

| Arm | Seed | Views | Mean traversal cost | cost / AA-SAH | 95 % range (AA) | cost / PCA | 95 % range (PCA) | role |
|---|---:|---:|---:|---:|---|---:|---|---|
| AA-SAH (tool SAH baseline) | - | 600 | 54626.813 | 1.0000 | - | 0.9700 | - | baseline |
| PCA family (best offset per view) | - | 600 | 56317.863 | 1.0310 | - | 1.0000 | - | baseline |
| Exhaustive family-3 search (oracle) | - | 600 | 54003.013 | 0.9886 | - | - | - | reported |
| **offset_bins (21 normals + 21 x 25 offset bins)** | 1337 | 600 | 54135.267 | **0.9910** | 0.9886 to 0.9934 | **0.9612** | 0.9593 to 0.9632 | gated |
| **offset_bins (21 normals + 21 x 25 offset bins)** | 2024 | 600 | 54127.079 | **0.9909** | 0.9884 to 0.9933 | **0.9611** | 0.9592 to 0.9630 | gated |
| **offset_bins (21 normals + 21 x 25 offset bins)** | 7 | 600 | 54134.011 | **0.9910** | 0.9886 to 0.9934 | **0.9612** | 0.9593 to 0.9632 | gated |
| grid_21x25 (one joint softmax) | 1337 | 600 | - | 0.9904 | - | - | - | reported |
| grid_21x25 (one joint softmax) | 2024 | 600 | - | 0.9905 | - | - | - | reported |
| grid_21x25 (one joint softmax) | 7 | 600 | - | 0.9905 | - | - | - | reported |
| always most common class (ablation) | - | 600 | - | 1.0091 | - | - | - | reported |
| offset_bins vs ablation on the same views | 1337 | 600 | - | nosp 0.9910, ablation 1.0091 | - | - | - | unearned check |
| offset_bins vs ablation on the same views | 2024 | 600 | - | nosp 0.9909, ablation 1.0091 | - | - | - | unearned check |
| offset_bins vs ablation on the same views | 7 | 600 | - | nosp 0.9910, ablation 1.0091 | - | - | - | unearned check |
| idea 130 (its finished full run, per-class sigmoid offset; read, not re-run) | 600 | - | 1.0019 | - | reference |

- Worst seed 1337: cost above the oracle (share of the AA-SAH cost) 0.24 %, of which direction 0.07 % and offset 0.17 %; idea 130 on the same views: direction 0.09 %, offset 1.24 %.
- One native decision (hand-written AVX2 + FMA MLP, 1 thread, batch 1, fallback used: False), worst seed 2024: mean **1.512 us** (gated, < 100 us), p50 1.483, p95 1.633, p99 **1.994** (gated, < 20.0 us); A/A p50 ratio 1.000.
- Of which feature building: p50 0.080, p95 0.090, p99 0.220 us; network + decode: p50 1.413, p95 1.483, p99 1.874 us. Timed region: feature_ns: the 30 view features from the camera pose; network_ns: forward + argmax normal + that normal's bin logits + argmax bin + grid offset.
- Training device: cuda (NVIDIA GeForce RTX 3080 Laptop GPU), torch 2.8.0+cu126 (cuda 12.6), fp32 (TF32 off); CPU fallback: False; seeds [1337, 2024, 7].
- Network on the CPU (declared in the config): stage latency and the run-time decision: nosp_x157_infer, one native call per view (AVX2 + FMA, scalar fallback), CPU, batch 1; stages export_onnx, guard and predict: ONNX Runtime on the CPU, one batched call each (100 validation rows, 600 held-out rows, per arm; 1500 network rows in all).
- View smoothness (gate wording) is a training term, weight 0.2: reported, not gated.
