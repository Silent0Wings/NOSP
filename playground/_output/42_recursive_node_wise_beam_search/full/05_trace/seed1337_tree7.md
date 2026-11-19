# nosp_pred_eval (tree) -- seed1337_tree7

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -2.172810 |
| costRatio (GATE, < 1) | 1.040650 |
| oracleCostRatio | 0.981292 |
| meanEta | -3.761412 |
| medianEta | -2.238192 |
| p10Eta | -6.072170 |
| regressionCount (pred > SAH) | 60 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -2.247041 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
