# nosp_pred_eval (root) -- knn-outcome seed=2024 (trained on subset, scored on test)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | -0.450592 |
| costRatio (GATE, < 1) | 1.008788 |
| oracleCostRatio | 0.980497 |
| meanEta | -3.399240 |
| medianEta | -0.342251 |
| p10Eta | -5.665200 |
| regressionCount (pred > SAH) | 411 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 322 |
| population b meanEta | -0.298812 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
