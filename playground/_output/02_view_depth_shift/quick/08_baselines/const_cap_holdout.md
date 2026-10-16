# nosp_pred_eval (root) -- cap_holdout best constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 30 |
| etaPooled (GATE) | 5.186213 |
| costRatio (GATE, < 1) | 1.055942 |
| oracleCostRatio | 1.010787 |
| meanEta | -0.552583 |
| medianEta | 0.000000 |
| p10Eta | -3.357890 |
| regressionCount (pred > SAH) | 10 |
| degenerateCount | 20 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 8 |
| population b meanEta | -1.341178 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
