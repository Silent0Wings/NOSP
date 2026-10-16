# nosp_pred_eval (tree) -- interleaved seed=2024

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 100 |
| etaPooled (GATE) | -1.073081 |
| costRatio (GATE, < 1) | 1.022127 |
| oracleCostRatio | 0.979380 |
| meanEta | -1.480861 |
| medianEta | -0.972406 |
| p10Eta | -3.577368 |
| regressionCount (pred > SAH) | 87 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 84 |
| population b meanEta | -1.109514 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
