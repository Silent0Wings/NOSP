# 05_pca_split_family — PCA Split Gate Summary (full run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024, 7]  
required eta: 0.85 (pooled), costRatio < 1.0

**Verdict: PASS — 6/6 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | 0.9312 | 0.98710 | 0.9047 | 0.8365 | 0.99781 | 0.98615 | yes |
| cap_holdout | 1337 | 0.9199 | 0.98725 | 0.8991 | 0.8389 | 0.99781 | 0.98615 | yes |
| interleaved | 2024 | 0.9116 | 0.98468 | 0.8979 | 0.8360 | 0.99745 | 0.98320 | yes |
| cap_holdout | 2024 | 0.9179 | 0.98458 | 0.9036 | 0.8330 | 0.99745 | 0.98320 | yes |
| interleaved | 7 | 0.9179 | 0.98614 | 0.8976 | 0.8354 | 0.99761 | 0.98490 | yes |
| cap_holdout | 7 | 0.9186 | 0.98613 | 0.8952 | 0.8330 | 0.99761 | 0.98490 | yes |

- **interleaved**: etaPooled 0.9202 ± 0.0081, costRatio 0.9860 ± 0.0010, medianEta(b) 0.9001 ± 0.0033
- **cap_holdout**: etaPooled 0.9188 ± 0.0008, costRatio 0.9860 ± 0.0011, medianEta(b) 0.8993 ± 0.0034
