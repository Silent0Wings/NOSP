# nosp_pred_eval (tree) -- seed42_learned

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -0.048072 |
| costRatio (GATE, < 1) | 1.000899 |
| oracleCostRatio | 0.981292 |
| meanEta | -0.102975 |
| medianEta | 0.000000 |
| p10Eta | -0.002616 |
| regressionCount (pred > SAH) | 6 |
| degenerateCount | 51 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -0.036187 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
