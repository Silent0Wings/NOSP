# 03_camera_frame_split_family — Camera Frame Split Gate Summary (full run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024, 7]  
required eta: 0.85 (pooled), costRatio < 1.0

**Verdict: PASS — 6/6 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | 0.9089 | 0.98741 | 0.8883 | 0.8208 | 0.99781 | 0.98615 | yes |
| cap_holdout | 1337 | 0.9140 | 0.98734 | 0.8901 | 0.8228 | 0.99781 | 0.98615 | yes |
| interleaved | 2024 | 0.9071 | 0.98476 | 0.8878 | 0.8245 | 0.99745 | 0.98320 | yes |
| cap_holdout | 2024 | 0.9076 | 0.98475 | 0.8900 | 0.8278 | 0.99745 | 0.98320 | yes |
| interleaved | 7 | 0.9026 | 0.98637 | 0.8923 | 0.8307 | 0.99761 | 0.98490 | yes |
| cap_holdout | 7 | 0.9106 | 0.98625 | 0.8919 | 0.8363 | 0.99761 | 0.98490 | yes |

- **interleaved**: etaPooled 0.9062 ± 0.0027, costRatio 0.9862 ± 0.0011, medianEta(b) 0.8895 ± 0.0020
- **cap_holdout**: etaPooled 0.9107 ± 0.0026, costRatio 0.9861 ± 0.0011, medianEta(b) 0.8907 ± 0.0009
