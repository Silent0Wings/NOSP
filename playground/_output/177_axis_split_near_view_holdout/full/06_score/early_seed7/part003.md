# nosp_pred_eval (root) -- early_seed7 part 3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.827525 |
| costRatio (GATE, < 1) | 0.971336 |
| oracleCostRatio | 0.965362 |
| meanEta | 0.057120 |
| medianEta | 1.000000 |
| p10Eta | -0.528230 |
| regressionCount (pred > SAH) | 135 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 254 |
| population b meanEta | 0.802898 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
