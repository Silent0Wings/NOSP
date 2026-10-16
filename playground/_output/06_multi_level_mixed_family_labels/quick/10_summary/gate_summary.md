# 06_multi_level_mixed_family_labels — gate summary (quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_fixed.nospds`  
labels: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_fixed.nospds.d3_all.hier`  
seeds: [1337, 2024]  
gate: every seed x split: meanEta >= 0.85; G1 (audit): mean hierarchical headroom 8.188 % (required >= 1.0 %)

**Verdict: FAIL — 0/4 runs pass**

| split | who | meanEta (GATE) | etaPooled | costRatio | mean C/C_SAH | oracleCostRatio | regressions | degenerate |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| interleaved | seed 1337 | -0.4895 | -0.5480 | 1.03761 | 1.03869 | 0.93137 | 3 | 1 |
| interleaved | seed 2024 | -0.5555 | -0.5911 | 1.04057 | 1.04199 | 0.93137 | 3 | 0 |
| cap_holdout | seed 1337 | -0.4501 | -0.4338 | 1.03622 | 1.03710 | 0.91650 | 4 | 1 |
| cap_holdout | seed 2024 | -0.5884 | -0.5182 | 1.04327 | 1.04342 | 0.91650 | 4 | 0 |
| interleaved | fixed tree (view 36) | -0.3604 | -0.3730 | 1.02560 | 1.02634 | 0.93137 | 3 | 0 |
| interleaved | label root only | 0.6920 | 0.6902 | 0.95263 | 0.95277 | 0.93137 | 0 | 0 |
| cap_holdout | fixed tree (view 32) | 0.1333 | 0.1964 | 0.98360 | 0.98257 | 0.91650 | 2 | 0 |
| cap_holdout | label root only | 0.6672 | 0.6683 | 0.94420 | 0.94347 | 0.91650 | 0 | 0 |

- **interleaved**: meanEta -0.5225 ± 0.0330; model - best fixed tree costRatio +0.01349 ± 0.00148 (negative = model cheaper)
- **cap_holdout**: meanEta -0.5192 ± 0.0692; model - best fixed tree costRatio +0.05615 ± 0.00353 (negative = model cheaper)
