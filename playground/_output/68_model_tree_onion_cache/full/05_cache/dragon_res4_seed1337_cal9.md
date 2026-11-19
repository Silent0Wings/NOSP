# nosp_pred_eval (tree) -- dragon_res4_seed1337_cal9

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.082261 |
| costRatio (GATE, < 1) | 1.003440 |
| oracleCostRatio | 0.958176 |
| meanEta | -0.192642 |
| medianEta | -0.113067 |
| p10Eta | -0.921215 |
| regressionCount (pred > SAH) | 70 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 114 |
| population b meanEta | -0.173167 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
