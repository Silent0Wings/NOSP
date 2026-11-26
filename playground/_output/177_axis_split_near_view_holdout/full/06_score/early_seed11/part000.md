# nosp_pred_eval (root) -- early_seed11 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.325682 |
| costRatio (GATE, < 1) | 0.992567 |
| oracleCostRatio | 0.977177 |
| meanEta | -3.964886 |
| medianEta | 0.474433 |
| p10Eta | -1.118879 |
| regressionCount (pred > SAH) | 100 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 288 |
| population b meanEta | -0.038123 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
