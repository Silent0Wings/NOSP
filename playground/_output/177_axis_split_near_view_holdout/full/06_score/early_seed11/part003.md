# nosp_pred_eval (root) -- early_seed11 part 3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.864770 |
| costRatio (GATE, < 1) | 0.970046 |
| oracleCostRatio | 0.965362 |
| meanEta | -0.334560 |
| medianEta | 1.000000 |
| p10Eta | -0.009443 |
| regressionCount (pred > SAH) | 114 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 254 |
| population b meanEta | 0.822997 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
