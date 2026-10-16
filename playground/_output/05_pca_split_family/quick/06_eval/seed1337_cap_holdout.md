# nosp_pred_eval (root) -- cap_holdout seed=1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 30 |
| etaPooled (GATE) | 1.876624 |
| costRatio (GATE, < 1) | 1.044548 |
| oracleCostRatio | 1.023738 |
| meanEta | -1.130930 |
| medianEta | 0.000000 |
| p10Eta | -2.661370 |
| regressionCount (pred > SAH) | 20 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 10 |
| population b meanEta | 0.028772 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
