# nosp_pred_eval (tree) -- seed1337_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -1.346269 |
| costRatio (GATE, < 1) | 1.025187 |
| oracleCostRatio | 0.981292 |
| meanEta | -2.713346 |
| medianEta | -1.343014 |
| p10Eta | -3.043344 |
| regressionCount (pred > SAH) | 58 |
| degenerateCount | 2 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.405974 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
