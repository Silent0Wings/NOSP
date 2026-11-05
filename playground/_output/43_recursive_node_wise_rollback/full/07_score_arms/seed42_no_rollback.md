# nosp_pred_eval (tree) -- seed42_no_rollback

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -1.588747 |
| costRatio (GATE, < 1) | 1.029723 |
| oracleCostRatio | 0.981292 |
| meanEta | -3.353483 |
| medianEta | -1.696771 |
| p10Eta | -5.104919 |
| regressionCount (pred > SAH) | 59 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.618057 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
