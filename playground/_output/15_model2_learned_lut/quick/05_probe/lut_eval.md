# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 270 |
| etaPooled (GATE) | -0.690995 |
| costRatio (GATE, < 1) | 1.017481 |
| oracleCostRatio | 0.974702 |
| meanEta | -1.382424 |
| medianEta | 0.000000 |
| p10Eta | -2.513347 |
| regressionCount (pred > SAH) | 123 |
| degenerateCount | 27 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 171 |
| population b meanEta | -0.522771 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
