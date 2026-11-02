# 01_axis_split_model1 — M2 gate summary (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024, 7]  
gate: every seed x split: nosp_eval_pass >= 1 (nosp_eval exit 0 = population (a) etaPooled >= 0.85 and costRatio < 1.0)

**Verdict: FAIL — 0/6 runs pass**

Every cost column is a pooled aggregate (sum C / sum C_SAH) over the same views, so the model, the oracle and the best constant are comparable row by row. medianEta / p10Eta are per-view statistics of population (b).

| split | seed | etaPooled (GATE) | costRatio (GATE, pooled model) | oracle costRatio (pooled) | best const costRatio (pooled) | medianEta (b) | p10Eta (b) | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | -0.4488 | 1.00651 | 0.98550 | 1.00029 | 0.0060 | -1.1508 | no |
| cap_holdout | 1337 | -0.9623 | 1.01302 | 0.98647 | 0.99421 | -0.2358 | -1.6169 | no |
| interleaved | 2024 | -0.3499 | 1.00507 | 0.98550 | 1.00029 | -0.0032 | -1.0885 | no |
| cap_holdout | 2024 | -1.1413 | 1.01544 | 0.98647 | 0.99421 | -0.3196 | -1.6865 | no |
| interleaved | 7 | -0.6837 | 1.00991 | 0.98550 | 1.00029 | -0.1296 | -1.2255 | no |
| cap_holdout | 7 | -1.0984 | 1.01486 | 0.98647 | 0.99421 | -0.2476 | -1.8295 | no |

## eta conditioning (report-only, decides nothing)

Mean eta is per view and divides by each view's oracle headroom, so views with near-zero headroom dominate it; the gate reads pooled eta. The headroom columns describe population (a), the scored views; the cost columns are pooled.

| split | seed | views | headroom median (%) | headroom P10 (%) | views with headroom < 1 % | meanEta (per view) | etaPooled (GATE) | C/C_SAH model (pooled) | C/C_SAH best const (pooled) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 600 | 0.9139 | 0.0174 | 316 / 600 (52.7 %) | -2.8084 | -0.4488 | 1.00651 | 1.00029 |
| cap_holdout | 1337 | 900 | 1.2022 | 0.2243 | 363 / 900 (40.3 %) | -2.6786 | -0.9623 | 1.01302 | 0.99421 |
| interleaved | 2024 | 600 | 0.9139 | 0.0174 | 316 / 600 (52.7 %) | -2.1800 | -0.3499 | 1.00507 | 1.00029 |
| cap_holdout | 2024 | 900 | 1.2022 | 0.2243 | 363 / 900 (40.3 %) | -3.7643 | -1.1413 | 1.01544 | 0.99421 |
| interleaved | 7 | 600 | 0.9139 | 0.0174 | 316 / 600 (52.7 %) | -6.3706 | -0.6837 | 1.00991 | 1.00029 |
| cap_holdout | 7 | 900 | 1.2022 | 0.2243 | 363 / 900 (40.3 %) | -2.9833 | -1.0984 | 1.01486 | 0.99421 |

- **interleaved** (conditioning): headroom median 0.9139 ± 0.0000 %, P10 0.0174 ± 0.0000 %, views < 1 % 52.6667 ± 0.0000 %, meanEta -3.7863 ± 1.8453, etaPooled -0.4941 ± 0.1400, C/C_SAH model 1.0072 ± 0.0020 vs best const 1.0003 ± 0.0000
- **cap_holdout** (conditioning): headroom median 1.2022 ± 0.0000 %, P10 0.2243 ± 0.0000 %, views < 1 % 40.3333 ± 0.0000 %, meanEta -3.1421 ± 0.4572, etaPooled -1.0673 ± 0.0763, C/C_SAH model 1.0144 ± 0.0010 vs best const 0.9942 ± 0.0000

- **interleaved**: etaPooled -0.4941 ± 0.1400, costRatio 1.0072 ± 0.0020, medianEta(b) -0.0423 ± 0.0619
- **cap_holdout**: etaPooled -1.0673 ± 0.0763, costRatio 1.0144 ± 0.0010, medianEta(b) -0.2677 ± 0.0370
