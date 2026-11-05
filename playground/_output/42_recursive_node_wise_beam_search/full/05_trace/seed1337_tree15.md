# nosp_pred_eval (tree) -- seed1337_tree15

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -1.829640 |
| costRatio (GATE, < 1) | 1.034230 |
| oracleCostRatio | 0.981292 |
| meanEta | -3.548406 |
| medianEta | -1.916078 |
| p10Eta | -6.254517 |
| regressionCount (pred > SAH) | 60 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.814971 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
