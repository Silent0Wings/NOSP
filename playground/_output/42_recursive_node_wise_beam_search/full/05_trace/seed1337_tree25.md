# nosp_pred_eval (tree) -- seed1337_tree25

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -4.212724 |
| costRatio (GATE, < 1) | 1.078813 |
| oracleCostRatio | 0.981292 |
| meanEta | -8.203644 |
| medianEta | -4.463393 |
| p10Eta | -13.463917 |
| regressionCount (pred > SAH) | 60 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -4.419526 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
