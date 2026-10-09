# 05_pca_split_family — PCA Split Gate Summary (full run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024, 7]  
required eta: 0.85 (pooled), costRatio < 1.0

**Verdict: FAIL — 0/6 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | 0.8085 | 0.98880 | 0.8197 | 0.7003 | 0.99781 | 0.98615 | no |
| cap_holdout | 1337 | 0.8303 | 0.98850 | 0.8344 | 0.6998 | 0.99781 | 0.98615 | no |
| interleaved | 2024 | 0.8235 | 0.98616 | 0.8167 | 0.6842 | 0.99745 | 0.98320 | no |
| cap_holdout | 2024 | 0.8170 | 0.98627 | 0.8128 | 0.6793 | 0.99745 | 0.98320 | no |
| interleaved | 7 | 0.8173 | 0.98766 | 0.8204 | 0.6937 | 0.99761 | 0.98490 | no |
| cap_holdout | 7 | 0.8100 | 0.98777 | 0.8238 | 0.7007 | 0.99761 | 0.98490 | no |

- **interleaved**: etaPooled 0.8164 ± 0.0062, costRatio 0.9875 ± 0.0011, medianEta(b) 0.8189 ± 0.0016
- **cap_holdout**: etaPooled 0.8191 ± 0.0084, costRatio 0.9875 ± 0.0009, medianEta(b) 0.8237 ± 0.0088
