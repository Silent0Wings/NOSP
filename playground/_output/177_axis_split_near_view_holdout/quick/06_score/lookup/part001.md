# nosp_pred_eval (root) -- lookup part 1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 480 |
| etaPooled (GATE) | 0.463963 |
| costRatio (GATE, < 1) | 0.990940 |
| oracleCostRatio | 0.980473 |
| meanEta | 0.315483 |
| medianEta | 1.000000 |
| p10Eta | -1.000000 |
| regressionCount (pred > SAH) | 98 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 290 |
| population b meanEta | 0.304363 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
