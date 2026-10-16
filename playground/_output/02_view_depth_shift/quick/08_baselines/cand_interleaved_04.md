# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 2.957317 |
| costRatio (GATE, < 1) | 1.056621 |
| oracleCostRatio | 1.019146 |
| meanEta | -2.345553 |
| medianEta | 0.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 53 |
| degenerateCount | 133 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.357036 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
