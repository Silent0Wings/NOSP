# 03_camera_frame_split_family — Camera Frame Split Gate Summary (full run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024, 7]  
required eta: 0.85 (pooled), costRatio < 1.0

**Verdict: FAIL — 1/6 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | 0.8421 | 0.98833 | 0.8541 | 0.7180 | 0.99781 | 0.98615 | no |
| cap_holdout | 1337 | 0.8369 | 0.98841 | 0.8473 | 0.7241 | 0.99781 | 0.98615 | no |
| interleaved | 2024 | 0.8337 | 0.98599 | 0.8432 | 0.7231 | 0.99745 | 0.98320 | no |
| cap_holdout | 2024 | 0.8456 | 0.98579 | 0.8401 | 0.7229 | 0.99745 | 0.98320 | no |
| interleaved | 7 | 0.8525 | 0.98713 | 0.8478 | 0.7311 | 0.99761 | 0.98490 | yes |
| cap_holdout | 7 | 0.8301 | 0.98747 | 0.8419 | 0.7026 | 0.99761 | 0.98490 | no |

- **interleaved**: etaPooled 0.8428 ± 0.0077, costRatio 0.9872 ± 0.0010, medianEta(b) 0.8484 ± 0.0045
- **cap_holdout**: etaPooled 0.8375 ± 0.0064, costRatio 0.9872 ± 0.0011, medianEta(b) 0.8431 ± 0.0031
