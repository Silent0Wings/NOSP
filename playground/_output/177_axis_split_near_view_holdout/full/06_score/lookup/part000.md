# nosp_pred_eval (root) -- lookup part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.713865 |
| costRatio (GATE, < 1) | 0.983707 |
| oracleCostRatio | 0.977177 |
| meanEta | 0.008477 |
| medianEta | 0.789780 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 135 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 288 |
| population b meanEta | 0.607420 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
