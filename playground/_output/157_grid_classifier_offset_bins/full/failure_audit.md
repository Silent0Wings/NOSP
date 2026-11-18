# Failure audit (automatic first pass): 157_grid_classifier_offset_bins (full)

Verdict: **PASS** (1 / 1)  
Detail: every run must satisfy nosp_vs_aa_ratio <= 1 and nosp_vs_pca_ratio <= 1 and inference_latency_us < 100 and inference_latency_p99_us < 20: 1/1 pass; PROPOSED 2026-11-18: idea 16's gate (as idea 130) plus the tighter latency limit of the todo entry; the owner confirms before any run; PASS earned: offset_bins beats the ablation on the same views (0.991 < 1.0091); guard notes (reported only): none; nosp_vs_aa=0.991, nosp_vs_pca=0.9612, decision mean 1.26 us, p99 1.553 us (hand-written AVX2 + FMA MLP, fallback used: False; features p50 0.07 us, network p50 1.172 us); gap to the oracle 0.00242 (dire

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| dataset | 0.0 | 0.0 % | data / inputs |
| pca_dataset | 0.0 | 0.0 % | data / inputs |
| split | 0.1 | 0.1 % | other |
| geometry_features | 1.8 | 2.3 % | other |
| estimate | 0.0 | 0.0 % | other |
| train_bins | 61.9 | 80.6 % | training |
| export_onnx | 0.4 | 0.5 % | other |
| guard | 0.2 | 0.3 % | other |
| latency | 0.4 | 0.5 % | other |
| predict | 0.1 | 0.1 % | inference (untimed) |
| eval | 11.8 | 15.4 % | other |
| eval_baselines | 0.1 | 0.1 % | other |
| verdict | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| training | 61.9 | 80.6 % |
| other | 14.8 | 19.3 % |
| inference (untimed) | 0.1 | 0.1 % |
| data / inputs | 0.0 | 0.0 % |
| scoring / report | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- none

First guess of the cause (not a decision): none

Needs the agent audit: **no**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
