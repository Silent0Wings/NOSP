# nosp_pred_eval (root) -- early_seed314 part 5

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.772281 |
| costRatio (GATE, < 1) | 0.995214 |
| oracleCostRatio | 0.993803 |
| meanEta | 0.449624 |
| medianEta | 1.000000 |
| p10Eta | -0.023312 |
| regressionCount (pred > SAH) | 106 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 139 |
| population b meanEta | 0.968931 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
