# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 168 |
| etaPooled (GATE) | 3.440432 |
| costRatio (GATE, < 1) | 1.070448 |
| oracleCostRatio | 1.020476 |
| meanEta | -1.046422 |
| medianEta | 0.000000 |
| p10Eta | -1.571528 |
| regressionCount (pred > SAH) | 131 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 41 |
| population b meanEta | -0.589560 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
