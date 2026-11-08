# nosp_pred_eval (tree) -- dragon_res3_seed1337_cand7

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 483 |
| etaPooled (GATE) | -0.194899 |
| costRatio (GATE, < 1) | 1.006567 |
| oracleCostRatio | 0.966303 |
| meanEta | -0.334967 |
| medianEta | -0.168491 |
| p10Eta | -1.175179 |
| regressionCount (pred > SAH) | 304 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 476 |
| population b meanEta | -0.295105 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
