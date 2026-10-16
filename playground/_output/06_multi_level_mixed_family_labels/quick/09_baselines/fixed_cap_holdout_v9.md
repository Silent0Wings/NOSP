# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 9 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 28 |
| etaPooled (GATE) | -0.507588 |
| costRatio (GATE, < 1) | 1.039269 |
| oracleCostRatio | 0.922637 |
| meanEta | -2.577852 |
| medianEta | -0.599731 |
| p10Eta | -2.063553 |
| regressionCount (pred > SAH) | 20 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 27 |
| population b meanEta | -0.668745 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
