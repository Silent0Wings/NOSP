# nosp_pred_eval (tree) -- dragon_res3_seed1337_cal0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.202725 |
| costRatio (GATE, < 1) | 1.006409 |
| oracleCostRatio | 0.968384 |
| meanEta | -0.289048 |
| medianEta | -0.194547 |
| p10Eta | -1.114330 |
| regressionCount (pred > SAH) | 76 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 115 |
| population b meanEta | -0.289048 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
