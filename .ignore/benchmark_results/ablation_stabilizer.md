# Stabilizer ablation (`stabilizer-ablation`)

Mesh: C:\Users\Gica\Github_Clones\NOSP-\external/3d/bunny.obj.txt (4968 triangles). Ray grid M 32. Predictor = the oracle best axis-aligned split of each frame (PlaneRetentionProbe::ScorePose), fed to SplitStabilizer at confidence 1.0 (as DynamicPartitionController does). `on` = SplitStabilizer (K 3, margin 0.15, EMA alpha 0.25, deadband 0.02, max 15 rebuilds/s); `off` = rebuild whenever the raw (axis, offset) changes. Cost = the held tree traced on the frame's rays, / C_SAH (lower is better). Regret = cost / oracle axis-winner cost - 1 (the oracle rebuilds every frame for free). delta = paired mean of (on - off) / C_SAH, positive = the stabilizer costs ray-traversal quality. CIs: percentile bootstrap over frames (frames are autocorrelated: optimistic).

| path | arm | frames | rebuilds | rebuilds/s | suppressed | axis switches | cost / C_SAH [95% CI] | regret vs oracle [95% CI] |
|---|---|---:|---:|---:|---:|---:|---|---|
| static | on | 300 | 1 | 0.20 | 0 | 0 | 0.9794 [0.9794, 0.9794] | 0.0000 [0.0000, 0.0000] |
| static | off | 300 | 1 | 0.20 | 0 | 0 | 0.9794 [0.9794, 0.9794] | 0.0000 [0.0000, 0.0000] |
| slow_orbit | on | 300 | 45 | 9.00 | 57 | 15 | 1.0063 [1.0043, 1.0083] | 0.0185 [0.0171, 0.0199] |
| slow_orbit | off | 300 | 86 | 17.20 | 0 | 31 | 0.9880 [0.9870, 0.9889] | 0.0000 [0.0000, 0.0000] |
| fast_orbit | on | 300 | 60 | 12.00 | 127 | 13 | 1.0097 [1.0076, 1.0117] | 0.0224 [0.0206, 0.0243] |
| fast_orbit | off | 300 | 213 | 42.60 | 0 | 47 | 0.9877 [0.9864, 0.9889] | 0.0000 [0.0000, 0.0000] |
| jitter | on | 300 | 1 | 0.20 | 0 | 0 | 0.9778 [0.9775, 0.9780] | 0.0000 [0.0000, 0.0000] |
| jitter | off | 300 | 1 | 0.20 | 0 | 0 | 0.9778 [0.9775, 0.9781] | 0.0000 [0.0000, 0.0000] |
| revisit | on | 300 | 55 | 11.00 | 93 | 18 | 1.0106 [1.0084, 1.0129] | 0.0218 [0.0199, 0.0237] |
| revisit | off | 300 | 151 | 30.20 | 0 | 46 | 0.9891 [0.9880, 0.9901] | 0.0000 [0.0000, 0.0000] |
| teleport | on | 300 | 14 | 2.80 | 13 | 5 | 0.9943 [0.9926, 0.9962] | 0.0190 [0.0173, 0.0208] |
| teleport | off | 300 | 12 | 2.40 | 0 | 5 | 0.9758 [0.9750, 0.9766] | 0.0000 [0.0000, 0.0000] |

| path | delta (on - off) / C_SAH [95% CI] | rebuilds saved |
|---|---|---:|
| static | 0.00000 [0.00000, 0.00000] | 0 |
| slow_orbit | 0.01829 [0.01688, 0.01971] | 41 |
| fast_orbit | 0.02208 [0.02022, 0.02391] | 153 |
| jitter | 0.00000 [0.00000, 0.00000] | 0 |
| revisit | 0.02156 [0.01966, 0.02340] | 96 |
| teleport | 0.01853 [0.01691, 0.02019] | -2 |

Conclusion (fill after the RUN): the hysteresis earns its place if `rebuilds saved` is large while the delta CI stays near 0; a positive delta CI means it pays for fewer rebuilds with worse traversal cost.

Result (filled 2026-11-20 from the table above): the hysteresis pays for fewer rebuilds with worse traversal cost. On every moving path it saves rebuilds (41 on the slow orbit, 153 on the fast orbit, 96 on revisits) but its delta CI lies entirely above 0: 1.8 to 2.2 % of C_SAH worse. On static and jittered paths it changes nothing; on teleports it saves no rebuild (-2) and is 1.9 % worse. Whether that trade is worth it depends on the rebuild cost, which this table does not measure.
