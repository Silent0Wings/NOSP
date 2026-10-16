# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 849 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 680 |
| etaPooled (GATE) | -0.586974 |
| costRatio (GATE, < 1) | 1.012574 |
| oracleCostRatio | 0.978579 |
| meanEta | -0.854674 |
| medianEta | -0.574950 |
| p10Eta | -2.128401 |
| regressionCount (pred > SAH) | 525 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 596 |
| population b meanEta | -0.599926 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
