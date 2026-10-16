# nosp_pred_eval (tree) -- cap_holdout seed=1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 150 |
| etaPooled (GATE) | -1.670124 |
| costRatio (GATE, < 1) | 1.038672 |
| oracleCostRatio | 0.976845 |
| meanEta | -2.300023 |
| medianEta | -1.564366 |
| p10Eta | -4.372982 |
| regressionCount (pred > SAH) | 143 |
| degenerateCount | 10 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 138 |
| population b meanEta | -1.830968 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
