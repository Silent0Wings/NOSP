# nosp_pred_eval (tree) -- interleaved fixed tree of view 399 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 800 |
| etaPooled (GATE) | -0.058650 |
| costRatio (GATE, < 1) | 1.001273 |
| oracleCostRatio | 0.978301 |
| meanEta | -0.214867 |
| medianEta | -0.004449 |
| p10Eta | -1.449001 |
| regressionCount (pred > SAH) | 407 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 707 |
| population b meanEta | -0.069471 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
