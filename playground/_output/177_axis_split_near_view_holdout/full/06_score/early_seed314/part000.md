# nosp_pred_eval (root) -- early_seed314 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.267064 |
| costRatio (GATE, < 1) | 0.993905 |
| oracleCostRatio | 0.977177 |
| meanEta | -22.645216 |
| medianEta | 0.535572 |
| p10Eta | -0.704391 |
| regressionCount (pred > SAH) | 112 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 288 |
| population b meanEta | 0.056673 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
