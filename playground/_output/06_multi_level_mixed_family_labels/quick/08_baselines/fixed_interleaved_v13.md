# nosp_pred_eval (tree) -- interleaved fixed tree of view 13 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | -0.578934 |
| costRatio (GATE, < 1) | 1.045849 |
| oracleCostRatio | 0.920804 |
| meanEta | -2.155493 |
| medianEta | -0.469859 |
| p10Eta | -1.895215 |
| regressionCount (pred > SAH) | 29 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 31 |
| population b meanEta | -0.761349 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
