# nosp_pred_eval (root) -- dragon_res4_cap_holdout_seed1337_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 900 |
| etaPooled (GATE) | 0.887228 |
| costRatio (GATE, < 1) | 0.972123 |
| oracleCostRatio | 0.968580 |
| meanEta | 0.455688 |
| medianEta | 0.763666 |
| p10Eta | -0.035300 |
| regressionCount (pred > SAH) | 116 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 715 |
| population b meanEta | 0.688062 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
