# nosp_pred_eval (root) -- early_seed42 part 3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.837440 |
| costRatio (GATE, < 1) | 0.970993 |
| oracleCostRatio | 0.965362 |
| meanEta | -0.616040 |
| medianEta | 1.000000 |
| p10Eta | -1.411725 |
| regressionCount (pred > SAH) | 129 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 254 |
| population b meanEta | 0.779243 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
