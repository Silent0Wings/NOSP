# nosp_pred_eval (root) -- cap_holdout_seed1337_surrogate

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -1.729320 |
| costRatio (GATE, < 1) | 1.050007 |
| oracleCostRatio | 0.971083 |
| meanEta | -3.818558 |
| medianEta | -0.405621 |
| p10Eta | -11.434058 |
| regressionCount (pred > SAH) | 12 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 12 |
| population b meanEta | -0.708877 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
