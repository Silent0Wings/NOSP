# 18_axis_split_model1_hdc — M2 gate summary (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\hdc_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 2024, 7]  
gate: every seed x split: nosp_eval_pass >= 1 (nosp_eval exit 0 = population (a) etaPooled >= 0.85 and costRatio < 1.0)

**Verdict: FAIL — 3/6 runs pass**

Every cost column is a pooled aggregate (sum C / sum C_SAH) over the same views, so the model, the oracle and the best constant are comparable row by row. medianEta / p10Eta are per-view statistics of population (b).

| split | seed | etaPooled (GATE) | costRatio (GATE, pooled model) | oracle costRatio (pooled) | best const costRatio (pooled) | medianEta (b) | p10Eta (b) | pass |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| interleaved | 1337 | 0.8805 | 0.95328 | 0.94693 | 1.00000 | 1.0000 | 0.0000 | yes |
| cap_holdout | 1337 | 0.5101 | 0.92250 | 0.84806 | 0.85654 | 1.0000 | 0.0009 | no |
| interleaved | 2024 | 0.8787 | 0.95337 | 0.94693 | 1.00000 | 1.0000 | 0.0029 | yes |
| cap_holdout | 2024 | 0.0093 | 0.99859 | 0.84806 | 0.85654 | 0.0000 | -0.2172 | no |
| interleaved | 7 | 0.8872 | 0.95292 | 0.94693 | 1.00000 | 1.0000 | 0.0000 | yes |
| cap_holdout | 7 | 0.5940 | 0.90975 | 0.84806 | 0.85654 | 1.0000 | 0.3333 | no |

## eta conditioning (report-only, decides nothing)

Mean eta is per view and divides by each view's oracle headroom, so views with near-zero headroom dominate it; the gate reads pooled eta. The headroom columns describe population (a), the scored views; the cost columns are pooled.

| split | seed | views | headroom median (%) | headroom P10 (%) | views with headroom < 1 % | meanEta (per view) | etaPooled (GATE) | C/C_SAH model (pooled) | C/C_SAH best const (pooled) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| interleaved | 1337 | 600 | 0.5448 | 0.0000 | 357 / 600 (59.5 %) | 0.4887 | 0.8805 | 0.95328 | 1.00000 |
| cap_holdout | 1337 | 900 | 6.5180 | 0.9528 | 96 / 900 (10.7 %) | 0.7460 | 0.5101 | 0.92250 | 0.85654 |
| interleaved | 2024 | 600 | 0.5448 | 0.0000 | 357 / 600 (59.5 %) | 0.2546 | 0.8787 | 0.95337 | 1.00000 |
| cap_holdout | 2024 | 900 | 6.5180 | 0.9528 | 96 / 900 (10.7 %) | 0.0205 | 0.0093 | 0.99859 | 0.85654 |
| interleaved | 7 | 600 | 0.5448 | 0.0000 | 357 / 600 (59.5 %) | 0.3647 | 0.8872 | 0.95292 | 1.00000 |
| cap_holdout | 7 | 900 | 6.5180 | 0.9528 | 96 / 900 (10.7 %) | 0.7643 | 0.5940 | 0.90975 | 0.85654 |

- **interleaved** (conditioning): headroom median 0.5448 ± 0.0000 %, P10 0.0000 ± 0.0000 %, views < 1 % 59.5000 ± 0.0000 %, meanEta 0.3693 ± 0.0956, etaPooled 0.8821 ± 0.0037, C/C_SAH model 0.9532 ± 0.0002 vs best const 1.0000 ± 0.0000
- **cap_holdout** (conditioning): headroom median 6.5180 ± 0.0000 %, P10 0.9528 ± 0.0000 %, views < 1 % 10.6667 ± 0.0000 %, meanEta 0.5103 ± 0.3464, etaPooled 0.3711 ± 0.2581, C/C_SAH model 0.9436 ± 0.0392 vs best const 0.8565 ± 0.0000

- **interleaved**: etaPooled 0.8821 ± 0.0037, costRatio 0.9532 ± 0.0002, medianEta(b) 1.0000 ± 0.0000
- **cap_holdout**: etaPooled 0.3711 ± 0.2581, costRatio 0.9436 ± 0.0392, medianEta(b) 0.6667 ± 0.4714
