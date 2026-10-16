# nosp_pred_eval (tree) -- cap_holdout fixed tree of view 792 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 680 |
| etaPooled (GATE) | -0.321956 |
| costRatio (GATE, < 1) | 1.006897 |
| oracleCostRatio | 0.978579 |
| meanEta | -0.533648 |
| medianEta | -0.323993 |
| p10Eta | -1.775513 |
| regressionCount (pred > SAH) | 438 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 596 |
| population b meanEta | -0.341039 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
