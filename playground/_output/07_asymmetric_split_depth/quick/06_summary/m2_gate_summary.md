# 07_asymmetric_split_depth — Asymmetric Split Depth Gate Summary (quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024]  
required eta: 0.85 (pooled), costRatio < 1.0

**Verdict: PASS — 4/4 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | 0.9176 | 0.97033 | 0.9146 | 0.8456 | 0.97495 | 0.96767 | yes |
| cap_holdout | 1337 | 0.9210 | 0.97022 | 0.9116 | 0.8513 | 0.97495 | 0.96767 | yes |
| interleaved | 2024 | 0.9396 | 0.97655 | 0.9071 | 0.8321 | 0.97807 | 0.97504 | yes |
| cap_holdout | 2024 | 0.9138 | 0.97720 | 0.9151 | 0.8510 | 0.97807 | 0.97504 | yes |

- **interleaved**: etaPooled 0.9286 ± 0.0110, costRatio 0.9734 ± 0.0031, medianEta(b) 0.9109 ± 0.0037
- **cap_holdout**: etaPooled 0.9174 ± 0.0036, costRatio 0.9737 ± 0.0035, medianEta(b) 0.9133 ± 0.0017
