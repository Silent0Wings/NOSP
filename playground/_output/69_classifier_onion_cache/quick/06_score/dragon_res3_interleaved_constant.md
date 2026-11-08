# nosp_pred_eval (root) -- dragon_res3_interleaved_constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.073588 |
| costRatio (GATE, < 1) | 1.002901 |
| oracleCostRatio | 0.960582 |
| meanEta | -0.076632 |
| medianEta | 0.157576 |
| p10Eta | -1.128812 |
| regressionCount (pred > SAH) | 7 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -0.225292 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
