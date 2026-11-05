# nosp_pred_eval (tree) -- seed1337_fold0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 36 |
| etaPooled (GATE) | -0.928483 |
| costRatio (GATE, < 1) | 1.018773 |
| oracleCostRatio | 0.979781 |
| meanEta | -1.784401 |
| medianEta | -0.891236 |
| p10Eta | -2.829044 |
| regressionCount (pred > SAH) | 34 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 33 |
| population b meanEta | -0.852779 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
