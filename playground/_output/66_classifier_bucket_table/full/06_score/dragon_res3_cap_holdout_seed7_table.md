# nosp_pred_eval (root) -- dragon_res3_cap_holdout_seed7_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | 0.513579 |
| costRatio (GATE, < 1) | 0.989947 |
| oracleCostRatio | 0.980425 |
| meanEta | -0.116018 |
| medianEta | 0.413663 |
| p10Eta | -1.344942 |
| regressionCount (pred > SAH) | 268 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 600 |
| population b meanEta | 0.341843 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
