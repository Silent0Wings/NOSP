# nosp_pred_eval (root) -- dragon_res4_interleaved_seed1337_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.855412 |
| costRatio (GATE, < 1) | 0.969333 |
| oracleCostRatio | 0.964149 |
| meanEta | 0.576020 |
| medianEta | 0.756465 |
| p10Eta | -0.050460 |
| regressionCount (pred > SAH) | 71 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 536 |
| population b meanEta | 0.676048 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
