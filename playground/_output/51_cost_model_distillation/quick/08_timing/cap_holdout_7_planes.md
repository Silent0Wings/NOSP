# nosp_pred_eval (root) -- cap_holdout_7_planes

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 4 |
| etaPooled (GATE) | -0.763933 |
| costRatio (GATE, < 1) | 1.022594 |
| oracleCostRatio | 0.970424 |
| meanEta | -0.512304 |
| medianEta | 0.039445 |
| p10Eta | -1.806355 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 4 |
| population b meanEta | -0.512304 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
