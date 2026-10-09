# 03_camera_frame_split_family — Camera Frame Split Gate Summary (full run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024, 7]  
required eta: 0.85

**Verdict: FAIL — 0/6 runs pass**

| split | seed | meanEta (a) | model C/C_SAH | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | -1848313.6283 | 0.98987 | 0.99781 | 0.98793 | no |
| cap_holdout | 1337 | -1840773.1458 | 0.98984 | 0.99781 | 0.98793 | no |
| interleaved | 2024 | -1899537.5775 | 0.98953 | 0.99745 | 0.98757 | no |
| cap_holdout | 2024 | -1876241.0923 | 0.98952 | 0.99745 | 0.98757 | no |
| interleaved | 7 | -1704194.0405 | 0.98961 | 0.99761 | 0.98773 | no |
| cap_holdout | 7 | -1705332.2476 | 0.98973 | 0.99761 | 0.98773 | no |

- **interleaved**: meanEta -1817348.4154 ± 82699.8898, model C/C_SAH 0.9897 ± 0.0001
- **cap_holdout**: meanEta -1807448.8285 ± 73644.8273, model C/C_SAH 0.9897 ± 0.0001
