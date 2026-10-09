# 05_pca_split_family — PCA Split Gate Summary (full run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024, 7]  
required eta: 0.85

**Verdict: FAIL — 0/6 runs pass**

| split | seed | meanEta (a) | model C/C_SAH | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | -1843363.5793 | 0.99023 | 0.99781 | 0.98793 | no |
| cap_holdout | 1337 | -1839118.1404 | 0.99019 | 0.99781 | 0.98793 | no |
| interleaved | 2024 | -1890632.6376 | 0.98990 | 0.99745 | 0.98757 | no |
| cap_holdout | 2024 | -1873701.3785 | 0.98988 | 0.99745 | 0.98757 | no |
| interleaved | 7 | -1702500.4165 | 0.98996 | 0.99761 | 0.98773 | no |
| cap_holdout | 7 | -1702656.7774 | 0.99009 | 0.99761 | 0.98773 | no |

- **interleaved**: meanEta -1812165.5445 ± 79910.0377, model C/C_SAH 0.9900 ± 0.0001
- **cap_holdout**: meanEta -1805158.7654 ± 73842.1436, model C/C_SAH 0.9901 ± 0.0001
