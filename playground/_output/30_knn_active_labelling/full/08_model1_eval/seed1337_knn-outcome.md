# nosp_pred_eval (root) -- knn-outcome seed=1337 (trained on subset, scored on test)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | -0.453835 |
| costRatio (GATE, < 1) | 1.008851 |
| oracleCostRatio | 0.980497 |
| meanEta | -3.534692 |
| medianEta | -0.440073 |
| p10Eta | -5.139189 |
| regressionCount (pred > SAH) | 423 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 322 |
| population b meanEta | -0.340145 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
