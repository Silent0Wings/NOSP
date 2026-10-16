# nosp_pred_eval (root) -- interleaved seed=1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 24 |
| etaPooled (GATE) | -0.688544 |
| costRatio (GATE, < 1) | 1.019810 |
| oracleCostRatio | 0.971229 |
| meanEta | -0.433882 |
| medianEta | -0.014493 |
| p10Eta | -2.064925 |
| regressionCount (pred > SAH) | 13 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 19 |
| population b meanEta | -0.395430 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
