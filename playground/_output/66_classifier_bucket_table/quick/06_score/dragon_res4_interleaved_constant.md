# nosp_pred_eval (root) -- dragon_res4_interleaved_constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | 0.289105 |
| costRatio (GATE, < 1) | 0.982423 |
| oracleCostRatio | 0.939202 |
| meanEta | 0.022223 |
| medianEta | 0.244606 |
| p10Eta | -0.684345 |
| regressionCount (pred > SAH) | 5 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -0.106666 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
