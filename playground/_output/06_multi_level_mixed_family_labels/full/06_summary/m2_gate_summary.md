# 06_multi_level_mixed_family_labels — Multi-Level Mixed-Family Gate Summary (full run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024, 7]  
required eta: 0.85

**Verdict: FAIL — 0/6 runs pass**

| split | seed | meanEta (a) | model C/C_SAH | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | -1842199.0897 | 0.98896 | 0.99781 | 0.98793 | no |
| cap_holdout | 1337 | -1838915.0629 | 0.98894 | 0.99781 | 0.98793 | no |
| interleaved | 2024 | -1884003.2033 | 0.98861 | 0.99745 | 0.98757 | no |
| cap_holdout | 2024 | -1873426.7212 | 0.98860 | 0.99745 | 0.98757 | no |
| interleaved | 7 | -1701354.2117 | 0.98873 | 0.99761 | 0.98773 | no |
| cap_holdout | 7 | -1701695.1909 | 0.98879 | 0.99761 | 0.98773 | no |

- **interleaved**: meanEta -1809185.5016 ± 78134.8675, model C/C_SAH 0.9888 ± 0.0001
- **cap_holdout**: meanEta -1804678.9917 ± 74171.0234, model C/C_SAH 0.9888 ± 0.0001
