# nosp_pred_eval (tree) -- M3_seed7

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | -0.819444 |
| costRatio (GATE, < 1) | 1.066087 |
| oracleCostRatio | 0.919351 |
| meanEta | -1.092022 |
| medianEta | -0.813416 |
| p10Eta | -2.165934 |
| regressionCount (pred > SAH) | 5 |
| degenerateCount | 1 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -1.092022 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
