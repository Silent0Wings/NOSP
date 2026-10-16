# nosp_pred_eval (tree) -- interleaved fixed tree of view 26 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | -0.312615 |
| costRatio (GATE, < 1) | 1.024758 |
| oracleCostRatio | 0.920804 |
| meanEta | -1.583706 |
| medianEta | -0.326334 |
| p10Eta | -1.135260 |
| regressionCount (pred > SAH) | 23 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 31 |
| population b meanEta | -0.443289 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
