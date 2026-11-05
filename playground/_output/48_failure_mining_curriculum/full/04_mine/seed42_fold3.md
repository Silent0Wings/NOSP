# nosp_pred_eval (tree) -- seed42_fold3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 36 |
| etaPooled (GATE) | -0.976729 |
| costRatio (GATE, < 1) | 1.019305 |
| oracleCostRatio | 0.980235 |
| meanEta | -1.267308 |
| medianEta | -0.897602 |
| p10Eta | -2.176208 |
| regressionCount (pred > SAH) | 33 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 29 |
| population b meanEta | -0.929308 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
