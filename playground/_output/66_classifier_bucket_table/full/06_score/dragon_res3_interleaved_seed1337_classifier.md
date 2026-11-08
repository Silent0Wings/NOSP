# nosp_pred_eval (root) -- dragon_res3_interleaved_seed1337_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.858411 |
| costRatio (GATE, < 1) | 0.980874 |
| oracleCostRatio | 0.977719 |
| meanEta | 0.228982 |
| medianEta | 0.702634 |
| p10Eta | -0.458612 |
| regressionCount (pred > SAH) | 127 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 466 |
| population b meanEta | 0.606918 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
