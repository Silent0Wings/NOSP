# nosp_pred_eval (root) -- dragon_res3_interleaved_seed42_classifier

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.848249 |
| costRatio (GATE, < 1) | 0.981100 |
| oracleCostRatio | 0.977719 |
| meanEta | 0.224760 |
| medianEta | 0.707767 |
| p10Eta | -0.455606 |
| regressionCount (pred > SAH) | 116 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 466 |
| population b meanEta | 0.633300 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
