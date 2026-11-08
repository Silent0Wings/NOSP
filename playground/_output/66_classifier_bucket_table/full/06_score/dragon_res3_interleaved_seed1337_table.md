# nosp_pred_eval (root) -- dragon_res3_interleaved_seed1337_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.737907 |
| costRatio (GATE, < 1) | 0.983559 |
| oracleCostRatio | 0.977719 |
| meanEta | 0.166984 |
| medianEta | 0.583620 |
| p10Eta | -0.555907 |
| regressionCount (pred > SAH) | 128 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 466 |
| population b meanEta | 0.543114 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
