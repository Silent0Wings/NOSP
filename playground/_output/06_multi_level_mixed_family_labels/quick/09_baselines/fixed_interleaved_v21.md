# nosp_pred_eval (tree) -- interleaved fixed tree of view 21 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | -1.130485 |
| costRatio (GATE, < 1) | 1.089530 |
| oracleCostRatio | 0.920804 |
| meanEta | -3.617111 |
| medianEta | -1.154666 |
| p10Eta | -3.393840 |
| regressionCount (pred > SAH) | 29 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 31 |
| population b meanEta | -1.328606 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
