# Idea 157: grid classifier with offset bins, baselines (bunny, measured)

Gated set: 24 of 24 held-out views (PCA and every seed's offset_bins plane non-degenerate; the same views for every seed). Every cost is nosp_pred_eval's rebuild + ray trace.

| Arm | Seed | Views | Mean traversal cost | cost / AA-SAH | 95 % range (AA) | cost / PCA | 95 % range (PCA) | role |
|---|---:|---:|---:|---:|---|---:|---|---|
| AA-SAH (tool SAH baseline) | - | 24 | 3327.433 | 1.0000 | - | 0.9867 | - | baseline |
| PCA family (best offset per view) | - | 24 | 3372.167 | 1.0134 | - | 1.0000 | - | baseline |
| Exhaustive family-3 search (oracle) | - | 24 | 3231.700 | 0.9712 | - | - | - | reported |
| **offset_bins (21 normals + 21 x 25 offset bins)** | 1337 | 24 | 3341.333 | **1.0042** | 0.9917 to 1.0167 | **0.9909** | 0.9794 to 1.0023 | gated |
| grid_21x25 (one joint softmax) | 1337 | 24 | - | 1.0071 | - | - | - | reported |
| always most common class (ablation) | - | 24 | - | 1.0030 | - | - | - | reported |
| offset_bins vs ablation on the same views | 1337 | 24 | - | nosp 1.0042, ablation 1.0030 | - | - | - | unearned check |
| idea 130 (reference) | - | - | not available: quick run, or idea 130's full run is not on disk | - | reference |

- Worst seed 1337: cost above the oracle (share of the AA-SAH cost) 3.29 %, of which direction 0.71 % and offset 2.58 %.
- One native decision (hand-written AVX2 + FMA MLP, 1 thread, batch 1, fallback used: False), worst seed 1337: mean **1.229 us** (gated, < 100 us), p50 1.212, p95 1.243, p99 **1.343** (gated, < 20.0 us); A/A p50 ratio 1.000.
- Of which feature building: p50 0.070, p95 0.080, p99 0.080 us; network + decode: p50 1.152, p95 1.182, p99 1.212 us. Timed region: feature_ns: the 30 view features from the camera pose; network_ns: forward + argmax normal + that normal's bin logits + argmax bin + grid offset.
- Training device: cuda (NVIDIA GeForce RTX 3080 Laptop GPU), torch 2.8.0+cu126 (cuda 12.6), fp32 (TF32 off); CPU fallback: False; seeds [1337].
- Network on the CPU (declared in the config): stage latency and the run-time decision: nosp_x157_infer, one native call per view (AVX2 + FMA, scalar fallback), CPU, batch 1; stages export_onnx, guard and predict: ONNX Runtime on the CPU, one batched call each (100 validation rows, 600 held-out rows, per arm; 1500 network rows in all).
- View smoothness (gate wording) is a training term, weight 0.2: reported, not gated.
