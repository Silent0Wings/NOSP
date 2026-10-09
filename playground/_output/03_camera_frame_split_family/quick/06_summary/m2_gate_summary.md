# 03_camera_frame_split_family — Camera Frame Split Gate Summary (quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024]  
required eta: 0.85 (pooled), costRatio < 1.0

**Verdict: FAIL — 2/4 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | 0.8557 | 0.97234 | 0.8630 | 0.7690 | 0.97495 | 0.96767 | yes |
| cap_holdout | 1337 | 0.8895 | 0.97124 | 0.8884 | 0.7796 | 0.97495 | 0.96767 | yes |
| interleaved | 2024 | 0.8241 | 0.97944 | 0.8666 | 0.7234 | 0.97807 | 0.97504 | no |
| cap_holdout | 2024 | 0.8439 | 0.97894 | 0.8661 | 0.7038 | 0.97807 | 0.97504 | no |

- **interleaved**: etaPooled 0.8399 ± 0.0158, costRatio 0.9759 ± 0.0035, medianEta(b) 0.8648 ± 0.0018
- **cap_holdout**: etaPooled 0.8667 ± 0.0228, costRatio 0.9751 ± 0.0038, medianEta(b) 0.8772 ± 0.0111
