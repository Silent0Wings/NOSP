# nosp_pred_eval (tree) -- interleaved fixed tree of view 466 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 800 |
| etaPooled (GATE) | -7.549133 |
| costRatio (GATE, < 1) | 1.163807 |
| oracleCostRatio | 0.978301 |
| meanEta | -12.399520 |
| medianEta | -7.498443 |
| p10Eta | -17.459953 |
| regressionCount (pred > SAH) | 795 |
| degenerateCount | 13 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 707 |
| population b meanEta | -7.639972 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
