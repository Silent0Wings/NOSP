# nosp_pred_eval (tree) -- interleaved fixed tree of view 333 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 800 |
| etaPooled (GATE) | -0.195487 |
| costRatio (GATE, < 1) | 1.004242 |
| oracleCostRatio | 0.978301 |
| meanEta | -0.408472 |
| medianEta | -0.236313 |
| p10Eta | -1.026892 |
| regressionCount (pred > SAH) | 570 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 707 |
| population b meanEta | -0.193454 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
