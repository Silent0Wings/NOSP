# nosp_pred_eval (tree) -- interleaved fixed tree of view 3 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | -1.051901 |
| costRatio (GATE, < 1) | 1.083306 |
| oracleCostRatio | 0.920804 |
| meanEta | -2.933221 |
| medianEta | -1.070259 |
| p10Eta | -3.449819 |
| regressionCount (pred > SAH) | 30 |
| degenerateCount | 2 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 31 |
| population b meanEta | -1.336348 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
