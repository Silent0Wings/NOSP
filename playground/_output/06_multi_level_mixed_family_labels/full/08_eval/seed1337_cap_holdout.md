# nosp_pred_eval (tree) -- cap_holdout seed=1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 150 |
| etaPooled (GATE) | -1.775805 |
| costRatio (GATE, < 1) | 1.041119 |
| oracleCostRatio | 0.976845 |
| meanEta | -2.418595 |
| medianEta | -1.744474 |
| p10Eta | -4.405574 |
| regressionCount (pred > SAH) | 145 |
| degenerateCount | 8 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 138 |
| population b meanEta | -1.942608 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
