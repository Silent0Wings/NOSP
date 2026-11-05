# nosp_pred_eval (tree) -- seed1337_tree19

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -3.230654 |
| costRatio (GATE, < 1) | 1.060440 |
| oracleCostRatio | 0.981292 |
| meanEta | -6.299501 |
| medianEta | -3.163566 |
| p10Eta | -10.123733 |
| regressionCount (pred > SAH) | 60 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -3.337292 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
