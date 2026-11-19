# nosp_pred_eval (tree) -- seed1337_tree2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -1.657497 |
| costRatio (GATE, < 1) | 1.031009 |
| oracleCostRatio | 0.981292 |
| meanEta | -2.665580 |
| medianEta | -1.553719 |
| p10Eta | -6.890316 |
| regressionCount (pred > SAH) | 59 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.667305 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
