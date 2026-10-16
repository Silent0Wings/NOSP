# nosp_pred_eval (tree) -- interleaved fixed tree of view 28 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | -0.355474 |
| costRatio (GATE, < 1) | 1.028152 |
| oracleCostRatio | 0.920804 |
| meanEta | -1.420007 |
| medianEta | -0.380469 |
| p10Eta | -1.278056 |
| regressionCount (pred > SAH) | 26 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 31 |
| population b meanEta | -0.520272 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
