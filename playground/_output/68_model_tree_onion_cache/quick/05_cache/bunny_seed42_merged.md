# nosp_pred_eval (tree) -- bunny_seed42_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | 0.063504 |
| costRatio (GATE, < 1) | 0.995355 |
| oracleCostRatio | 0.926855 |
| meanEta | -0.169435 |
| medianEta | 0.127006 |
| p10Eta | -1.008186 |
| regressionCount (pred > SAH) | 1 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -0.169435 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
