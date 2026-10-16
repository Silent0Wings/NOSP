# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 2 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 28 |
| etaPooled (GATE) | -1.161485 |
| costRatio (GATE, < 1) | 1.089856 |
| oracleCostRatio | 0.922637 |
| meanEta | -4.132070 |
| medianEta | -0.882479 |
| p10Eta | -3.325816 |
| regressionCount (pred > SAH) | 27 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 27 |
| population b meanEta | -1.356936 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
