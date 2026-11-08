# nosp_pred_eval (tree) -- dragon_res3_seed7_model

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -0.210072 |
| costRatio (GATE, < 1) | 1.006313 |
| oracleCostRatio | 0.969950 |
| meanEta | -0.318009 |
| medianEta | -0.159802 |
| p10Eta | -1.121269 |
| regressionCount (pred > SAH) | 162 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 252 |
| population b meanEta | -0.284022 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
