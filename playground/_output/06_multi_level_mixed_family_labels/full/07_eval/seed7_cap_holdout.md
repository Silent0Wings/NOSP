# nosp_pred_eval (tree) -- cap_holdout seed=7

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 150 |
| etaPooled (GATE) | -2.550935 |
| costRatio (GATE, < 1) | 1.059067 |
| oracleCostRatio | 0.976845 |
| meanEta | -3.442491 |
| medianEta | -1.917432 |
| p10Eta | -7.689134 |
| regressionCount (pred > SAH) | 147 |
| degenerateCount | 1 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 138 |
| population b meanEta | -2.888801 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
