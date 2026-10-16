# nosp_pred_eval (tree) -- interleaved fixed tree of view 8 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | -0.456919 |
| costRatio (GATE, < 1) | 1.036186 |
| oracleCostRatio | 0.920804 |
| meanEta | -1.663910 |
| medianEta | -0.377419 |
| p10Eta | -1.312291 |
| regressionCount (pred > SAH) | 27 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 31 |
| population b meanEta | -0.556322 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
