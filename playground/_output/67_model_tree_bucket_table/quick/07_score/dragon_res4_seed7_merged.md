# nosp_pred_eval (tree) -- dragon_res4_seed7_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | -0.278819 |
| costRatio (GATE, < 1) | 1.017593 |
| oracleCostRatio | 0.936901 |
| meanEta | -0.355898 |
| medianEta | -0.440510 |
| p10Eta | -0.774037 |
| regressionCount (pred > SAH) | 4 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -0.355898 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
