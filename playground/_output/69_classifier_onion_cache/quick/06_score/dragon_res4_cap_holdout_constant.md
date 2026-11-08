# nosp_pred_eval (root) -- dragon_res4_cap_holdout_constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.554337 |
| costRatio (GATE, < 1) | 1.021221 |
| oracleCostRatio | 0.961717 |
| meanEta | -1.236202 |
| medianEta | -0.505080 |
| p10Eta | -2.903426 |
| regressionCount (pred > SAH) | 13 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 14 |
| population b meanEta | -0.853141 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
