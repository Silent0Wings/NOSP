# 06_multi_level_mixed_family_labels — gate summary (full run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_fixed.nospds`  
labels: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_fixed.nospds.d3_all.hier`  
seeds: [1337, 2024, 7]  
gate: every seed x split: meanEta >= 0.85; G1 (audit): mean hierarchical headroom 2.190 % (required >= 1.0 %)

**Verdict: FAIL — 0/6 runs pass**

| split | who | meanEta (GATE) | etaPooled | costRatio | mean C/C_SAH | oracleCostRatio | regressions | degenerate |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| interleaved | seed 1337 | -1.5515 | -0.9787 | 1.02018 | 1.01969 | 0.97938 | 90 | 0 |
| interleaved | seed 2024 | -1.4809 | -1.0731 | 1.02213 | 1.02188 | 0.97938 | 87 | 0 |
| interleaved | seed 7 | -1.7275 | -1.0558 | 1.02177 | 1.02134 | 0.97938 | 87 | 0 |
| cap_holdout | seed 1337 | -2.3000 | -1.6701 | 1.03867 | 1.03911 | 0.97685 | 143 | 10 |
| cap_holdout | seed 2024 | -2.7832 | -2.0660 | 1.04784 | 1.04822 | 0.97685 | 148 | 1 |
| cap_holdout | seed 7 | -3.4425 | -2.5509 | 1.05907 | 1.05953 | 0.97685 | 147 | 1 |
| interleaved | fixed tree (view 799) | 0.0172 | 0.0753 | 0.99845 | 0.99850 | 0.97938 | 39 | 0 |
| interleaved | label root only | 0.3191 | 0.3185 | 0.99343 | 0.99320 | 0.97938 | 10 | 0 |
| cap_holdout | fixed tree (view 113) | -0.4907 | -0.3868 | 1.00896 | 1.00889 | 0.97685 | 134 | 0 |
| cap_holdout | label root only | 0.4944 | 0.4650 | 0.98923 | 0.98880 | 0.97685 | 5 | 0 |

- **interleaved**: meanEta -1.5866 ± 0.1037; model - best fixed tree costRatio +0.02291 ± 0.00085 (negative = model cheaper)
- **cap_holdout**: meanEta -2.8419 ± 0.4683; model - best fixed tree costRatio +0.03957 ± 0.00834 (negative = model cheaper)
