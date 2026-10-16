# 03_camera_frame_split_family — gate summary (quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8_fam-camera_frame.nospds`  
seeds: [1337, 2024]  
gate: every seed x split: meanEta >= 0.85; G1 (audit, decided in 'reaudit'): mean camera-frame headroom 1.266 % (required >= 1.0 %)

**Verdict: FAIL — 0/4 runs pass**

| split | seed | meanEta (GATE) | etaPooled | costRatio | oracleCostRatio | popB meanEta (views) | regressions | degenerate |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | -1.2894 | -8.4722 | 1.07639 | 0.99098 | -2.1964 (15) | 17 | 0 |
| interleaved | 2024 | -1.1599 | -9.5655 | 1.08624 | 0.99098 | -1.9892 (15) | 19 | 0 |
| cap_holdout | 1337 | -1.1592 | 137.9782 | 1.08218 | 1.00060 | -1.9822 (17) | 25 | 0 |
| cap_holdout | 2024 | -0.8574 | 108.5095 | 1.06463 | 1.00060 | -1.5323 (17) | 24 | 0 |
| interleaved | const (normal 2, t 0.7000) | -0.7559 | -5.4222 | 1.04889 | 0.99098 | -1.3428 (15) | 17 | 0 |
| cap_holdout | const (normal 2, t 0.7000) | -0.8417 | 105.1715 | 1.06264 | 1.00060 | -1.2905 (17) | 25 | 0 |

**Warning:** on some held-out sets the family oracle is not cheaper than SAH (oracleCostRatio >= 1). eta's denominator C_SAH - C_opt is then <= 0, so eta rises when the prediction gets WORSE; read costRatio there, not eta.

- **interleaved**: meanEta -1.2246 ± 0.0648, etaPooled -9.0189 ± 0.5467, costRatio 1.0813 ± 0.0049; model - best constant: costRatio 0.0324 ± 0.0049 (negative = model cheaper), etaPooled -3.5967 ± 0.5467
- **cap_holdout**: meanEta -1.0083 ± 0.1509, etaPooled 123.2438 ± 14.7344, costRatio 1.0734 ± 0.0088; model - best constant: costRatio 0.0108 ± 0.0088 (negative = model cheaper), etaPooled 18.0723 ± 14.7344
