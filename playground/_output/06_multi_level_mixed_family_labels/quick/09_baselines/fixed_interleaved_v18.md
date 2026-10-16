# nosp_pred_eval (tree) -- interleaved fixed tree of view 18 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | -0.468764 |
| costRatio (GATE, < 1) | 1.037124 |
| oracleCostRatio | 0.920804 |
| meanEta | -2.400109 |
| medianEta | -0.487114 |
| p10Eta | -1.468830 |
| regressionCount (pred > SAH) | 27 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 31 |
| population b meanEta | -0.584431 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
