# 18_axis_split_model1_hdc — M2 gate summary (full run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\hdc_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024, 7]  
gate: every seed x split: nosp_eval_pass >= 1 (nosp_eval exit 0 = population (a) mean eta >= 0.85)

**Verdict: FAIL — 3/6 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | 0.8869 | 0.95294 | 1.0000 | 0.0000 | 1.00000 | 0.96630 | yes |
| cap_holdout | 1337 | 0.6454 | 0.90194 | 1.0000 | 0.1771 | 0.90658 | 0.90321 | no |
| interleaved | 2024 | 0.8813 | 0.95323 | 1.0000 | 0.0000 | 1.00000 | 0.96630 | yes |
| cap_holdout | 2024 | 0.4404 | 0.93309 | 1.0000 | 0.0000 | 0.90658 | 0.90321 | no |
| interleaved | 7 | 0.8872 | 0.95292 | 1.0000 | 0.1556 | 1.00000 | 0.96630 | yes |
| cap_holdout | 7 | 0.4565 | 0.93064 | 1.0000 | 0.0041 | 0.90658 | 0.90321 | no |

- **interleaved**: etaPooled 0.8851 ± 0.0027, costRatio 0.9530 ± 0.0001, medianEta(b) 1.0000 ± 0.0000
- **cap_holdout**: etaPooled 0.5141 ± 0.0931, costRatio 0.9219 ± 0.0141, medianEta(b) 1.0000 ± 0.0000
