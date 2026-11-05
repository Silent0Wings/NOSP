# nosp_pred_eval (tree) -- seed42_fold2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 36 |
| etaPooled (GATE) | -1.107357 |
| costRatio (GATE, < 1) | 1.022495 |
| oracleCostRatio | 0.979686 |
| meanEta | -1.711298 |
| medianEta | -1.063490 |
| p10Eta | -3.601613 |
| regressionCount (pred > SAH) | 36 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 32 |
| population b meanEta | -1.072569 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
