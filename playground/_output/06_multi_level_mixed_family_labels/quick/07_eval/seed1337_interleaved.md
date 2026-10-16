# nosp_pred_eval (tree) -- interleaved seed=1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 4 |
| etaPooled (GATE) | -0.547995 |
| costRatio (GATE, < 1) | 1.037610 |
| oracleCostRatio | 0.931368 |
| meanEta | -0.489471 |
| medianEta | -0.466247 |
| p10Eta | -0.902567 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 1 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 4 |
| population b meanEta | -0.489471 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
