# nosp_pred_eval (tree) -- interleaved fixed tree of view 599 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 800 |
| etaPooled (GATE) | -1.016316 |
| costRatio (GATE, < 1) | 1.022053 |
| oracleCostRatio | 0.978301 |
| meanEta | -1.489416 |
| medianEta | -0.971764 |
| p10Eta | -2.535172 |
| regressionCount (pred > SAH) | 750 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 707 |
| population b meanEta | -1.048096 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
