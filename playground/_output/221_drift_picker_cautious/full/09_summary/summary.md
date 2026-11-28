# 221_drift_picker_cautious - summary (full run)

Deciding number: the picker's update time over the growth rule's, worst of 3 timed model(s), median over 12 fresh meshes: 0.9213 (+7.9 % faster; the 95 % range ends at 0.9390; both must be below 1). Tree cost against the growth rule: -2.15 % at the median, +5.04 % on the worst mesh (limits 1 % and 3 %).

gate: Idea 221 gate C with four legs (owner pick, decision 358). On the held paths of the fresh held meshes, timed with features and inference inside the number, worst of the timed seeds: for every run, every leg must hold. Legs: (1) faster_than_growth: the picker's time over the growth rule's (growth:2.5) has median below 1 over meshes and its 95 % range upper end below 1; (2) below_engine_time: median over meshes below 1 against the engine rule; (3) tree_within_tolerance: the tree cost (SAH sum over the 400 frames) of the picker against the growth rule has median over meshes at most 1.0 % worse and no mesh more than 3.0 % worse; (4) aa_control_ok: the engine rule timed twice has ratio within 1.5 % of 1 and half-width at most 1.5 %. A failed A/A control ends the run INCOMPLETE.

Gate C with four legs, owner's pick (decision 358, 2026-11-28). Held paths of fresh meshes; the gated arm is picked on the timed models with half the tolerance on validation.

Decision: FAIL (every run must satisfy faster_than_growth == 1 and below_engine_time == 1 and tree_within_tolerance == 1 and aa_control_ok == 1: 0/1 pass).

- faster_than_growth: met
- below_engine_time: met
- tree_within_tolerance: not met
- aa_control_ok: met

Gated arm: single::mlp_ratio_h8_k0::10 (single arm, setting mlp_ratio_h8_k0, threshold 0.4055); picked on the timed models (tree at most 0.5 % at the median and 1.5 % on the worst validation mesh, every seed); the count predicted 8.44 % net saving. Oracle ratio R* 1.5. A/A control (engine rule timed twice): ratio 0.9908, half-width 0.0095.

## Every arm on the held paths (time over the growth rule: median over meshes, 95 % range; tree against growth)

| arm | time / growth | 95 % range | tree median | tree worst mesh | us per frame | rebuilt nodes per frame |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 1.4174 | 1.3663 to 1.4874 | -1.74 % | +1.65 % | 32.69 | 101.90 |
| picker_s1337 | 0.9213 | 0.9003 to 0.9390 | -2.15 % | +0.81 % | 21.14 | 41.03 |
| picker_s2024 | 0.9169 | 0.8983 to 0.9346 | -2.43 % | +5.04 % | 21.03 | 40.87 |
| picker_s7 | 0.9177 | 0.8937 to 0.9386 | -2.34 % | +4.86 % | 21.03 | 40.64 |
| other_gbt | 0.9125 | 0.8964 to 0.9265 | -1.54 % | +2.34 % | 20.90 | 38.95 |
| other_rf | 0.9528 | 0.8824 to 1.0395 | -2.05 % | +0.98 % | 22.04 | 46.84 |
| idea217_rf_ratio_t2_d4 | 0.8893 | 0.8700 to 0.9059 | -1.46 % | +1.17 % | 20.37 | 35.31 |
| perfect | 0.7253 | 0.7073 to 0.7552 | -8.46 % | +0.90 % | 16.89 | 18.14 |
| growth | 1.0000 | 1.0000 to 1.0000 | +0.00 % | +0.00 % | 22.97 | 65.09 |

Gap closed between the growth rule and the perfect picker (the oracle's roots replayed at no decision cost): 30 %.

## Per model of the gated arm and per mesh (time over growth; tree against growth)

| model arm | median time | range end | tree median | H1_T100k_1 | H1_T100k_2 | H1_T100k_3 | H2_T100k_1 | H2_T100k_2 | H2_T100k_3 | H3_T100k_2 | H4_T100k_1 | H4_T100k_2 | H4_T100k_3 | HS1_T100k_1 | HS1_T100k_3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| picker_s1337 (worst) | 0.9213 | 0.9390 | -2.15 % | 0.946 / +0.5 % | 0.920 / -1.9 % | 0.936 / -0.8 % | 0.911 / +0.8 % | 0.951 / -1.9 % | 0.925 / -2.4 % | 0.922 / -4.1 % | 0.930 / -1.5 % | 0.872 / -4.2 % | 0.917 / -5.5 % | 0.899 / -2.4 % | 0.892 / -7.0 % |
| picker_s2024 | 0.9169 | 0.9346 | -2.43 % | 0.935 / +0.8 % | 0.910 / -2.3 % | 0.919 / -9.9 % | 0.936 / +0.3 % | 0.939 / +5.0 % | 0.919 / -2.6 % | 0.915 / -4.5 % | 0.932 / -1.2 % | 0.870 / -3.7 % | 0.905 / -6.0 % | 0.909 / -1.9 % | 0.887 / -7.1 % |
| picker_s7 | 0.9177 | 0.9386 | -2.34 % | 0.918 / +0.4 % | 0.917 / -2.2 % | 0.940 / -9.1 % | 0.935 / -0.7 % | 0.937 / +4.9 % | 0.918 / -2.4 % | 0.920 / -4.7 % | 0.932 / -1.4 % | 0.868 / -4.3 % | 0.901 / -8.0 % | 0.905 / -2.3 % | 0.875 / -7.2 % |

## Time by part per frame (profile pass; microseconds and share of the arm's frame)

| arm | the refit | the area terms | the input build | the inference | the root choice | the subtree rebuilds | the second refit | the rest of the frame | total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 16.11 (49 %) | 2.77 (8 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 13.48 (41 %) | 0.36 (1 %) | 0.03 (0 %) | 32.75 |
| growth | 14.18 (64 %) | 0.09 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.05 (0 %) | 6.97 (31 %) | 0.83 (4 %) | 0.03 (0 %) | 22.15 |
| picker_s1337 | 13.67 (69 %) | 0.11 (1 %) | 0.49 (2 %) | 0.31 (2 %) | 0.05 (0 %) | 4.66 (23 %) | 0.49 (2 %) | 0.09 (0 %) | 19.86 |
| other_gbt | 13.15 (68 %) | 0.11 (1 %) | 0.49 (3 %) | 0.61 (3 %) | 0.05 (0 %) | 4.36 (23 %) | 0.49 (3 %) | 0.09 (0 %) | 19.35 |
| other_rf | 13.03 (64 %) | 0.11 (1 %) | 0.49 (2 %) | 0.45 (2 %) | 0.05 (0 %) | 5.65 (28 %) | 0.54 (3 %) | 0.09 (0 %) | 20.42 |
| idea217_rf_ratio_t2_d4 | 12.86 (69 %) | 0.11 (1 %) | 0.49 (3 %) | 0.56 (3 %) | 0.05 (0 %) | 3.94 (21 %) | 0.46 (2 %) | 0.09 (1 %) | 18.56 |
| perfect | 12.68 (85 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 0.00 (0 %) | 1.96 (13 %) | 0.27 (2 %) | 0.03 (0 %) | 14.95 |

The picker (worst model) is faster than the growth rule (19.86 against 22.15 us per frame in the profile pass). The part that decides is the subtree rebuilds: 4.66 against 6.97 us.

## Inference (reported; the picker's answer is used on the CPU, inside the frame)

- CPU, inside the frame (profile pass, worst model): inputs 0.60 us + model 0.31 us = 0.91 us per frame. There is no separate cost limit (owner pick, decision 358); the cost is inside the timed number.

| arm | CPU inputs, us | CPU model p50 | p95 | p99 |
|---|---:|---:|---:|---:|
| picker_s1337 | 0.60 | 0.17 | 0.18 | 0.20 |
| picker_s2024 | 0.60 | 0.16 | 0.17 | 0.25 |
| picker_s7 | 0.60 | 0.17 | 0.18 | 0.22 |
| other_gbt | 0.60 | 0.43 | 0.57 | 0.63 |
| other_rf | 0.59 | 0.32 | 0.32 | 0.41 |
| idea217_rf_ratio_t2_d4 | 0.59 | 0.42 | 0.43 | 0.50 |

GPU numbers, QUOTED from idea 217's record (playground/_output/217_drift_node_picker/full/10_inference/inference.json), not measured here; they are for idea 217's own chosen settings, not for the arms above:

| family | GPU batch 1 p50, us | p95 | p99 | batched, us per frame |
|---|---:|---:|---:|---:|
| rf | 1052 | 1154 | 1275 | 1.542 |
| gbt | 811 | 891 | 972 | 3.712 |
| mlp | 267 | 296 | 340 | 0.333 |

The fastest GPU round trip for one frame (267 us) is 11.6 times the whole update of the growth rule (22.97 us), so the CPU is where this inference belongs.
The picker's answer is used on the CPU (the update is CPU work), so the CPU numbers are the ones inside the timed frame.

## Eligibility table of the count (validation paths, the timed models)

| arm | setting | threshold | eligible | rebuilt nodes avoided | tree median | tree worst mesh | cost, us | predicted net saving |
|---|---|---:|---|---:|---:|---:|---:|---:|
| single | rf_ratio_t2_d3 | 0.0007815 | no | -4976.2 % | -2.11 % | +10.26 % | 0.91 | -1507.09 % |
| vote | rf_ratio_t2_d3 | 0.0007815 | no | -1899.5 % | -2.46 % | +10.26 % | 1.34 | -580.14 % |
| single | rf_ratio_t2_d3 | 0.0009946 | no | -1899.5 % | -2.46 % | +10.26 % | 0.91 | -578.06 % |
| vote | rf_ratio_t2_d3 | 0.0009946 | no | -1899.5 % | -2.46 % | +10.26 % | 1.34 | -580.14 % |
| single | rf_ratio_t2_d3 | 0.03476 | no | -1194.9 % | -2.63 % | +2.29 % | 0.91 | -365.29 % |
| vote | rf_ratio_t2_d3 | 0.03476 | yes | -1117.1 % | -2.89 % | -1.73 % | 1.34 | -343.89 % |
| single | rf_ratio_t2_d3 | 0.07235 | yes | -723.1 % | -2.45 % | -0.03 % | 0.91 | -222.83 % |
| vote | rf_ratio_t2_d3 | 0.07235 | yes | -717.1 % | -2.45 % | -0.40 % | 1.34 | -223.11 % |
| single | rf_ratio_t2_d3 | 0.1099 | yes | -723.4 % | -2.45 % | -0.03 % | 0.91 | -222.94 % |
| vote | rf_ratio_t2_d3 | 0.1099 | yes | -660.2 % | -3.30 % | -0.36 % | 1.34 | -205.92 % |
| single | rf_ratio_t2_d3 | 0.1475 | yes | -717.3 % | -2.45 % | +0.02 % | 0.91 | -221.09 % |
| vote | rf_ratio_t2_d3 | 0.1475 | yes | -517.9 % | -3.01 % | -1.27 % | 1.34 | -162.96 % |
| single | rf_ratio_t2_d3 | 0.1851 | yes | -717.3 % | -2.45 % | +0.52 % | 0.91 | -221.09 % |
| vote | rf_ratio_t2_d3 | 0.1851 | yes | -498.0 % | -3.16 % | -1.22 % | 1.34 | -156.95 % |
| single | rf_ratio_t2_d3 | 0.2227 | yes | -500.3 % | -2.81 % | +0.52 % | 0.91 | -155.56 % |
| vote | rf_ratio_t2_d3 | 0.2227 | yes | -480.5 % | -2.86 % | +0.44 % | 1.34 | -151.66 % |
| single | rf_ratio_t2_d3 | 0.4055 | yes | 35.8 % | -0.56 % | +0.64 % | 0.91 | 6.33 % |
| vote | rf_ratio_t2_d3 | 0.4055 | yes | 41.6 % | -2.07 % | +0.73 % | 1.34 | 5.99 % |
| single | rf_ratio_t2_d3 | 0.5564 | no | 40.7 % | -0.21 % | +12.19 % | 0.91 | 7.82 % |
| vote | rf_ratio_t2_d3 | 0.5564 | no | 48.5 % | -0.06 % | +3.63 % | 1.34 | 8.09 % |
| single | rf_ratio_t2_d3 | 0.8434 | no | 43.1 % | +7.68 % | +17.50 % | 0.91 | 8.53 % |
| vote | rf_ratio_t2_d3 | 0.8434 | no | 51.5 % | +3.71 % | +9.59 % | 1.34 | 8.99 % |
| single | rf_ratio_t2_d4 | 0.0001591 | yes | -2057.0 % | -2.81 % | -1.36 % | 1.02 | -626.13 % |
| vote | rf_ratio_t2_d4 | 0.0001591 | yes | -2057.0 % | -2.81 % | -1.36 % | 1.69 | -629.43 % |
| single | rf_ratio_t2_d4 | 0.0002425 | yes | -2057.0 % | -2.81 % | -1.36 % | 1.02 | -626.13 % |
| vote | rf_ratio_t2_d4 | 0.0002425 | yes | -2057.0 % | -2.81 % | -1.36 % | 1.69 | -629.43 % |
| single | rf_ratio_t2_d4 | 0.01494 | no | -2037.3 % | -2.44 % | +2.22 % | 1.02 | -620.17 % |
| vote | rf_ratio_t2_d4 | 0.01494 | yes | -1221.8 % | -2.89 % | -1.73 % | 1.69 | -377.21 % |
| single | rf_ratio_t2_d4 | 0.1508 | yes | -285.9 % | -2.53 % | -0.68 % | 1.02 | -91.34 % |
| vote | rf_ratio_t2_d4 | 0.1508 | yes | -73.5 % | -2.74 % | -1.34 % | 1.69 | -30.50 % |
| single | rf_ratio_t2_d4 | 0.2017 | yes | -72.4 % | -2.14 % | -0.74 % | 1.02 | -26.84 % |
| vote | rf_ratio_t2_d4 | 0.2017 | yes | -38.8 % | -2.90 % | -0.73 % | 1.69 | -20.00 % |
| single | rf_ratio_t2_d4 | 0.2527 | yes | 20.8 % | -2.26 % | +0.70 % | 1.02 | 1.30 % |
| vote | rf_ratio_t2_d4 | 0.2527 | yes | 28.4 % | -2.35 % | -0.76 % | 1.69 | 0.28 % |
| single | rf_ratio_t2_d4 | 0.3036 | yes | 22.9 % | -2.32 % | +0.64 % | 1.02 | 1.93 % |
| vote | rf_ratio_t2_d4 | 0.3036 | yes | 32.7 % | -2.22 % | +0.50 % | 1.69 | 1.59 % |
| single | rf_ratio_t2_d4 | 0.3545 | yes | 22.9 % | -2.14 % | +0.68 % | 1.02 | 1.93 % |
| vote | rf_ratio_t2_d4 | 0.3545 | yes | 33.7 % | -2.20 % | -0.72 % | 1.69 | 1.88 % |
| single | rf_ratio_t2_d4 | 0.4055 | no | 29.3 % | -2.07 % | +2.27 % | 1.02 | 3.87 % |
| vote | rf_ratio_t2_d4 | 0.4055 | yes | 35.9 % | -1.98 % | -0.05 % | 1.69 | 2.55 % |
| single | rf_ratio_t2_d4 | 0.6405 | no | 49.1 % | -0.02 % | +8.47 % | 1.02 | 9.83 % |
| vote | rf_ratio_t2_d4 | 0.6405 | no | 50.7 % | -0.24 % | +6.85 % | 1.69 | 7.01 % |
| single | rf_ratio_t2_d4 | 0.8381 | no | 42.9 % | +5.68 % | +15.66 % | 1.02 | 7.97 % |
| vote | rf_ratio_t2_d4 | 0.8381 | no | 51.2 % | +5.75 % | +9.87 % | 1.69 | 7.18 % |
| single | rf_ratio_t2_d6 | 0.0001683 | no | -4976.0 % | -2.24 % | -1.36 % | 1.29 | -1508.87 % |
| vote | rf_ratio_t2_d6 | 0.0001683 | no | -4976.0 % | -2.23 % | -1.43 % | 2.48 | -1514.73 % |
| single | rf_ratio_t2_d6 | 0.0002445 | no | -4975.9 % | -2.16 % | -1.05 % | 1.29 | -1508.86 % |
| vote | rf_ratio_t2_d6 | 0.0002445 | yes | -2407.7 % | -2.24 % | -1.41 % | 2.48 | -739.22 % |
| single | rf_ratio_t2_d6 | 0.009586 | yes | -1753.0 % | -2.28 % | -1.05 % | 1.29 | -535.66 % |
| vote | rf_ratio_t2_d6 | 0.009586 | yes | -1675.3 % | -2.42 % | -1.06 % | 2.48 | -518.04 % |
| single | rf_ratio_t2_d6 | 0.1651 | no | -3.6 % | -2.97 % | +6.47 % | 1.29 | -7.41 % |
| vote | rf_ratio_t2_d6 | 0.1651 | yes | 5.9 % | -3.13 % | -1.08 % | 2.48 | -10.40 % |
| single | rf_ratio_t2_d6 | 0.2132 | yes | 7.8 % | -3.25 % | -0.91 % | 1.29 | -3.98 % |
| vote | rf_ratio_t2_d6 | 0.2132 | yes | 13.6 % | -3.79 % | -1.24 % | 2.48 | -8.06 % |
| single | rf_ratio_t2_d6 | 0.2613 | yes | 24.9 % | -2.64 % | -0.92 % | 1.29 | 1.20 % |
| vote | rf_ratio_t2_d6 | 0.2613 | yes | 26.4 % | -3.35 % | -1.04 % | 2.48 | -4.20 % |
| single | rf_ratio_t2_d6 | 0.3093 | yes | 30.6 % | -1.91 % | +0.45 % | 1.29 | 2.92 % |
| vote | rf_ratio_t2_d6 | 0.3093 | yes | 34.8 % | -3.12 % | -0.69 % | 2.48 | -1.68 % |
| single | rf_ratio_t2_d6 | 0.3574 | yes | 37.0 % | -1.81 % | +0.48 % | 1.29 | 4.86 % |
| vote | rf_ratio_t2_d6 | 0.3574 | yes | 36.7 % | -1.92 % | -0.73 % | 2.48 | -1.09 % |
| single | rf_ratio_t2_d6 | 0.4055 | yes | 39.3 % | -1.90 % | -0.13 % | 1.29 | 5.56 % |
| vote | rf_ratio_t2_d6 | 0.4055 | no | 39.9 % | -1.56 % | +1.64 % | 2.48 | -0.13 % |
| single | rf_ratio_t2_d6 | 0.6482 | no | 49.7 % | -0.82 % | +1.51 % | 1.29 | 8.69 % |
| vote | rf_ratio_t2_d6 | 0.6482 | no | 50.9 % | -0.68 % | +1.93 % | 2.48 | 3.20 % |
| single | rf_ratio_t2_d6 | 0.7944 | no | 48.4 % | +5.41 % | +10.67 % | 1.29 | 8.28 % |
| vote | rf_ratio_t2_d6 | 0.7944 | no | 49.7 % | +4.32 % | +10.66 % | 2.48 | 2.82 % |
| single | rf_ratio_t4_d3 | 0.0007123 | no | -1899.5 % | -1.96 % | +10.26 % | 1.12 | -579.05 % |
| vote | rf_ratio_t4_d3 | 0.0007123 | yes | -1960.9 % | -2.05 % | -1.24 % | 2.01 | -601.96 % |
| single | rf_ratio_t4_d3 | 0.0009744 | no | -1899.5 % | -1.96 % | +10.26 % | 1.12 | -579.05 % |
| vote | rf_ratio_t4_d3 | 0.0009744 | yes | -1960.9 % | -2.05 % | -1.24 % | 2.01 | -601.96 % |
| single | rf_ratio_t4_d3 | 0.02423 | no | -1860.7 % | -2.46 % | +10.26 % | 1.12 | -567.34 % |
| vote | rf_ratio_t4_d3 | 0.02423 | yes | -1261.4 % | -2.93 % | -1.69 % | 2.01 | -390.74 % |
| single | rf_ratio_t4_d3 | 0.06513 | yes | -728.7 % | -2.45 % | -0.35 % | 1.12 | -225.50 % |
| vote | rf_ratio_t4_d3 | 0.06513 | yes | -721.7 % | -2.45 % | -0.41 % | 2.01 | -227.76 % |
| single | rf_ratio_t4_d3 | 0.106 | yes | -717.1 % | -2.45 % | -0.35 % | 1.12 | -222.02 % |
| vote | rf_ratio_t4_d3 | 0.106 | yes | -664.5 % | -3.30 % | -0.36 % | 2.01 | -210.48 % |
| single | rf_ratio_t4_d3 | 0.1469 | yes | -685.5 % | -2.86 % | -0.35 % | 1.12 | -212.45 % |
| vote | rf_ratio_t4_d3 | 0.1469 | yes | -638.5 % | -3.30 % | -0.36 % | 2.01 | -202.65 % |
| single | rf_ratio_t4_d3 | 0.1879 | no | -656.7 % | -2.53 % | +1.53 % | 1.12 | -203.76 % |
| vote | rf_ratio_t4_d3 | 0.1879 | yes | -496.1 % | -3.16 % | -1.22 % | 2.01 | -159.64 % |
| single | rf_ratio_t4_d3 | 0.2288 | yes | -495.1 % | -2.81 % | -0.16 % | 1.12 | -154.98 % |
| vote | rf_ratio_t4_d3 | 0.2288 | yes | -138.0 % | -3.49 % | -0.80 % | 2.01 | -51.50 % |
| single | rf_ratio_t4_d3 | 0.4055 | no | 37.3 % | -0.26 % | +12.21 % | 1.12 | 5.79 % |
| vote | rf_ratio_t4_d3 | 0.4055 | yes | 48.9 % | -0.90 % | +0.83 % | 2.01 | 4.93 % |
| single | rf_ratio_t4_d3 | 0.6885 | no | 49.1 % | +1.75 % | +12.54 % | 1.12 | 9.36 % |
| vote | rf_ratio_t4_d3 | 0.6885 | no | 50.2 % | +0.90 % | +6.82 % | 2.01 | 5.33 % |
| single | rf_ratio_t4_d3 | 0.832 | no | 50.1 % | +3.76 % | +11.63 % | 1.12 | 9.65 % |
| vote | rf_ratio_t4_d3 | 0.832 | no | 52.0 % | +3.76 % | +10.18 % | 2.01 | 5.86 % |
| single | rf_ratio_t4_d4 | 0.0001399 | yes | -2057.0 % | -2.14 % | -1.29 % | 1.36 | -627.82 % |
| vote | rf_ratio_t4_d4 | 0.0001399 | yes | -2250.9 % | -2.12 % | -1.58 % | 2.69 | -692.86 % |
| single | rf_ratio_t4_d4 | 0.000232 | yes | -2057.0 % | -2.14 % | -1.29 % | 1.36 | -627.82 % |
| vote | rf_ratio_t4_d4 | 0.000232 | yes | -2250.9 % | -2.12 % | -1.58 % | 2.69 | -692.86 % |
| single | rf_ratio_t4_d4 | 0.0199 | no | -1765.3 % | -2.44 % | +7.90 % | 1.36 | -539.73 % |
| vote | rf_ratio_t4_d4 | 0.0199 | no | -940.5 % | -2.67 % | +7.90 % | 2.69 | -297.18 % |
| single | rf_ratio_t4_d4 | 0.1415 | yes | -95.5 % | -2.16 % | -1.00 % | 1.36 | -35.51 % |
| vote | rf_ratio_t4_d4 | 0.1415 | yes | -70.5 % | -2.78 % | -1.61 % | 2.69 | -34.47 % |
| single | rf_ratio_t4_d4 | 0.1943 | yes | -70.0 % | -2.37 % | -0.84 % | 1.36 | -27.81 % |
| vote | rf_ratio_t4_d4 | 0.1943 | yes | -35.2 % | -2.61 % | -0.85 % | 2.69 | -23.80 % |
| single | rf_ratio_t4_d4 | 0.2471 | yes | 14.1 % | -2.69 % | +1.33 % | 1.36 | -2.43 % |
| vote | rf_ratio_t4_d4 | 0.2471 | yes | 20.8 % | -2.54 % | -0.79 % | 2.69 | -6.90 % |
| single | rf_ratio_t4_d4 | 0.2999 | yes | 22.8 % | -1.82 % | +1.22 % | 1.36 | 0.22 % |
| vote | rf_ratio_t4_d4 | 0.2999 | yes | 30.5 % | -2.04 % | -0.35 % | 2.69 | -3.98 % |
| single | rf_ratio_t4_d4 | 0.3527 | yes | 25.5 % | -2.09 % | +1.43 % | 1.36 | 1.03 % |
| vote | rf_ratio_t4_d4 | 0.3527 | yes | 33.1 % | -2.18 % | +0.68 % | 2.69 | -3.19 % |
| single | rf_ratio_t4_d4 | 0.4055 | no | 31.5 % | -2.17 % | +2.35 % | 1.36 | 2.84 % |
| vote | rf_ratio_t4_d4 | 0.4055 | no | 36.4 % | -2.39 % | +2.05 % | 2.69 | -2.20 % |
| single | rf_ratio_t4_d4 | 0.648 | no | 49.9 % | -0.22 % | +11.39 % | 1.36 | 8.39 % |
| vote | rf_ratio_t4_d4 | 0.648 | no | 50.3 % | -0.19 % | +11.38 % | 2.69 | 2.00 % |
| single | rf_ratio_t4_d4 | 0.8354 | no | 42.9 % | +5.66 % | +15.61 % | 1.36 | 6.28 % |
| vote | rf_ratio_t4_d4 | 0.8354 | no | 51.3 % | +6.08 % | +12.46 % | 2.69 | 2.31 % |
| single | gbt_ratio_t8_l4_r10 | 0.01406 | no | -4976.2 % | -2.11 % | -1.43 % | 0.96 | -1507.31 % |
| vote | gbt_ratio_t8_l4_r10 | 0.01406 | no | -4976.2 % | -2.11 % | -1.43 % | 1.56 | -1510.25 % |
| single | gbt_ratio_t8_l4_r10 | 0.01539 | yes | -1617.7 % | -2.32 % | -1.17 % | 0.96 | -493.17 % |
| vote | gbt_ratio_t8_l4_r10 | 0.01539 | yes | -1616.8 % | -2.60 % | -1.31 % | 1.56 | -495.84 % |
| single | gbt_ratio_t8_l4_r10 | 0.04055 | yes | -1076.5 % | -2.51 % | -0.06 % | 0.96 | -329.76 % |
| vote | gbt_ratio_t8_l4_r10 | 0.04055 | no | -1020.2 % | -2.63 % | +2.52 % | 1.56 | -315.71 % |
| single | gbt_ratio_t8_l4_r10 | 0.07444 | yes | -180.8 % | -2.32 % | -0.69 % | 0.96 | -59.30 % |
| vote | gbt_ratio_t8_l4_r10 | 0.07444 | yes | -145.9 % | -3.62 % | -0.68 % | 1.56 | -51.69 % |
| single | gbt_ratio_t8_l4_r10 | 0.1303 | yes | -24.0 % | -2.23 % | -0.59 % | 0.96 | -11.93 % |
| vote | gbt_ratio_t8_l4_r10 | 0.1303 | yes | 14.1 % | -2.42 % | -0.74 % | 1.56 | -3.37 % |
| single | gbt_ratio_t8_l4_r10 | 0.1862 | yes | 37.8 % | -2.32 % | +0.21 % | 0.96 | 6.73 % |
| vote | gbt_ratio_t8_l4_r10 | 0.1862 | yes | 38.5 % | -2.27 % | +0.30 % | 1.56 | 4.00 % |
| single | gbt_ratio_t8_l4_r10 | 0.2422 | no | 44.6 % | -0.72 % | +6.17 % | 0.96 | 8.76 % |
| vote | gbt_ratio_t8_l4_r10 | 0.2422 | no | 45.9 % | -1.49 % | +2.61 % | 1.56 | 6.22 % |
| single | gbt_ratio_t8_l4_r10 | 0.2981 | no | 47.4 % | -0.08 % | +3.92 % | 0.96 | 9.63 % |
| vote | gbt_ratio_t8_l4_r10 | 0.2981 | no | 47.8 % | -0.46 % | +3.65 % | 1.56 | 6.80 % |
| single | gbt_ratio_t8_l4_r10 | 0.354 | no | 49.1 % | +2.43 % | +12.34 % | 0.96 | 10.14 % |
| vote | gbt_ratio_t8_l4_r10 | 0.354 | no | 49.3 % | +1.69 % | +8.56 % | 1.56 | 7.26 % |
| single | gbt_ratio_t8_l4_r10 | 0.4055 | no | 49.9 % | +5.24 % | +10.69 % | 0.96 | 10.39 % |
| vote | gbt_ratio_t8_l4_r10 | 0.4055 | no | 49.6 % | +5.63 % | +10.74 % | 1.56 | 7.33 % |
| single | gbt_ratio_t8_l4_r10 | 0.4853 | no | 50.7 % | +7.33 % | +22.20 % | 0.96 | 10.62 % |
| vote | gbt_ratio_t8_l4_r10 | 0.4853 | no | 52.1 % | +5.08 % | +15.99 % | 1.56 | 8.10 % |
| single | gbt_ratio_t8_l4_r30 | 0.001812 | no | -4976.2 % | -2.11 % | -1.43 % | 1.03 | -1507.65 % |
| vote | gbt_ratio_t8_l4_r30 | 0.001812 | no | -4976.0 % | -2.23 % | -1.43 % | 1.78 | -1511.26 % |
| single | gbt_ratio_t8_l4_r30 | 0.001848 | no | -4976.2 % | -2.11 % | -1.43 % | 1.03 | -1507.65 % |
| vote | gbt_ratio_t8_l4_r30 | 0.001848 | no | -4976.0 % | -2.23 % | -1.43 % | 1.78 | -1511.26 % |
| single | gbt_ratio_t8_l4_r30 | 0.04398 | no | -832.4 % | -2.44 % | +4.83 % | 1.03 | -256.40 % |
| vote | gbt_ratio_t8_l4_r30 | 0.04398 | no | -714.3 % | -2.60 % | +2.32 % | 1.78 | -224.41 % |
| single | gbt_ratio_t8_l4_r30 | 0.1344 | yes | -53.0 % | -2.62 % | -0.89 % | 1.03 | -21.05 % |
| vote | gbt_ratio_t8_l4_r30 | 0.1344 | yes | -52.1 % | -3.19 % | -1.07 % | 1.78 | -24.43 % |
| single | gbt_ratio_t8_l4_r30 | 0.1886 | yes | -23.4 % | -2.49 % | -0.57 % | 1.03 | -12.10 % |
| vote | gbt_ratio_t8_l4_r30 | 0.1886 | yes | 22.5 % | -3.08 % | -0.94 % | 1.78 | -1.91 % |
| single | gbt_ratio_t8_l4_r30 | 0.2428 | yes | 30.6 % | -1.76 % | -0.31 % | 1.03 | 4.19 % |
| vote | gbt_ratio_t8_l4_r30 | 0.2428 | yes | 32.5 % | -2.22 % | -0.67 % | 1.78 | 1.10 % |
| single | gbt_ratio_t8_l4_r30 | 0.297 | yes | 37.2 % | -1.69 % | +0.44 % | 1.03 | 6.19 % |
| vote | gbt_ratio_t8_l4_r30 | 0.297 | yes | 37.6 % | -2.01 % | -0.09 % | 1.78 | 2.64 % |
| single | gbt_ratio_t8_l4_r30 | 0.3513 | yes | 41.2 % | -1.62 % | +0.21 % | 1.03 | 7.41 % |
| vote | gbt_ratio_t8_l4_r30 | 0.3513 | yes | 43.3 % | -2.36 % | -0.04 % | 1.78 | 4.36 % |
| single | gbt_ratio_t8_l4_r30 | 0.4055 | no | 44.6 % | -1.77 % | +3.31 % | 1.03 | 8.42 % |
| vote | gbt_ratio_t8_l4_r30 | 0.4055 | no | 45.6 % | -2.36 % | +2.80 % | 1.78 | 5.05 % |
| single | gbt_ratio_t8_l4_r30 | 0.5425 | no | 48.7 % | +0.77 % | +7.55 % | 1.03 | 9.66 % |
| vote | gbt_ratio_t8_l4_r30 | 0.5425 | no | 48.7 % | +0.68 % | +12.29 % | 1.78 | 5.99 % |
| single | gbt_ratio_t8_l4_r30 | 0.7769 | no | 49.3 % | +8.78 % | +22.65 % | 1.03 | 9.84 % |
| vote | gbt_ratio_t8_l4_r30 | 0.7769 | no | 49.6 % | +7.47 % | +12.95 % | 1.78 | 6.27 % |
| single | gbt_ratio_t16_l4_r10 | 0.006005 | no | -4976.2 % | -2.11 % | -1.43 % | 1.30 | -1508.97 % |
| vote | gbt_ratio_t16_l4_r10 | 0.006005 | no | -4976.2 % | -2.11 % | -1.43 % | 2.53 | -1515.02 % |
| single | gbt_ratio_t16_l4_r10 | 0.006903 | yes | -1851.8 % | -2.33 % | -0.72 % | 1.30 | -565.52 % |
| vote | gbt_ratio_t16_l4_r10 | 0.006903 | yes | -1775.6 % | -2.61 % | -1.37 % | 2.53 | -548.57 % |
| single | gbt_ratio_t16_l4_r10 | 0.03869 | no | -1031.9 % | -2.48 % | +2.13 % | 1.30 | -317.95 % |
| vote | gbt_ratio_t16_l4_r10 | 0.03869 | yes | -805.8 % | -2.73 % | +0.54 % | 2.53 | -255.72 % |
| single | gbt_ratio_t16_l4_r10 | 0.1183 | yes | -85.0 % | -2.54 % | -1.01 % | 1.30 | -32.03 % |
| vote | gbt_ratio_t16_l4_r10 | 0.1183 | yes | -51.7 % | -3.62 % | -1.24 % | 2.53 | -28.01 % |
| single | gbt_ratio_t16_l4_r10 | 0.1757 | yes | 10.9 % | -2.43 % | -0.62 % | 1.30 | -3.06 % |
| vote | gbt_ratio_t16_l4_r10 | 0.1757 | yes | 13.1 % | -2.45 % | -0.98 % | 2.53 | -8.46 % |
| single | gbt_ratio_t16_l4_r10 | 0.2332 | yes | 34.3 % | -2.16 % | -0.24 % | 1.30 | 4.01 % |
| vote | gbt_ratio_t16_l4_r10 | 0.2332 | yes | 35.6 % | -1.92 % | -0.51 % | 2.53 | -1.65 % |
| single | gbt_ratio_t16_l4_r10 | 0.2906 | yes | 40.5 % | -1.81 % | +0.93 % | 1.30 | 5.86 % |
| vote | gbt_ratio_t16_l4_r10 | 0.2906 | yes | 40.5 % | -2.00 % | +0.43 % | 2.53 | -0.18 % |
| single | gbt_ratio_t16_l4_r10 | 0.348 | yes | 43.9 % | -1.22 % | +1.14 % | 1.30 | 6.88 % |
| vote | gbt_ratio_t16_l4_r10 | 0.348 | no | 43.9 % | -1.54 % | +2.38 % | 2.53 | 0.86 % |
| single | gbt_ratio_t16_l4_r10 | 0.4055 | no | 47.9 % | -0.36 % | +6.28 % | 1.30 | 8.10 % |
| vote | gbt_ratio_t16_l4_r10 | 0.4055 | no | 47.8 % | -0.21 % | +4.08 % | 2.53 | 2.02 % |
| single | gbt_ratio_t16_l4_r10 | 0.499 | no | 48.0 % | +2.36 % | +12.41 % | 1.30 | 8.13 % |
| vote | gbt_ratio_t16_l4_r10 | 0.499 | no | 48.7 % | +2.50 % | +8.73 % | 2.53 | 2.31 % |
| single | gbt_ratio_t16_l4_r10 | 0.6734 | no | 50.8 % | +6.78 % | +15.81 % | 1.30 | 8.99 % |
| vote | gbt_ratio_t16_l4_r10 | 0.6734 | no | 51.8 % | +4.66 % | +12.20 % | 2.53 | 3.22 % |
| single | gbt_ratio_t16_l4_r30 | 0.0001359 | no | -4837.1 % | -2.35 % | -1.37 % | 1.59 | -1468.41 % |
| vote | gbt_ratio_t16_l4_r30 | 0.0001359 | no | -4799.2 % | -2.53 % | -0.96 % | 3.26 | -1465.17 % |
| single | gbt_ratio_t16_l4_r30 | 0.0003162 | no | -1914.7 % | -2.03 % | -0.96 % | 1.59 | -585.96 % |
| vote | gbt_ratio_t16_l4_r30 | 0.0003162 | no | -1904.1 % | -2.55 % | -0.96 % | 3.26 | -590.96 % |
| single | gbt_ratio_t16_l4_r30 | 0.0004982 | no | -1914.7 % | -2.03 % | -0.96 % | 1.59 | -585.96 % |
| vote | gbt_ratio_t16_l4_r30 | 0.0004982 | no | -1904.1 % | -2.55 % | -0.96 % | 3.26 | -590.96 % |
| single | gbt_ratio_t16_l4_r30 | 0.03896 | no | -862.1 % | -2.54 % | +6.57 % | 1.59 | -268.13 % |
| vote | gbt_ratio_t16_l4_r30 | 0.03896 | no | -766.1 % | -2.67 % | +4.51 % | 3.26 | -247.32 % |
| single | gbt_ratio_t16_l4_r30 | 0.156 | yes | -65.2 % | -2.53 % | -0.89 % | 1.59 | -27.49 % |
| vote | gbt_ratio_t16_l4_r30 | 0.156 | yes | -32.2 % | -3.20 % | -0.86 % | 3.26 | -25.71 % |
| single | gbt_ratio_t16_l4_r30 | 0.2059 | yes | 19.5 % | -2.35 % | -0.45 % | 1.59 | -1.92 % |
| vote | gbt_ratio_t16_l4_r30 | 0.2059 | yes | 24.0 % | -2.86 % | -1.12 % | 3.26 | -8.75 % |
| single | gbt_ratio_t16_l4_r30 | 0.2558 | yes | 31.3 % | -2.02 % | -0.73 % | 1.59 | 1.65 % |
| vote | gbt_ratio_t16_l4_r30 | 0.2558 | yes | 31.3 % | -3.21 % | -0.77 % | 3.26 | -6.54 % |
| single | gbt_ratio_t16_l4_r30 | 0.3057 | yes | 32.9 % | -1.93 % | -0.05 % | 1.59 | 2.14 % |
| vote | gbt_ratio_t16_l4_r30 | 0.3057 | yes | 36.6 % | -2.27 % | -0.28 % | 3.26 | -4.95 % |
| single | gbt_ratio_t16_l4_r30 | 0.3556 | yes | 40.0 % | -1.76 % | +0.09 % | 1.59 | 4.26 % |
| vote | gbt_ratio_t16_l4_r30 | 0.3556 | yes | 40.7 % | -2.37 % | -0.25 % | 3.26 | -3.71 % |
| single | gbt_ratio_t16_l4_r30 | 0.4055 | no | 43.1 % | -1.70 % | +1.54 % | 1.59 | 5.22 % |
| vote | gbt_ratio_t16_l4_r30 | 0.4055 | yes | 43.1 % | -1.89 % | +0.84 % | 3.26 | -2.97 % |
| single | gbt_ratio_t16_l4_r30 | 0.6138 | no | 48.9 % | +1.29 % | +7.95 % | 1.59 | 6.96 % |
| vote | gbt_ratio_t16_l4_r30 | 0.6138 | no | 49.4 % | -0.19 % | +3.25 % | 3.26 | -1.09 % |
| single | gbt_ratio_t16_l4_r30 | 0.8511 | no | 49.8 % | +7.14 % | +17.51 % | 1.59 | 7.22 % |
| vote | gbt_ratio_t16_l4_r30 | 0.8511 | no | 50.1 % | +7.12 % | +17.06 % | 3.26 | -0.87 % |
| single | mlp_ratio_h8_k0 | 0.001926 | no | -4353.2 % | -2.31 % | -1.21 % | 0.76 | -1318.23 % |
| single | mlp_ratio_h8_k0 | 0.003184 | no | -4120.0 % | -2.51 % | -1.23 % | 0.76 | -1247.81 % |
| single | mlp_ratio_h8_k0 | 0.004856 | no | -3787.5 % | -2.40 % | -1.03 % | 0.76 | -1147.43 % |
| single | mlp_ratio_h8_k0 | 0.007763 | no | -3132.2 % | -2.37 % | -0.74 % | 0.76 | -949.56 % |
| single | mlp_ratio_h8_k0 | 0.0244 | no | -860.1 % | -2.47 % | +2.76 % | 0.76 | -263.48 % |
| single | mlp_ratio_h8_k0 | 0.2011 | yes | -3.5 % | -3.26 % | -1.21 % | 0.76 | -4.81 % |
| single | mlp_ratio_h8_k0 | 0.242 | yes | 18.5 % | -3.05 % | -0.68 % | 0.76 | 1.85 % |
| single | mlp_ratio_h8_k0 | 0.2829 | yes | 29.2 % | -2.97 % | -0.54 % | 0.76 | 5.06 % |
| single | mlp_ratio_h8_k0 | 0.3237 | yes | 33.8 % | -2.51 % | -0.77 % | 0.76 | 6.46 % |
| single | mlp_ratio_h8_k0 | 0.3646 | yes | 38.2 % | -2.53 % | -0.39 % | 0.76 | 7.79 % |
| single (gated) | mlp_ratio_h8_k0 | 0.4055 | yes | 40.4 % | -2.08 % | -0.01 % | 0.76 | 8.44 % |
| single | mlp_ratio_h8_k0 | 0.6389 | no | 48.6 % | -0.26 % | +9.04 % | 0.76 | 10.92 % |
| single | mlp_ratio_h8_k0 | 0.822 | no | 48.8 % | +5.07 % | +14.68 % | 0.76 | 10.98 % |

## Fallbacks on the held paths (frames, summed over meshes and paths)

- picker_s1337: safety rule 614 frames (656 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- picker_s2024: safety rule 629 frames (681 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- picker_s7: safety rule 625 frames (682 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- other_gbt: safety rule 585 frames (642 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- other_rf: safety rule 812 frames (914 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames
- idea217_rf_ratio_t2_d4: safety rule 855 frames (964 nodes); non-finite score 0 frames; growth rule for the whole arm 0 frames

## Notes

- 6 timed blocks are shorter than 5 ms (a precision note, not a gate rule)

## Real time per stage (seconds)

| stage | seconds |
|---|---:|
| source | 0.0 |
| meshes | 46.0 |
| motion | 4.8 |
| merge | 0.9 |
| count | 1140.1 |
| inference | 2.1 |
| timing | 713.2 |
| score | 6.0 |

## Not verified

- Rays: none are traced. The tree cost (SAH sum) stands in for traversal cost, as in ideas 205, 214 and 217.
- Drift only, synthetic translation; T100k meshes only; larger meshes (T250k, T500k) not run.
- The held meshes are new groupings of idea 89's closed meshes (new seeds), not new source models, and share source models with the calibration meshes.
- The models were trained by idea 217 with its held meshes unseen; nothing is refitted here. The timed models were fitted on all calibration meshes, so the validation meshes were seen by them; that is why the pick uses half the tolerance.
- The count's predicted net saving is a model from idea 214's part times, not a measurement.
- The profile pass and the inference bench add one clock read per timed part; their numbers run slightly high.
- GPU inference is quoted from idea 217's record, not re-measured.
- No picture is produced (no rendering), so there are no screenshots.
- A quick run reads idea 217's record for the count side (2 meshes, 2 validation paths, 2 thresholds per setting), uses 2 meshes of its own seed, 64 frames and its own held path ids; never a result.
