# nosp_pred_eval (tree) -- seed7_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -1.220298 |
| costRatio (GATE, < 1) | 1.022830 |
| oracleCostRatio | 0.981292 |
| meanEta | -2.284250 |
| medianEta | -1.468079 |
| p10Eta | -4.205924 |
| regressionCount (pred > SAH) | 54 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.292689 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
