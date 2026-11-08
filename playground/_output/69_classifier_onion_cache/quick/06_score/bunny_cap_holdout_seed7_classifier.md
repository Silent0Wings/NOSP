# nosp_pred_eval (root) -- bunny_cap_holdout_seed7_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -1.902840 |
| costRatio (GATE, < 1) | 1.055025 |
| oracleCostRatio | 0.971083 |
| meanEta | -3.612639 |
| medianEta | -0.808531 |
| p10Eta | -10.122389 |
| regressionCount (pred > SAH) | 15 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 12 |
| population b meanEta | -1.029231 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
