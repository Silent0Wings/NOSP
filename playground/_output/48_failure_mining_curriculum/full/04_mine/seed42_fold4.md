# nosp_pred_eval (tree) -- seed42_fold4

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 36 |
| etaPooled (GATE) | -1.135139 |
| costRatio (GATE, < 1) | 1.019129 |
| oracleCostRatio | 0.983149 |
| meanEta | -1.884717 |
| medianEta | -1.560621 |
| p10Eta | -4.786954 |
| regressionCount (pred > SAH) | 31 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 29 |
| population b meanEta | -1.066839 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
