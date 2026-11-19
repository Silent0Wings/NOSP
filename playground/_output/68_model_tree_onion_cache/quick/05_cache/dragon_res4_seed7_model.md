# nosp_pred_eval (tree) -- dragon_res4_seed7_model

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | -0.355670 |
| costRatio (GATE, < 1) | 1.022442 |
| oracleCostRatio | 0.936901 |
| meanEta | -0.354141 |
| medianEta | -0.274309 |
| p10Eta | -0.972866 |
| regressionCount (pred > SAH) | 5 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -0.354141 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
