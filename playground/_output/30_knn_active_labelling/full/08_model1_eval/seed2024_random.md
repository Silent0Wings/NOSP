# nosp_pred_eval (root) -- random seed=2024 (trained on subset, scored on test)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | -0.446862 |
| costRatio (GATE, < 1) | 1.008715 |
| oracleCostRatio | 0.980497 |
| meanEta | -3.571233 |
| medianEta | -0.270382 |
| p10Eta | -6.055601 |
| regressionCount (pred > SAH) | 406 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 322 |
| population b meanEta | -0.187159 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
