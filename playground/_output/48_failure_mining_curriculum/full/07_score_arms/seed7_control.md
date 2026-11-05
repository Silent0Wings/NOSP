# nosp_pred_eval (tree) -- seed7_control

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -0.931494 |
| costRatio (GATE, < 1) | 1.017427 |
| oracleCostRatio | 0.981292 |
| meanEta | -1.957611 |
| medianEta | -0.982587 |
| p10Eta | -3.337666 |
| regressionCount (pred > SAH) | 53 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.035966 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
