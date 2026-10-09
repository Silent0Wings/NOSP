# 06_multi_level_mixed_family_labels — Multi-Level Mixed-Family Gate Summary (quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024]  
required eta: 0.85 (pooled), costRatio < 1.0

**Verdict: PASS — 4/4 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | 0.8994 | 0.97092 | 0.9074 | 0.8495 | 0.97495 | 0.96767 | yes |
| cap_holdout | 1337 | 0.9202 | 0.97025 | 0.9251 | 0.8464 | 0.97495 | 0.96767 | yes |
| interleaved | 2024 | 0.9125 | 0.97723 | 0.9062 | 0.8563 | 0.97807 | 0.97504 | yes |
| cap_holdout | 2024 | 0.9062 | 0.97739 | 0.9232 | 0.8619 | 0.97807 | 0.97504 | yes |

- **interleaved**: etaPooled 0.9059 ± 0.0065, costRatio 0.9741 ± 0.0032, medianEta(b) 0.9068 ± 0.0006
- **cap_holdout**: etaPooled 0.9132 ± 0.0070, costRatio 0.9738 ± 0.0036, medianEta(b) 0.9242 ± 0.0010
