# nosp_pred_eval (root) -- interleaved_42_planes

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | 0.182031 |
| costRatio (GATE, < 1) | 0.997929 |
| oracleCostRatio | 0.988621 |
| meanEta | -1.057835 |
| medianEta | -0.081398 |
| p10Eta | -2.311210 |
| regressionCount (pred > SAH) | 17 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 12 |
| population b meanEta | 0.135743 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
