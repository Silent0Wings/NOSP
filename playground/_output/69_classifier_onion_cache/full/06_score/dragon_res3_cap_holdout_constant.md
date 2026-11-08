# nosp_pred_eval (root) -- dragon_res3_cap_holdout_constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | 0.751505 |
| costRatio (GATE, < 1) | 0.985290 |
| oracleCostRatio | 0.980425 |
| meanEta | 0.167834 |
| medianEta | 0.583218 |
| p10Eta | -0.595538 |
| regressionCount (pred > SAH) | 205 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 600 |
| population b meanEta | 0.614332 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
