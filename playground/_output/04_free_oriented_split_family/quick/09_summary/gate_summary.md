# 04_free_oriented_split_family — gate summary (quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8_fam-free_oriented.nospds`  
seeds: [1337, 2024]  
gate: every seed x split: meanEta >= 0.85; G1 (audit, decided in 'reaudit'): mean free-oriented headroom 3.564 % (required >= 1.0 %)

**Verdict: FAIL — 0/4 runs pass**

| split | seed | meanEta (GATE) | etaPooled | costRatio | oracleCostRatio | popB meanEta (views) | regressions | degenerate |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | -0.4339 | -0.6885 | 1.01981 | 0.97123 | -0.3954 (19) | 13 | 0 |
| interleaved | 2024 | -0.2664 | -0.3868 | 1.01113 | 0.97123 | -0.3889 (19) | 12 | 0 |
| cap_holdout | 1337 | -1.5923 | -1.5903 | 1.03132 | 0.98031 | -0.5082 (20) | 18 | 0 |
| cap_holdout | 2024 | -1.2063 | -1.3304 | 1.02620 | 0.98031 | -0.4547 (20) | 21 | 0 |
| interleaved | const (normal 20, t 0.3800) | -0.1698 | -0.2481 | 1.00714 | 0.97123 | -0.2229 (19) | 13 | 0 |
| cap_holdout | const (normal 20, t 0.3800) | 0.0061 | 0.1446 | 0.99715 | 0.98031 | -0.1085 (20) | 11 | 0 |

- **interleaved**: meanEta -0.3501 ± 0.0838, etaPooled -0.5377 ± 0.1509, costRatio 1.0155 ± 0.0043; model - best constant: costRatio 0.0083 ± 0.0043 (negative = model cheaper), etaPooled -0.2896 ± 0.1509
- **cap_holdout**: meanEta -1.3993 ± 0.1930, etaPooled -1.4604 ± 0.1300, costRatio 1.0288 ± 0.0026; model - best constant: costRatio 0.0316 ± 0.0026 (negative = model cheaper), etaPooled -1.6049 ± 0.1300
