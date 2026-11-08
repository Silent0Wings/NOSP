# nosp_pred_eval (tree) -- dragon_res3_seed7_cal5

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.149924 |
| costRatio (GATE, < 1) | 1.004740 |
| oracleCostRatio | 0.968384 |
| meanEta | -0.217067 |
| medianEta | -0.153306 |
| p10Eta | -0.782885 |
| regressionCount (pred > SAH) | 69 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 115 |
| population b meanEta | -0.217067 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
