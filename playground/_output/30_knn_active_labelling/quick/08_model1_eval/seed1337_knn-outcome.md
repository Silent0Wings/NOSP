# nosp_pred_eval (root) -- knn-outcome seed=1337 (trained on subset, scored on test)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -0.690999 |
| costRatio (GATE, < 1) | 1.026923 |
| oracleCostRatio | 0.961037 |
| meanEta | -2.395571 |
| medianEta | -0.478038 |
| p10Eta | -4.178084 |
| regressionCount (pred > SAH) | 43 |
| degenerateCount | 1 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 52 |
| population b meanEta | -1.194444 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
