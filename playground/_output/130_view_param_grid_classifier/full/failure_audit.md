# Failure audit (automatic first pass): 130_view_param_grid_classifier (full)

Verdict: **FAIL** (0 / 1)  
Detail: every run must satisfy nosp_vs_aa_ratio <= 1 and nosp_vs_pca_ratio <= 1 and inference_latency_us < 100: 0/1 pass; PROPOSED 2026-11-15: idea 16's gate, unchanged (plan section 2); the owner confirms before any run; FAIL; the grid_classifier beats the ablation on the same views (1.0019 vs 1.0091); guard notes (reported only): none; nosp_vs_aa=1.0019, nosp_vs_pca=0.9718, latency_us=2.37 (native avx2:1, 1 thread(s), none (native C++), fp32, p50/p95/p99 2.4/2.7/2.9 us; Python ORT mean 36.40795 us, reported); trained on cuda (NVIDIA GeForce RTX 3080 Laptop GPU), torch 2.8.0+cu126 (CUDA 12.6), fp32 (

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| dataset | 0.0 | 0.0 % | data / inputs |
| pca_dataset | 0.0 | 0.0 % | data / inputs |
| split | 0.1 | 0.1 % | other |
| geometry_features | 1.8 | 2.4 % | other |
| train_grid | 60.2 | 79.7 % | training |
| export_onnx | 0.3 | 0.4 % | other |
| guard | 0.1 | 0.1 % | other |
| latency | 0.6 | 0.8 % | other |
| predict | 0.1 | 0.1 % | inference (untimed) |
| eval | 12.3 | 16.3 % | other |
| eval_baselines | 0.0 | 0.0 % | other |
| verdict | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| training | 60.2 | 79.7 % |
| other | 15.2 | 20.1 % |
| inference (untimed) | 0.1 | 0.1 % |
| data / inputs | 0.0 | 0.0 % |
| scoring / report | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): other

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
