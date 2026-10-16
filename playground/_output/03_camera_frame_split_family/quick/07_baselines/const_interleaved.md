# nosp_pred_eval (root) -- interleaved best constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 24 |
| etaPooled (GATE) | -5.422218 |
| costRatio (GATE, < 1) | 1.048887 |
| oracleCostRatio | 0.990984 |
| meanEta | -0.755929 |
| medianEta | 0.000000 |
| p10Eta | -2.822632 |
| regressionCount (pred > SAH) | 17 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -1.342819 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
