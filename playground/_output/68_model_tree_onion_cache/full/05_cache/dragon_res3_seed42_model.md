# nosp_pred_eval (tree) -- dragon_res3_seed42_model

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -0.199366 |
| costRatio (GATE, < 1) | 1.005991 |
| oracleCostRatio | 0.969950 |
| meanEta | -0.304681 |
| medianEta | -0.184884 |
| p10Eta | -1.043473 |
| regressionCount (pred > SAH) | 168 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 252 |
| population b meanEta | -0.267611 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
