# nosp_pred_eval (root) -- high_depth_complexity_seed1337_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.616293 |
| costRatio (GATE, < 1) | 0.905351 |
| oracleCostRatio | 0.846421 |
| meanEta | 0.873841 |
| medianEta | 1.000000 |
| p10Eta | 0.365102 |
| regressionCount (pred > SAH) | 0 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 192 |
| population b meanEta | 0.858071 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
