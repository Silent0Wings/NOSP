# nosp_pred_eval (root) -- early_seed2024 part 1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.700018 |
| costRatio (GATE, < 1) | 0.970201 |
| oracleCostRatio | 0.957432 |
| meanEta | -7.223462 |
| medianEta | 0.582558 |
| p10Eta | -2.792196 |
| regressionCount (pred > SAH) | 108 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 183 |
| population b meanEta | 0.584208 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
