# 04_free_oriented_split_family — Free Oriented Split Gate Summary (quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024]  
required eta: 0.85 (pooled), costRatio < 1.0

**Verdict: PASS — 4/4 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | 0.8695 | 0.97189 | 0.8778 | 0.7658 | 0.97495 | 0.96767 | yes |
| cap_holdout | 1337 | 0.8789 | 0.97159 | 0.8843 | 0.7667 | 0.97495 | 0.96767 | yes |
| interleaved | 2024 | 0.8689 | 0.97832 | 0.8658 | 0.7621 | 0.97807 | 0.97504 | yes |
| cap_holdout | 2024 | 0.8631 | 0.97846 | 0.8685 | 0.7798 | 0.97807 | 0.97504 | yes |

- **interleaved**: etaPooled 0.8692 ± 0.0003, costRatio 0.9751 ± 0.0032, medianEta(b) 0.8718 ± 0.0060
- **cap_holdout**: etaPooled 0.8710 ± 0.0079, costRatio 0.9750 ± 0.0034, medianEta(b) 0.8764 ± 0.0079
