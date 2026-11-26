# nosp_pred_eval (root) -- early_seed11 part 6

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 570 |
| etaPooled (GATE) | 0.462097 |
| costRatio (GATE, < 1) | 0.998783 |
| oracleCostRatio | 0.997367 |
| meanEta | 0.129348 |
| medianEta | 0.500000 |
| p10Eta | -1.213289 |
| regressionCount (pred > SAH) | 171 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 24 |
| population b meanEta | 0.963542 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
