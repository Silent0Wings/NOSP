# 07_asymmetric_split_depth — Asymmetric Split Depth Gate Summary (full run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024, 7]  
required eta: 0.85 (pooled), costRatio < 1.0

**Verdict: PASS — 6/6 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | 0.9278 | 0.98715 | 0.9080 | 0.8477 | 0.99781 | 0.98615 | yes |
| cap_holdout | 1337 | 0.9305 | 0.98711 | 0.9108 | 0.8483 | 0.99781 | 0.98615 | yes |
| interleaved | 2024 | 0.9279 | 0.98441 | 0.9107 | 0.8429 | 0.99745 | 0.98320 | yes |
| cap_holdout | 2024 | 0.9296 | 0.98438 | 0.9093 | 0.8467 | 0.99745 | 0.98320 | yes |
| interleaved | 7 | 0.9342 | 0.98590 | 0.9119 | 0.8502 | 0.99761 | 0.98490 | yes |
| cap_holdout | 7 | 0.9227 | 0.98607 | 0.9062 | 0.8365 | 0.99761 | 0.98490 | yes |

- **interleaved**: etaPooled 0.9299 ± 0.0030, costRatio 0.9858 ± 0.0011, medianEta(b) 0.9102 ± 0.0016
- **cap_holdout**: etaPooled 0.9276 ± 0.0035, costRatio 0.9859 ± 0.0011, medianEta(b) 0.9088 ± 0.0019
