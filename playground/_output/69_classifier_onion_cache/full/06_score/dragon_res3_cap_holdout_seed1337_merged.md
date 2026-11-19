# nosp_pred_eval (root) -- dragon_res3_cap_holdout_seed1337_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | 0.620837 |
| costRatio (GATE, < 1) | 0.987847 |
| oracleCostRatio | 0.980425 |
| meanEta | 0.055204 |
| medianEta | 0.521172 |
| p10Eta | -0.842383 |
| regressionCount (pred > SAH) | 237 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 600 |
| population b meanEta | 0.493190 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
