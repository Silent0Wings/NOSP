# nosp_pred_eval (tree) -- seed7_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -1.468233 |
| costRatio (GATE, < 1) | 1.027468 |
| oracleCostRatio | 0.981292 |
| meanEta | -3.050127 |
| medianEta | -1.608909 |
| p10Eta | -4.541333 |
| regressionCount (pred > SAH) | 56 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.560775 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
