# nosp_pred_eval (tree) -- interleaved fixed tree of view 533 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 800 |
| etaPooled (GATE) | -0.825520 |
| costRatio (GATE, < 1) | 1.017913 |
| oracleCostRatio | 0.978301 |
| meanEta | -1.318259 |
| medianEta | -0.953826 |
| p10Eta | -2.444549 |
| regressionCount (pred > SAH) | 688 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 707 |
| population b meanEta | -0.864793 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
