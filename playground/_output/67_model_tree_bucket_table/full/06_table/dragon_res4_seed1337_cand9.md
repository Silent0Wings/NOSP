# nosp_pred_eval (tree) -- dragon_res4_seed1337_cand9

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 317 |
| etaPooled (GATE) | -0.070469 |
| costRatio (GATE, < 1) | 1.003127 |
| oracleCostRatio | 0.955633 |
| meanEta | -0.114401 |
| medianEta | 0.016176 |
| p10Eta | -0.879645 |
| regressionCount (pred > SAH) | 151 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 317 |
| population b meanEta | -0.114401 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
