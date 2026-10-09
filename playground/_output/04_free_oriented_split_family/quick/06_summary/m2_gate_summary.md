# 04_free_oriented_split_family — Free Oriented Split Gate Summary (quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024]  
required eta: 0.85

**Verdict: FAIL — 0/4 runs pass**

| split | seed | meanEta (a) | model C/C_SAH | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | -114999.1071 | 0.96969 | 0.97495 | 0.96530 | no |
| cap_holdout | 1337 | -114999.1131 | 0.96914 | 0.97495 | 0.96530 | no |
| interleaved | 2024 | -54165.6706 | 0.97263 | 0.97807 | 0.96838 | no |
| cap_holdout | 2024 | -54165.6561 | 0.97208 | 0.97807 | 0.96838 | no |

- **interleaved**: meanEta -84582.3889 ± 30416.7183, model C/C_SAH 0.9712 ± 0.0015
- **cap_holdout**: meanEta -84582.3846 ± 30416.7285, model C/C_SAH 0.9706 ± 0.0015
