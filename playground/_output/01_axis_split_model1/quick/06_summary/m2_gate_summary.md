# 01_axis_split_model1 — M2 gate summary (quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024]  
gate: every seed x split: nosp_eval_pass >= 1 (nosp_eval exit 0 = population (a) mean eta >= 0.85)

**Verdict: FAIL — 0/4 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | -0.7211 | 1.02438 | -0.3910 | -2.9739 | 0.99524 | 0.95460 | no |
| cap_holdout | 1337 | -1.3101 | 1.03351 | -0.6053 | -2.1261 | 0.99557 | 0.96695 | no |
| interleaved | 2024 | -0.2040 | 1.00690 | -0.0625 | -1.2557 | 0.99524 | 0.95460 | no |
| cap_holdout | 2024 | -1.1712 | 1.02996 | -0.3404 | -2.0333 | 0.99557 | 0.96695 | no |

- **interleaved**: etaPooled -0.4625 ± 0.2586, costRatio 1.0156 ± 0.0087, medianEta(b) -0.2268 ± 0.1643
- **cap_holdout**: etaPooled -1.2407 ± 0.0695, costRatio 1.0317 ± 0.0018, medianEta(b) -0.4728 ± 0.1324
