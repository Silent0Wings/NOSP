# nosp_pred_eval (tree) -- dragon_res3_seed42_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | -0.189697 |
| costRatio (GATE, < 1) | 1.005700 |
| oracleCostRatio | 0.969950 |
| meanEta | -0.310402 |
| medianEta | -0.179506 |
| p10Eta | -1.054520 |
| regressionCount (pred > SAH) | 165 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 252 |
| population b meanEta | -0.257305 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
