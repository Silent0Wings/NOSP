# 01_axis_split_model1 — M2 gate summary (quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024]  
required eta: 0.85 (pooled), costRatio < 1.0

**Verdict: FAIL — 0/4 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | -0.5459 | 1.01845 | -0.0448 | -1.3514 | 0.99524 | 0.95460 | no |
| cap_holdout | 1337 | -1.1387 | 1.02913 | -0.8198 | -1.7544 | 0.99557 | 0.96695 | no |
| interleaved | 2024 | -0.3882 | 1.01312 | -0.1688 | -2.5747 | 0.99524 | 0.95460 | no |
| cap_holdout | 2024 | -0.7683 | 1.01966 | -0.2188 | -1.5099 | 0.99557 | 0.96695 | no |

- **interleaved**: etaPooled -0.4671 ± 0.0789, costRatio 1.0158 ± 0.0027, medianEta(b) -0.1068 ± 0.0620
- **cap_holdout**: etaPooled -0.9535 ± 0.1852, costRatio 1.0244 ± 0.0047, medianEta(b) -0.5193 ± 0.3005
