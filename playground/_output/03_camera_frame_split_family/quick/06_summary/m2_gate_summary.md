# 03_camera_frame_split_family — Camera Frame Split Gate Summary (quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024]  
required eta: 0.85

**Verdict: FAIL — 0/4 runs pass**

| split | seed | meanEta (a) | model C/C_SAH | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | -114999.1326 | 0.97079 | 0.97495 | 0.96530 | no |
| cap_holdout | 1337 | -114999.1400 | 0.97010 | 0.97495 | 0.96530 | no |
| interleaved | 2024 | -54165.6984 | 0.97370 | 0.97807 | 0.96838 | no |
| cap_holdout | 2024 | -54165.6802 | 0.97301 | 0.97807 | 0.96838 | no |

- **interleaved**: meanEta -84582.4155 ± 30416.7171, model C/C_SAH 0.9722 ± 0.0015
- **cap_holdout**: meanEta -84582.4101 ± 30416.7299, model C/C_SAH 0.9716 ± 0.0015
