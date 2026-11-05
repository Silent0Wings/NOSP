# nosp_pred_eval (tree) -- seed1337_tree22

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -3.440019 |
| costRatio (GATE, < 1) | 1.064357 |
| oracleCostRatio | 0.981292 |
| meanEta | -6.744367 |
| medianEta | -3.350051 |
| p10Eta | -13.808573 |
| regressionCount (pred > SAH) | 60 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -3.483193 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
