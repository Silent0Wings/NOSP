# nosp_pred_eval (root) -- dragon_res4_seed1337_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.877137 |
| costRatio (GATE, < 1) | 0.972477 |
| oracleCostRatio | 0.968622 |
| meanEta | 0.474395 |
| medianEta | 0.788642 |
| p10Eta | -0.055765 |
| regressionCount (pred > SAH) | 29 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 173 |
| population b meanEta | 0.725064 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
