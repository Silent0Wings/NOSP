# nosp_pred_eval (tree) -- interleaved fixed tree of view 199 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 800 |
| etaPooled (GATE) | -2.024851 |
| costRatio (GATE, < 1) | 1.043937 |
| oracleCostRatio | 0.978301 |
| meanEta | -3.407681 |
| medianEta | -2.096773 |
| p10Eta | -5.239093 |
| regressionCount (pred > SAH) | 771 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 707 |
| population b meanEta | -2.049295 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
