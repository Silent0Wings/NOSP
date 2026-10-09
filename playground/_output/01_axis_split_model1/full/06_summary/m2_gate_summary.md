# 01_axis_split_model1 — M2 gate summary (full run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024, 7]  
required eta: 0.85 (pooled), costRatio < 1.0

**Verdict: FAIL — 0/6 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | -0.4112 | 1.00596 | -0.0032 | -0.9802 | 1.00019 | 0.98791 | no |
| cap_holdout | 1337 | -0.8727 | 1.01181 | -0.2504 | -1.4493 | 0.99525 | 0.98704 | no |
| interleaved | 2024 | -0.4002 | 1.00580 | -0.0268 | -1.1401 | 1.00019 | 0.98791 | no |
| cap_holdout | 2024 | -0.8769 | 1.01186 | -0.2113 | -1.5000 | 0.99525 | 0.98704 | no |
| interleaved | 7 | -0.5020 | 1.00728 | -0.1132 | -1.3049 | 1.00019 | 0.98791 | no |
| cap_holdout | 7 | -1.2452 | 1.01685 | -0.3333 | -1.8224 | 0.99525 | 0.98704 | no |

- **interleaved**: etaPooled -0.4378 ± 0.0456, costRatio 1.0063 ± 0.0007, medianEta(b) -0.0477 ± 0.0473
- **cap_holdout**: etaPooled -0.9983 ± 0.1746, costRatio 1.0135 ± 0.0024, medianEta(b) -0.2650 ± 0.0509
