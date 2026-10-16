# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 168 |
| etaPooled (GATE) | 2.729159 |
| costRatio (GATE, < 1) | 1.055883 |
| oracleCostRatio | 1.020476 |
| meanEta | -0.399363 |
| medianEta | 0.000000 |
| p10Eta | -0.011846 |
| regressionCount (pred > SAH) | 80 |
| degenerateCount | 82 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 41 |
| population b meanEta | -0.312767 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
