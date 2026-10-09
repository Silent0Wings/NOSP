# 04_free_oriented_split_family — Free Oriented Split Gate Summary (full run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024, 7]  
required eta: 0.85

**Verdict: FAIL — 0/6 runs pass**

| split | seed | meanEta (a) | model C/C_SAH | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | -1846217.1710 | 0.98948 | 0.99781 | 0.98793 | no |
| cap_holdout | 1337 | -1840184.7851 | 0.98946 | 0.99781 | 0.98793 | no |
| interleaved | 2024 | -1893969.5570 | 0.98914 | 0.99745 | 0.98757 | no |
| cap_holdout | 2024 | -1875332.3688 | 0.98913 | 0.99745 | 0.98757 | no |
| interleaved | 7 | -1703175.3253 | 0.98923 | 0.99761 | 0.98773 | no |
| cap_holdout | 7 | -1704085.8910 | 0.98933 | 0.99761 | 0.98773 | no |

- **interleaved**: meanEta -1814454.0178 ± 81064.9252, model C/C_SAH 0.9893 ± 0.0001
- **cap_holdout**: meanEta -1806534.3483 ± 73849.4097, model C/C_SAH 0.9893 ± 0.0001
