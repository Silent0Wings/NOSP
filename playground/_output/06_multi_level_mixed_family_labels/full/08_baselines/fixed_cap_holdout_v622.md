# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 622 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 680 |
| etaPooled (GATE) | -0.876200 |
| costRatio (GATE, < 1) | 1.018769 |
| oracleCostRatio | 0.978579 |
| meanEta | -1.408536 |
| medianEta | -0.966869 |
| p10Eta | -2.543279 |
| regressionCount (pred > SAH) | 593 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 596 |
| population b meanEta | -0.898253 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
