# nosp_pred_eval (root) -- dragon_res3_interleaved_seed42_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.762615 |
| costRatio (GATE, < 1) | 0.983008 |
| oracleCostRatio | 0.977719 |
| meanEta | 0.209540 |
| medianEta | 0.591443 |
| p10Eta | -0.548459 |
| regressionCount (pred > SAH) | 121 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 466 |
| population b meanEta | 0.563635 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
