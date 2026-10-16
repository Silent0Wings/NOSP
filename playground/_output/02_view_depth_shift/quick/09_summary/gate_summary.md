# 02_view_depth_shift — gate summary (quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8_fam-view_depth_view-depth-range_cameratofar_view-depth-steps_64.nospds`  
seeds: [1337, 2024]  
gate: every seed x split: meanRatio < 1 and beatsConstant >= 1; G1 (audit): mean wide-band headroom -0.919 % (required >= 1.0 %)

**Verdict: FAIL — 1/4 runs pass**

| split | seed | meanRatio C/C_SAH (GATE) | beats const | costRatio | meanEta | etaPooled | regressions | degenerate |
|---|---|---:|---|---:|---:|---:|---:|---:|
| interleaved | 1337 | 1.00744 | yes | 1.00684 | 0.3748 | 1.0573 | 5 | 18 |
| interleaved | 2024 | 0.99922 | yes | 1.00018 | 0.5215 | 0.0279 | 2 | 21 |
| cap_holdout | 1337 | 1.01123 | yes | 1.02732 | -0.5625 | 2.5331 | 7 | 21 |
| cap_holdout | 2024 | 1.04526 | no | 1.06982 | -1.9949 | 6.4730 | 18 | 11 |
| interleaved | const r=0.7529 | 1.02136 | — | 1.05264 | -1.7425 | 8.1347 | 6 | 17 |
| cap_holdout | const r=1.2102 | 1.02366 | — | 1.05594 | -0.5526 | 5.1862 | 10 | 20 |

- **interleaved**: meanRatio 1.00333 ± 0.00411; model - best constant -0.01803 ± 0.00411 (negative = model cheaper)
- **cap_holdout**: meanRatio 1.02824 ± 0.01702; model - best constant +0.00459 ± 0.01702 (negative = model cheaper)
