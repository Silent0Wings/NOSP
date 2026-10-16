# nosp_pred_eval (tree) -- interleaved fixed tree of view 31 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | -0.304655 |
| costRatio (GATE, < 1) | 1.024127 |
| oracleCostRatio | 0.920804 |
| meanEta | -2.015948 |
| medianEta | -0.264074 |
| p10Eta | -1.710282 |
| regressionCount (pred > SAH) | 22 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 31 |
| population b meanEta | -0.407630 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
