# nosp_pred_eval (tree) -- interleaved fixed tree of view 39 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | -0.573330 |
| costRatio (GATE, < 1) | 1.045405 |
| oracleCostRatio | 0.920804 |
| meanEta | -2.534244 |
| medianEta | -0.518729 |
| p10Eta | -1.951420 |
| regressionCount (pred > SAH) | 26 |
| degenerateCount | 6 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 31 |
| population b meanEta | -0.773295 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
