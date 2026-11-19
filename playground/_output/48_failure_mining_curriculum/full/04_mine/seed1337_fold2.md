# nosp_pred_eval (tree) -- seed1337_fold2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 36 |
| etaPooled (GATE) | -1.180738 |
| costRatio (GATE, < 1) | 1.024009 |
| oracleCostRatio | 0.979666 |
| meanEta | -1.370011 |
| medianEta | -1.116095 |
| p10Eta | -2.460315 |
| regressionCount (pred > SAH) | 35 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 34 |
| population b meanEta | -1.298818 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
