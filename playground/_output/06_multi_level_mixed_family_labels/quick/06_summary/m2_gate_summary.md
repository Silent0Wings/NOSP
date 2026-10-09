# 06_multi_level_mixed_family_labels — Multi-Level Mixed-Family Gate Summary (quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024]  
required eta: 0.85

**Verdict: FAIL — 0/4 runs pass**

| split | seed | meanEta (a) | model C/C_SAH | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | -114999.0731 | 0.96822 | 0.97495 | 0.96530 | no |
| cap_holdout | 1337 | -114999.0768 | 0.96786 | 0.97495 | 0.96530 | no |
| interleaved | 2024 | -54165.6327 | 0.97118 | 0.97807 | 0.96838 | no |
| cap_holdout | 2024 | -54165.6238 | 0.97084 | 0.97807 | 0.96838 | no |

- **interleaved**: meanEta -84582.3529 ± 30416.7202, model C/C_SAH 0.9697 ± 0.0015
- **cap_holdout**: meanEta -84582.3503 ± 30416.7265, model C/C_SAH 0.9694 ± 0.0015
