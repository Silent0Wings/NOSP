# nosp_pred_eval (root) -- early_seed314 part 1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.762452 |
| costRatio (GATE, < 1) | 0.967544 |
| oracleCostRatio | 0.957432 |
| meanEta | -0.872770 |
| medianEta | 0.910099 |
| p10Eta | -2.243615 |
| regressionCount (pred > SAH) | 81 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 183 |
| population b meanEta | 0.647962 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
