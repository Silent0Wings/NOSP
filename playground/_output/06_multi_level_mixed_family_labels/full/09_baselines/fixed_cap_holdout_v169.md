# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 169 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 680 |
| etaPooled (GATE) | -0.637545 |
| costRatio (GATE, < 1) | 1.013657 |
| oracleCostRatio | 0.978579 |
| meanEta | -1.224688 |
| medianEta | -0.773757 |
| p10Eta | -2.143970 |
| regressionCount (pred > SAH) | 545 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 596 |
| population b meanEta | -0.670892 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
