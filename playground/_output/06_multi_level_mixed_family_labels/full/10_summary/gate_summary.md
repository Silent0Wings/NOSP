# 06_multi_level_mixed_family_labels — gate summary (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_fixed.nospds`  
labels: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_fixed.nospds.d3_all.hier`  
seeds: [1337, 2024, 7]  
gate: every seed x split: meanEta >= 0.85; G1 (audit): mean hierarchical headroom 2.190 % (required >= 1.0 %)

**Verdict: FAIL — 0/6 runs pass**

| split | who | meanEta (GATE) | etaPooled | costRatio | mean C/C_SAH | oracleCostRatio | regressions | degenerate |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| interleaved | seed 1337 | -1.4854 | -0.9642 | 1.01988 | 1.01955 | 0.97938 | 89 | 0 |
| interleaved | seed 2024 | -1.4665 | -1.0522 | 1.02170 | 1.02155 | 0.97938 | 85 | 0 |
| interleaved | seed 7 | -1.6226 | -1.0608 | 1.02187 | 1.02149 | 0.97938 | 86 | 0 |
| cap_holdout | seed 1337 | -2.4186 | -1.7758 | 1.04112 | 1.04143 | 0.97685 | 145 | 8 |
| cap_holdout | seed 2024 | -2.9478 | -2.2286 | 1.05160 | 1.05216 | 0.97685 | 147 | 2 |
| cap_holdout | seed 7 | -3.5515 | -2.6109 | 1.06045 | 1.06086 | 0.97685 | 149 | 1 |
| interleaved | fixed tree (view 799) | 0.0172 | 0.0753 | 0.99845 | 0.99850 | 0.97938 | 39 | 0 |
| interleaved | label root only | 0.3191 | 0.3185 | 0.99343 | 0.99320 | 0.97938 | 10 | 0 |
| cap_holdout | fixed tree (view 113) | -0.4907 | -0.3868 | 1.00896 | 1.00889 | 0.97685 | 134 | 0 |
| cap_holdout | label root only | 0.4944 | 0.4650 | 0.98923 | 0.98880 | 0.97685 | 5 | 0 |

- **interleaved**: meanEta -1.5248 ± 0.0696; model - best fixed tree costRatio +0.02270 ± 0.00090 (negative = model cheaper)
- **cap_holdout**: meanEta -2.9726 ± 0.4628; model - best fixed tree costRatio +0.04210 ± 0.00790 (negative = model cheaper)
