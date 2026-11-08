# nosp_pred_eval (tree) -- bunny_seed1337_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -0.751826 |
| costRatio (GATE, < 1) | 1.014333 |
| oracleCostRatio | 0.980935 |
| meanEta | -0.948479 |
| medianEta | -0.696355 |
| p10Eta | -2.045709 |
| regressionCount (pred > SAH) | 233 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 215 |
| population b meanEta | -0.777249 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
