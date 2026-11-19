# nosp_pred_eval (root) -- dragon_res4_cap_holdout_seed42_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | 0.873487 |
| costRatio (GATE, < 1) | 0.972555 |
| oracleCostRatio | 0.968580 |
| meanEta | 0.504444 |
| medianEta | 0.827439 |
| p10Eta | -0.069017 |
| regressionCount (pred > SAH) | 115 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 715 |
| population b meanEta | 0.721971 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
