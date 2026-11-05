# nosp_pred_eval (root) -- cap_holdout_seed7_surrogate

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | -0.208337 |
| costRatio (GATE, < 1) | 1.002819 |
| oracleCostRatio | 0.986469 |
| meanEta | -1.193318 |
| medianEta | 0.014013 |
| p10Eta | -2.062103 |
| regressionCount (pred > SAH) | 443 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 537 |
| population b meanEta | 0.106785 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
