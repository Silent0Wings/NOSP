# nosp_pred_eval (tree) -- seed42_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -1.189660 |
| costRatio (GATE, < 1) | 1.022257 |
| oracleCostRatio | 0.981292 |
| meanEta | -2.512787 |
| medianEta | -1.336420 |
| p10Eta | -3.469456 |
| regressionCount (pred > SAH) | 58 |
| degenerateCount | 3 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.232398 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
