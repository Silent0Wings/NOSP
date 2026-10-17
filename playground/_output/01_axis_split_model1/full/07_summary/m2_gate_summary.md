# 01_axis_split_model1 — M2 gate summary (full run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024, 7]  
gate: every seed x split: nosp_eval_pass >= 1 (nosp_eval exit 0 = population (a) mean eta >= 0.85)

**Verdict: FAIL — 0/6 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | -0.4507 | 1.00653 | -0.0900 | -1.0284 | 1.00019 | 0.98791 | no |
| cap_holdout | 1337 | -0.9259 | 1.01253 | -0.1989 | -1.7765 | 0.99525 | 0.98704 | no |
| interleaved | 2024 | -0.7965 | 1.01155 | -0.1244 | -1.2310 | 1.00019 | 0.98791 | no |
| cap_holdout | 2024 | -1.1492 | 1.01555 | -0.2660 | -1.7792 | 0.99525 | 0.98704 | no |
| interleaved | 7 | -0.5089 | 1.00738 | -0.0183 | -1.3572 | 1.00019 | 0.98791 | no |
| cap_holdout | 7 | -1.3123 | 1.01776 | -0.3683 | -2.0579 | 0.99525 | 0.98704 | no |

- **interleaved**: etaPooled -0.5854 ± 0.1512, costRatio 1.0085 ± 0.0022, medianEta(b) -0.0776 ± 0.0442
- **cap_holdout**: etaPooled -1.1291 ± 0.1584, costRatio 1.0153 ± 0.0021, medianEta(b) -0.2777 ± 0.0697
