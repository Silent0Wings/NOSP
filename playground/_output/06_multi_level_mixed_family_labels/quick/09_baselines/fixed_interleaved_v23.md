# nosp_pred_eval (tree) -- interleaved fixed tree of view 23 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | -0.353181 |
| costRatio (GATE, < 1) | 1.027970 |
| oracleCostRatio | 0.920804 |
| meanEta | -2.426090 |
| medianEta | -0.330154 |
| p10Eta | -1.187766 |
| regressionCount (pred > SAH) | 24 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 31 |
| population b meanEta | -0.568911 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
