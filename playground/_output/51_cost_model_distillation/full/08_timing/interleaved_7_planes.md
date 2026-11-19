# nosp_pred_eval (root) -- interleaved_7_planes

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | 0.552205 |
| costRatio (GATE, < 1) | 0.993716 |
| oracleCostRatio | 0.988621 |
| meanEta | -0.196275 |
| medianEta | 0.224195 |
| p10Eta | -2.296445 |
| regressionCount (pred > SAH) | 14 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 12 |
| population b meanEta | 0.485230 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
