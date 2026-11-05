# nosp_pred_eval (tree) -- seed42_train_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 180 |
| etaPooled (GATE) | -1.608846 |
| costRatio (GATE, < 1) | 1.031550 |
| oracleCostRatio | 0.980389 |
| meanEta | -2.205457 |
| medianEta | -1.587533 |
| p10Eta | -4.145518 |
| regressionCount (pred > SAH) | 179 |
| degenerateCount | 3 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 154 |
| population b meanEta | -1.581568 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
