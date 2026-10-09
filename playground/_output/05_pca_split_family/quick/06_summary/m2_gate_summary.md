# 05_pca_split_family — PCA Split Gate Summary (quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024]  
required eta: 0.85 (pooled), costRatio < 1.0

**Verdict: FAIL — 2/4 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | 0.8713 | 0.97183 | 0.8374 | 0.7332 | 0.97495 | 0.96767 | yes |
| cap_holdout | 1337 | 0.7910 | 0.97443 | 0.8315 | 0.7054 | 0.97495 | 0.96767 | no |
| interleaved | 2024 | 0.8518 | 0.97874 | 0.8655 | 0.6941 | 0.97807 | 0.97504 | yes |
| cap_holdout | 2024 | 0.7805 | 0.98052 | 0.7676 | 0.6576 | 0.97807 | 0.97504 | no |

- **interleaved**: etaPooled 0.8615 ± 0.0098, costRatio 0.9753 ± 0.0035, medianEta(b) 0.8514 ± 0.0140
- **cap_holdout**: etaPooled 0.7857 ± 0.0052, costRatio 0.9775 ± 0.0030, medianEta(b) 0.7995 ± 0.0320
