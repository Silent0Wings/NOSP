# nosp_pred_eval (root) -- dragon_res3_cap_holdout_seed42_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -1.510734 |
| costRatio (GATE, < 1) | 1.043229 |
| oracleCostRatio | 0.971385 |
| meanEta | -1.257570 |
| medianEta | -0.670310 |
| p10Eta | -4.180305 |
| regressionCount (pred > SAH) | 13 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -1.575751 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
