# nosp_pred_eval (tree) -- seed1337_fold3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 36 |
| etaPooled (GATE) | -2.050648 |
| costRatio (GATE, < 1) | 1.031603 |
| oracleCostRatio | 0.984589 |
| meanEta | -2.910886 |
| medianEta | -1.658553 |
| p10Eta | -6.802550 |
| regressionCount (pred > SAH) | 36 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 24 |
| population b meanEta | -1.531939 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
