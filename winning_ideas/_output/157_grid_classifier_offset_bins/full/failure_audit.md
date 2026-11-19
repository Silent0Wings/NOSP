# Failure audit (automatic first pass): 157_grid_classifier_offset_bins (full)

Verdict: **PASS** (3 / 3)  
Detail: every seed must satisfy nosp_vs_aa_ratio <= 1 and nosp_vs_pca_ratio <= 1 and nosp_vs_aa_ci_upper < 1 and nosp_vs_pca_ci_upper < 1 and inference_latency_us < 100 and inference_latency_p99_us < 20: 3/3 seeds pass (the worst seed decides); ACCEPTED as proposed and DECLARED by the owner 2026-11-18 (multiple choice, owner_decisions item 138); confirmation on 3 seeds; worst of 3 seeds [1337, 2024, 7]: seed 1337: aa 0.9910017573748212 (95 % upper 0.993398349492961), pca 0.9612450626273491 (upper 0.9631764451707634), decision mean 1.2919610499999998 us, p99 1.5231999999999999 us; seed 2024: aa 0.99085

## Where the run's time went

| stage | seconds | share | category |
|---|---:|---:|---|
| source | 0.0 | 0.0 % | data / inputs |
| dataset | 0.0 | 0.0 % | data / inputs |
| pca_dataset | 0.0 | 0.0 % | data / inputs |
| split | 0.1 | 0.0 % | other |
| geometry_features | 1.7 | 0.8 % | other |
| estimate | 0.0 | 0.0 % | other |
| train_bins | 177.8 | 86.8 % | training |
| export_onnx | 0.3 | 0.1 % | other |
| guard | 0.2 | 0.1 % | other |
| latency | 1.1 | 0.5 % | other |
| predict | 0.1 | 0.0 % | inference (untimed) |
| eval | 23.4 | 11.4 % | other |
| eval_baselines | 0.1 | 0.0 % | other |
| verdict | 0.0 | 0.0 % | scoring / report |

| category | seconds | share |
|---|---:|---:|
| training | 177.8 | 86.8 % |
| other | 26.9 | 13.1 % |
| inference (untimed) | 0.1 | 0.0 % |
| data / inputs | 0.0 | 0.0 % |
| scoring / report | 0.0 | 0.0 % |

## Flags (recorded numbers that need a look)

- **seeds_identical** (harness_bug): 4 metric(s) are identical across every seed (e.g. `onnx_size_bytes_grid_21x25`): the seed may not reach the method (or the method has no randomness; then it is fine)

First guess of the cause (not a decision): harness_bug

Needs the agent audit: **yes**. The agent audit (read-only) decides the cause from the code (inference, search, traversal, Big-O complexity, training/data, gate/baseline, harness bug, no headroom) and the decision: DROP (no headroom, or fails even at zero inference), REITERATE (fixable bug or cost, estimate shows the gate is reachable), or RE-RUN ONLY (spoiled by something outside the idea).
