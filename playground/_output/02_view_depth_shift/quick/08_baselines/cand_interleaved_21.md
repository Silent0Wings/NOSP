# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 3.577822 |
| costRatio (GATE, < 1) | 1.068501 |
| oracleCostRatio | 1.019146 |
| meanEta | -1.060690 |
| medianEta | 0.000000 |
| p10Eta | -1.939381 |
| regressionCount (pred > SAH) | 150 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.797811 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
