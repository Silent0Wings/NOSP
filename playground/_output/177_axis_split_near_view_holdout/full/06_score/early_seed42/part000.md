# nosp_pred_eval (root) -- early_seed42 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.346216 |
| costRatio (GATE, < 1) | 0.992098 |
| oracleCostRatio | 0.977177 |
| meanEta | -8.291951 |
| medianEta | 0.502946 |
| p10Eta | -0.654723 |
| regressionCount (pred > SAH) | 109 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 288 |
| population b meanEta | 0.026556 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
