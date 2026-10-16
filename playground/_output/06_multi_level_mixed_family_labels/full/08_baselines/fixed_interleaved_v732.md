# nosp_pred_eval (tree) -- interleaved fixed tree of view 732 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 800 |
| etaPooled (GATE) | -0.973545 |
| costRatio (GATE, < 1) | 1.021125 |
| oracleCostRatio | 0.978301 |
| meanEta | -1.442181 |
| medianEta | -0.930285 |
| p10Eta | -3.617875 |
| regressionCount (pred > SAH) | 576 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 707 |
| population b meanEta | -0.990041 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
