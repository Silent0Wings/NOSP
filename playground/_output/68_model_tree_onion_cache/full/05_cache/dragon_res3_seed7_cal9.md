# nosp_pred_eval (tree) -- dragon_res3_seed7_cal9

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.124097 |
| costRatio (GATE, < 1) | 1.003923 |
| oracleCostRatio | 0.968384 |
| meanEta | -0.187572 |
| medianEta | -0.095019 |
| p10Eta | -0.757404 |
| regressionCount (pred > SAH) | 66 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 115 |
| population b meanEta | -0.187572 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
