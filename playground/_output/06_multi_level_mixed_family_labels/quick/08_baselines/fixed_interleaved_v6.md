# nosp_pred_eval (tree) -- interleaved fixed tree of view 6 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | -0.431892 |
| costRatio (GATE, < 1) | 1.034204 |
| oracleCostRatio | 0.920804 |
| meanEta | -1.585972 |
| medianEta | -0.371116 |
| p10Eta | -1.929091 |
| regressionCount (pred > SAH) | 28 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 31 |
| population b meanEta | -0.623043 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
