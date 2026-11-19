# nosp_pred_eval (tree) -- dragon_res4_seed1337_cand7

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 483 |
| etaPooled (GATE) | -0.005645 |
| costRatio (GATE, < 1) | 1.000253 |
| oracleCostRatio | 0.955133 |
| meanEta | -0.073972 |
| medianEta | -0.031628 |
| p10Eta | -0.706320 |
| regressionCount (pred > SAH) | 256 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 483 |
| population b meanEta | -0.073972 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
