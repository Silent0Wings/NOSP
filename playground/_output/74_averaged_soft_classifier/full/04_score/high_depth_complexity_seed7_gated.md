# nosp_pred_eval (root) -- high_depth_complexity_seed7_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.785595 |
| costRatio (GATE, < 1) | 0.879349 |
| oracleCostRatio | 0.846421 |
| meanEta | 0.928681 |
| medianEta | 1.000000 |
| p10Eta | 0.666667 |
| regressionCount (pred > SAH) | 0 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 192 |
| population b meanEta | 0.919766 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
