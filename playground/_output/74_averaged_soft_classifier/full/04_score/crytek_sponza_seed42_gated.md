# nosp_pred_eval (root) -- crytek_sponza_seed42_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.978367 |
| costRatio (GATE, < 1) | 0.919210 |
| oracleCostRatio | 0.917424 |
| meanEta | 0.948379 |
| medianEta | 1.000000 |
| p10Eta | 0.847357 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 209 |
| population b meanEta | 0.963490 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
