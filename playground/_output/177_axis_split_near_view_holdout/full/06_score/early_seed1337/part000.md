# nosp_pred_eval (root) -- early_seed1337 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.153529 |
| costRatio (GATE, < 1) | 0.996496 |
| oracleCostRatio | 0.977177 |
| meanEta | -14.209249 |
| medianEta | 0.478584 |
| p10Eta | -2.473922 |
| regressionCount (pred > SAH) | 132 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 288 |
| population b meanEta | 0.052301 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
