# nosp_pred_eval (root) -- dragon_res3_interleaved_seed7_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.861923 |
| costRatio (GATE, < 1) | 0.980796 |
| oracleCostRatio | 0.977719 |
| meanEta | 0.273738 |
| medianEta | 0.699701 |
| p10Eta | -0.456642 |
| regressionCount (pred > SAH) | 122 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 466 |
| population b meanEta | 0.612879 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
