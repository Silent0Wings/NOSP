# nosp_pred_eval (root) -- interleaved seed=2024

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 24 |
| etaPooled (GATE) | -9.565547 |
| costRatio (GATE, < 1) | 1.086243 |
| oracleCostRatio | 0.990984 |
| meanEta | -1.159891 |
| medianEta | -0.068000 |
| p10Eta | -3.937753 |
| regressionCount (pred > SAH) | 19 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 15 |
| population b meanEta | -1.989158 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
