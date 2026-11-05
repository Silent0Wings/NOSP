# nosp_pred_eval (tree) -- seed1337_tree12

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -1.794301 |
| costRatio (GATE, < 1) | 1.033568 |
| oracleCostRatio | 0.981292 |
| meanEta | -3.536595 |
| medianEta | -1.842123 |
| p10Eta | -5.867764 |
| regressionCount (pred > SAH) | 60 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.850474 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
