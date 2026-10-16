# 05_pca_split_family — gate summary (quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8_fam-pca.nospds`  
seeds: [1337, 2024]  
gate: every seed x split: meanEta >= 0.85; G1 (audit, decided in 'reaudit'): mean PCA headroom -0.142 % (required >= 1.0 %)

**Verdict: FAIL — 0/4 runs pass**

| split | seed | meanEta (GATE) | etaPooled | costRatio | oracleCostRatio | popB meanEta (views) | regressions | degenerate |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | -0.4627 | 2.7448 | 1.03690 | 1.01344 | 0.2509 (10) | 13 | 0 |
| interleaved | 2024 | -1.0923 | 2.7973 | 1.03761 | 1.01344 | -0.1315 (10) | 14 | 0 |
| cap_holdout | 1337 | -1.1309 | 1.8766 | 1.04455 | 1.02374 | 0.0288 (10) | 20 | 0 |
| cap_holdout | 2024 | -1.1878 | 1.9145 | 1.04545 | 1.02374 | -0.2555 (10) | 21 | 0 |
| interleaved | const (axis 0, t 0.6600) | 0.0386 | 2.6412 | 1.03551 | 1.01344 | 0.2360 (10) | 10 | 0 |
| cap_holdout | const (axis 0, t 0.6600) | -0.8084 | 1.3632 | 1.03236 | 1.02374 | 0.3013 (10) | 16 | 0 |

**Warning:** on some held-out sets the family-4 oracle is not cheaper than SAH (oracleCostRatio >= 1). eta's denominator C_SAH - C_opt is then <= 0, so eta rises when the prediction gets WORSE; read costRatio there, not eta.

- **interleaved**: meanEta -0.7775 ± 0.3148, etaPooled 2.7711 ± 0.0263, costRatio 1.0373 ± 0.0004; model - best constant: costRatio 0.0017 ± 0.0004 (negative = model cheaper), etaPooled 0.1298 ± 0.0263
- **cap_holdout**: meanEta -1.1594 ± 0.0285, etaPooled 1.8956 ± 0.0189, costRatio 1.0450 ± 0.0004; model - best constant: costRatio 0.0126 ± 0.0004 (negative = model cheaper), etaPooled 0.5324 ± 0.0189
