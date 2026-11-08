# nosp_pred_eval (tree) -- dragon_res3_seed1337_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | -0.107703 |
| costRatio (GATE, < 1) | 1.007946 |
| oracleCostRatio | 0.926224 |
| meanEta | -0.203560 |
| medianEta | -0.157999 |
| p10Eta | -0.737128 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -0.203560 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
