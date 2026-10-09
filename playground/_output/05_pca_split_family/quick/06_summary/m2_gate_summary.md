# 05_pca_split_family — PCA Split Gate Summary (quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024]  
required eta: 0.85

**Verdict: FAIL — 0/4 runs pass**

| split | seed | meanEta (a) | model C/C_SAH | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | -114999.1576 | 0.97182 | 0.97495 | 0.96530 | no |
| cap_holdout | 1337 | -114999.1654 | 0.97108 | 0.97495 | 0.96530 | no |
| interleaved | 2024 | -54165.7213 | 0.97456 | 0.97807 | 0.96838 | no |
| cap_holdout | 2024 | -54165.7041 | 0.97389 | 0.97807 | 0.96838 | no |

- **interleaved**: meanEta -84582.4395 ± 30416.7181, model C/C_SAH 0.9732 ± 0.0014
- **cap_holdout**: meanEta -84582.4347 ± 30416.7307, model C/C_SAH 0.9725 ± 0.0014
