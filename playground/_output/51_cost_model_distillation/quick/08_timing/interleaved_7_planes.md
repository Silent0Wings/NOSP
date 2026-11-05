# nosp_pred_eval (root) -- interleaved_7_planes

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 4 |
| etaPooled (GATE) | -0.446214 |
| costRatio (GATE, < 1) | 1.010618 |
| oracleCostRatio | 0.976203 |
| meanEta | -3.110519 |
| medianEta | -0.241497 |
| p10Eta | -8.865381 |
| regressionCount (pred > SAH) | 3 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 2 |
| population b meanEta | 0.007879 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
