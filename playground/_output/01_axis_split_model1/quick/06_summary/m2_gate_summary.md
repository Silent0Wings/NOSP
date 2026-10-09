# 01_axis_split_model1 — M2 gate summary (quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024]  
required eta: 0.85

**Verdict: FAIL — 0/4 runs pass**

| split | seed | meanEta (a) | meanEta (b, headroom>=1%) | model C/C_SAH | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | -0.3856 | -0.2345 | 1.01273 | 0.99524 | 0.95460 | no |
| cap_holdout | 1337 | -1.1325 | -0.8645 | 1.02011 | 0.99557 | 0.96695 | no |
| interleaved | 2024 | -0.3017 | -0.3969 | 1.00752 | 0.99524 | 0.95460 | no |
| cap_holdout | 2024 | -0.6372 | -0.5670 | 1.01367 | 0.99557 | 0.96695 | no |

- **interleaved**: meanEta(a) -0.3437 ± 0.0419, meanEta(b) -0.3157 ± 0.0812, model C/C_SAH 1.0101 ± 0.0026
- **cap_holdout**: meanEta(a) -0.8849 ± 0.2477, meanEta(b) -0.7157 ± 0.1488, model C/C_SAH 1.0169 ± 0.0032
