# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 2.721433 |
| costRatio (GATE, < 1) | 1.052105 |
| oracleCostRatio | 1.019146 |
| meanEta | -1.370628 |
| medianEta | 0.000000 |
| p10Eta | -0.858611 |
| regressionCount (pred > SAH) | 75 |
| degenerateCount | 116 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.658297 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
