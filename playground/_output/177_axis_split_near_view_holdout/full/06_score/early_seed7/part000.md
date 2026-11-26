# nosp_pred_eval (root) -- early_seed7 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.123756 |
| costRatio (GATE, < 1) | 0.997175 |
| oracleCostRatio | 0.977177 |
| meanEta | -15.886106 |
| medianEta | 0.230202 |
| p10Eta | -1.999587 |
| regressionCount (pred > SAH) | 138 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 288 |
| population b meanEta | -0.030245 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
