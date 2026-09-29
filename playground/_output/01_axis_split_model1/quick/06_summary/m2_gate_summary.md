# 01_axis_split_model1 — M2 gate summary (quick run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024]  
required eta: 0.85 (pooled), costRatio < 1.0

**Verdict: FAIL — 0/4 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | -0.6656 | 1.02250 | -0.1859 | -1.3892 | 0.99524 | 0.95460 | no |
| cap_holdout | 1337 | -1.0716 | 1.02741 | -0.3040 | -1.8173 | 0.99557 | 0.96695 | no |
| interleaved | 2024 | -0.3882 | 1.01312 | -0.1688 | -2.5747 | 0.99524 | 0.95460 | no |
| cap_holdout | 2024 | -0.7683 | 1.01966 | -0.2188 | -1.5099 | 0.99557 | 0.96695 | no |

- **interleaved**: etaPooled -0.5269 ± 0.1387, costRatio 1.0178 ± 0.0047, medianEta(b) -0.1774 ± 0.0086
- **cap_holdout**: etaPooled -0.9200 ± 0.1517, costRatio 1.0235 ± 0.0039, medianEta(b) -0.2614 ± 0.0426
