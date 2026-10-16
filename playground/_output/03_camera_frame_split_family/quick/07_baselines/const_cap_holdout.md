# nosp_pred_eval (root) -- cap_holdout best constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 30 |
| etaPooled (GATE) | 105.171532 |
| costRatio (GATE, < 1) | 1.062642 |
| oracleCostRatio | 1.000596 |
| meanEta | -0.841650 |
| medianEta | -0.269170 |
| p10Eta | -3.490381 |
| regressionCount (pred > SAH) | 25 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 17 |
| population b meanEta | -1.290464 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
