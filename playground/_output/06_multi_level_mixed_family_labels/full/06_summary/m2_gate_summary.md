# 06_multi_level_mixed_family_labels — Multi-Level Mixed-Family Gate Summary (full run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024, 7]  
required eta: 0.85 (pooled), costRatio < 1.0

**Verdict: PASS — 6/6 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | 0.9193 | 0.98726 | 0.9168 | 0.8598 | 0.99781 | 0.98615 | yes |
| cap_holdout | 1337 | 0.9100 | 0.98739 | 0.9190 | 0.8538 | 0.99781 | 0.98615 | yes |
| interleaved | 2024 | 0.9147 | 0.98463 | 0.9182 | 0.8537 | 0.99745 | 0.98320 | yes |
| cap_holdout | 2024 | 0.9196 | 0.98455 | 0.9225 | 0.8551 | 0.99745 | 0.98320 | yes |
| interleaved | 7 | 0.9155 | 0.98618 | 0.9169 | 0.8576 | 0.99761 | 0.98490 | yes |
| cap_holdout | 7 | 0.9209 | 0.98610 | 0.9198 | 0.8567 | 0.99761 | 0.98490 | yes |

- **interleaved**: etaPooled 0.9165 ± 0.0020, costRatio 0.9860 ± 0.0011, medianEta(b) 0.9173 ± 0.0007
- **cap_holdout**: etaPooled 0.9168 ± 0.0049, costRatio 0.9860 ± 0.0012, medianEta(b) 0.9204 ± 0.0015
