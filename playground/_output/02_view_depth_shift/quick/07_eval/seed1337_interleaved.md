# nosp_pred_eval (root) -- interleaved seed=1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 24 |
| etaPooled (GATE) | 1.057275 |
| costRatio (GATE, < 1) | 1.006842 |
| oracleCostRatio | 1.006471 |
| meanEta | 0.374840 |
| medianEta | 0.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 5 |
| degenerateCount | 18 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 9 |
| population b meanEta | -0.000427 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
