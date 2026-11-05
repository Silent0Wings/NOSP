# nosp_pred_eval (root) -- interleaved_1337_planes

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 4 |
| etaPooled (GATE) | -1.532869 |
| costRatio (GATE, < 1) | 1.036477 |
| oracleCostRatio | 0.976203 |
| meanEta | -4.961307 |
| medianEta | -0.541096 |
| p10Eta | -13.354533 |
| regressionCount (pred > SAH) | 4 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 2 |
| population b meanEta | -0.541096 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
