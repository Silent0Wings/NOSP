# nosp_pred_eval (tree) -- interleaved fixed tree of view 36 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 32 |
| etaPooled (GATE) | -0.211743 |
| costRatio (GATE, < 1) | 1.016769 |
| oracleCostRatio | 0.920804 |
| meanEta | -1.435688 |
| medianEta | -0.195127 |
| p10Eta | -0.959985 |
| regressionCount (pred > SAH) | 21 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 31 |
| population b meanEta | -0.322753 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
