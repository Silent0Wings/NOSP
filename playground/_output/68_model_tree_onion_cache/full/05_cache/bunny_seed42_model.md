# nosp_pred_eval (tree) -- bunny_seed42_model

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -1.078038 |
| costRatio (GATE, < 1) | 1.020552 |
| oracleCostRatio | 0.980935 |
| meanEta | -1.812185 |
| medianEta | -1.062470 |
| p10Eta | -2.556356 |
| regressionCount (pred > SAH) | 242 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 215 |
| population b meanEta | -1.119270 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
