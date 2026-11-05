# nosp_pred_eval (tree) -- seed1337_tree24

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -3.308562 |
| costRatio (GATE, < 1) | 1.061898 |
| oracleCostRatio | 0.981292 |
| meanEta | -6.278986 |
| medianEta | -3.825492 |
| p10Eta | -9.170997 |
| regressionCount (pred > SAH) | 60 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -3.498414 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
