# 04_free_oriented_split_family — Free Oriented Split Gate Summary (full run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024, 7]  
required eta: 0.85 (pooled), costRatio < 1.0

**Verdict: PASS — 6/6 runs pass**

| split | seed | etaPooled (GATE) | costRatio (GATE) | medianEta (b) | p10Eta (b) | best const | oracle | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | 0.8677 | 0.98798 | 0.8841 | 0.7725 | 0.99781 | 0.98615 | yes |
| cap_holdout | 1337 | 0.8774 | 0.98784 | 0.8795 | 0.7855 | 0.99781 | 0.98615 | yes |
| interleaved | 2024 | 0.8749 | 0.98530 | 0.8831 | 0.7818 | 0.99745 | 0.98320 | yes |
| cap_holdout | 2024 | 0.8790 | 0.98523 | 0.8790 | 0.7731 | 0.99745 | 0.98320 | yes |
| interleaved | 7 | 0.8710 | 0.98685 | 0.8787 | 0.7801 | 0.99761 | 0.98490 | yes |
| cap_holdout | 7 | 0.8769 | 0.98676 | 0.8794 | 0.7767 | 0.99761 | 0.98490 | yes |

- **interleaved**: etaPooled 0.8712 ± 0.0030, costRatio 0.9867 ± 0.0011, medianEta(b) 0.8820 ± 0.0023
- **cap_holdout**: etaPooled 0.8778 ± 0.0009, costRatio 0.9866 ± 0.0011, medianEta(b) 0.8793 ± 0.0002
