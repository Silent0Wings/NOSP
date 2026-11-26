# 195_mip_residency_lookahead - step 1 count (full run)

gate: idea 195, step 1 (the untimed count) of plan_195, revised: validity of the count against idea 192's stored count. Scope: the count runs on idea 192's texture seeds 20280100, 20280200 and 20280300 (their stored networks); the test views of these texture seeds were already read by idea 192; this is a measurement, not a win claim; a timed step would use fresh seeds with newly trained networks. Validity, for every run (one per mesh and texture seed, coarse path): every pinned file matches its pin. PASS means only that the count is valid. It never means that any arm wins. The bytes, the stop rules, the quality losses and the timings are reported in the detail and the key metrics, never in the verdict.

MEASUREMENT ONLY, step 1 of plan_195 (the untimed count) on idea 192's texture seeds, which idea 192 already read: not a win claim. PASS means the count is valid, never that an arm wins.

Scope: idea 192's texture seeds 20280100, 20280200, 20280300. Their test views were already read by idea 192; this is a measurement, not a win claim; a timed step would use fresh seeds with newly trained networks. Idea 192's networks were trained on the tuning path, so the tuned settings are optimistic.

Stop rule per arm (the plan's addition): go only if its total charged bytes are below learned_192 in every tier AND its stall bytes are at most feedback's in every tier.

The look-ahead batch arrives one view late: it is computed from the poses up to view b and used from view b + 1, as idea 192's network and feedback use them.

Network scores of the parity arms and the arms: CUDA, idea 192's predict_stacked (torch, inference only). The look-ahead votes use the numpy copy in both cases.

| arm | tier | stall MB | prefetch MB | charged MB | charged / feedback | charged / learned_192 | stall / feedback | stall / learned_192 | missed MB | uploads per view | off coarser (share of pairs) | off finer (share of pairs) | longest run (views) | served one level off MB |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| feedback | T100k | 52.343 | 32.857 | 85.200 | 1.000 | 0.236 | 1.000 | 2.658 | 52.343 | 7.55 | 0.0426 | 0.0002 | 3 | 0.000 |
| feedback | T250k | 106.004 | 59.794 | 165.798 | 1.000 | 0.209 | 1.000 | 3.767 | 106.004 | 13.17 | 0.0475 | 0.0009 | 7 | 0.000 |
| feedback | T500k | 227.230 | 104.475 | 331.705 | 1.000 | 0.214 | 1.000 | 4.378 | 227.230 | 25.28 | 0.0462 | 0.0008 | 6 | 0.000 |
| learned_192 | T100k | 19.693 | 341.973 | 361.667 | 4.245 | 1.000 | 0.376 | 1.000 | 19.693 | 19.63 | 0.0033 | 0.0010 | 3 | 0.000 |
| learned_192 | T250k | 28.137 | 766.071 | 794.209 | 4.790 | 1.000 | 0.265 | 1.000 | 28.137 | 28.95 | 0.0045 | 0.0026 | 2 | 0.000 |
| learned_192 | T500k | 51.903 | 1496.309 | 1548.212 | 4.667 | 1.000 | 0.228 | 1.000 | 51.903 | 45.81 | 0.0040 | 0.0038 | 3 | 0.000 |
| hold_H2 | T100k | 21.766 | 247.108 | 268.874 | 3.156 | 0.743 | 0.416 | 1.105 | 21.766 | 16.91 | 0.0034 | 0.0014 | 3 | 0.000 |
| hold_H2 | T250k | 28.703 | 577.102 | 605.805 | 3.654 | 0.763 | 0.271 | 1.020 | 28.703 | 25.06 | 0.0049 | 0.0032 | 2 | 0.000 |
| hold_H2 | T500k | 58.508 | 1167.857 | 1226.365 | 3.697 | 0.792 | 0.257 | 1.127 | 58.508 | 39.86 | 0.0046 | 0.0044 | 3 | 0.000 |
| hold_H4 | T100k | 23.563 | 175.688 | 199.251 | 2.339 | 0.551 | 0.450 | 1.196 | 23.563 | 14.17 | 0.0040 | 0.0019 | 3 | 0.000 |
| hold_H4 | T250k | 31.869 | 398.551 | 430.420 | 2.596 | 0.542 | 0.301 | 1.133 | 31.869 | 20.54 | 0.0054 | 0.0033 | 2 | 0.000 |
| hold_H4 | T500k | 66.429 | 816.844 | 883.273 | 2.663 | 0.571 | 0.292 | 1.280 | 66.429 | 33.04 | 0.0053 | 0.0052 | 4 | 0.000 |
| hold_H8 | T100k | 27.006 | 116.644 | 143.650 | 1.686 | 0.397 | 0.516 | 1.371 | 27.006 | 11.54 | 0.0067 | 0.0019 | 6 | 0.000 |
| hold_H8 | T250k | 49.146 | 246.326 | 295.471 | 1.782 | 0.372 | 0.464 | 1.747 | 49.146 | 16.17 | 0.0068 | 0.0043 | 9 | 0.000 |
| hold_H8 | T500k | 99.670 | 506.017 | 605.687 | 1.826 | 0.391 | 0.439 | 1.920 | 99.670 | 26.14 | 0.0079 | 0.0068 | 8 | 0.000 |
| confident_t0.5 | T100k | 94.991 | 41.010 | 136.001 | 1.596 | 0.376 | 1.815 | 4.823 | 94.991 | 6.89 | 0.0109 | 0.0141 | 5 | 0.000 |
| confident_t0.5 | T250k | 201.276 | 78.251 | 279.526 | 1.686 | 0.352 | 1.899 | 7.153 | 201.276 | 15.76 | 0.0117 | 0.0182 | 6 | 0.000 |
| confident_t0.5 | T500k | 428.735 | 161.182 | 589.917 | 1.778 | 0.381 | 1.887 | 8.260 | 428.735 | 29.61 | 0.0113 | 0.0158 | 7 | 0.000 |
| confident_t0.7 | T100k | 110.697 | 28.131 | 138.827 | 1.629 | 0.384 | 2.115 | 5.621 | 110.697 | 7.28 | 0.0089 | 0.0125 | 5 | 0.000 |
| confident_t0.7 | T250k | 239.359 | 49.484 | 288.843 | 1.742 | 0.364 | 2.258 | 8.507 | 239.359 | 16.93 | 0.0093 | 0.0158 | 6 | 0.000 |
| confident_t0.7 | T500k | 511.363 | 103.818 | 615.181 | 1.855 | 0.397 | 2.250 | 9.852 | 511.363 | 31.45 | 0.0096 | 0.0132 | 5 | 0.000 |
| confident_t0.9 | T100k | 138.120 | 13.014 | 151.134 | 1.774 | 0.418 | 2.639 | 7.013 | 138.120 | 8.41 | 0.0053 | 0.0082 | 3 | 0.000 |
| confident_t0.9 | T250k | 305.721 | 24.328 | 330.049 | 1.991 | 0.416 | 2.884 | 10.865 | 305.721 | 20.12 | 0.0049 | 0.0098 | 6 | 0.000 |
| confident_t0.9 | T500k | 661.620 | 49.985 | 711.605 | 2.145 | 0.460 | 2.912 | 12.747 | 661.620 | 36.84 | 0.0054 | 0.0078 | 5 | 0.000 |
| feedback_plus_t0.5 | T100k | 52.343 | 32.857 | 85.200 | 1.000 | 0.236 | 1.000 | 2.658 | 52.343 | 7.55 | 0.0426 | 0.0002 | 3 | 0.000 |
| feedback_plus_t0.5 | T250k | 106.004 | 59.794 | 165.798 | 1.000 | 0.209 | 1.000 | 3.767 | 106.004 | 13.17 | 0.0475 | 0.0009 | 7 | 0.000 |
| feedback_plus_t0.5 | T500k | 227.230 | 104.475 | 331.705 | 1.000 | 0.214 | 1.000 | 4.378 | 227.230 | 25.28 | 0.0462 | 0.0008 | 6 | 0.000 |
| feedback_plus_t0.7 | T100k | 52.343 | 32.857 | 85.200 | 1.000 | 0.236 | 1.000 | 2.658 | 52.343 | 7.55 | 0.0426 | 0.0002 | 3 | 0.000 |
| feedback_plus_t0.7 | T250k | 106.004 | 59.794 | 165.798 | 1.000 | 0.209 | 1.000 | 3.767 | 106.004 | 13.17 | 0.0475 | 0.0009 | 7 | 0.000 |
| feedback_plus_t0.7 | T500k | 227.230 | 104.475 | 331.705 | 1.000 | 0.214 | 1.000 | 4.378 | 227.230 | 25.28 | 0.0462 | 0.0008 | 6 | 0.000 |
| feedback_plus_t0.9 | T100k | 52.343 | 32.857 | 85.200 | 1.000 | 0.236 | 1.000 | 2.658 | 52.343 | 7.55 | 0.0426 | 0.0002 | 3 | 0.000 |
| feedback_plus_t0.9 | T250k | 106.004 | 59.794 | 165.798 | 1.000 | 0.209 | 1.000 | 3.767 | 106.004 | 13.17 | 0.0475 | 0.0009 | 7 | 0.000 |
| feedback_plus_t0.9 | T500k | 227.230 | 104.475 | 331.705 | 1.000 | 0.214 | 1.000 | 4.378 | 227.230 | 25.28 | 0.0462 | 0.0008 | 6 | 0.000 |
| averaged_a0.3 | T100k | 19.726 | 77.556 | 97.282 | 1.142 | 0.269 | 0.377 | 1.002 | 19.726 | 5.30 | 0.0016 | 0.0012 | 3 | 0.000 |
| averaged_a0.3 | T250k | 22.790 | 204.453 | 227.244 | 1.371 | 0.286 | 0.215 | 0.810 | 22.790 | 10.01 | 0.0016 | 0.0030 | 2 | 0.000 |
| averaged_a0.3 | T500k | 54.590 | 386.145 | 440.735 | 1.329 | 0.285 | 0.240 | 1.052 | 54.590 | 15.85 | 0.0021 | 0.0040 | 3 | 0.000 |
| averaged_a0.5 | T100k | 19.533 | 112.240 | 131.773 | 1.547 | 0.364 | 0.373 | 0.992 | 19.533 | 6.97 | 0.0018 | 0.0011 | 3 | 0.000 |
| averaged_a0.5 | T250k | 21.606 | 290.716 | 312.322 | 1.884 | 0.393 | 0.204 | 0.768 | 21.606 | 12.80 | 0.0016 | 0.0027 | 2 | 0.000 |
| averaged_a0.5 | T500k | 49.885 | 567.198 | 617.083 | 1.860 | 0.399 | 0.220 | 0.961 | 49.885 | 20.43 | 0.0025 | 0.0034 | 3 | 0.000 |
| averaged_a0.7 | T100k | 19.185 | 153.189 | 172.374 | 2.023 | 0.477 | 0.367 | 0.974 | 19.185 | 9.10 | 0.0022 | 0.0008 | 3 | 0.000 |
| averaged_a0.7 | T250k | 22.136 | 379.857 | 401.994 | 2.425 | 0.506 | 0.209 | 0.787 | 22.136 | 15.76 | 0.0021 | 0.0023 | 2 | 0.000 |
| averaged_a0.7 | T500k | 48.090 | 746.844 | 794.935 | 2.397 | 0.513 | 0.212 | 0.927 | 48.090 | 24.91 | 0.0029 | 0.0032 | 3 | 0.000 |
| hysteresis_P2 | T100k | 38.740 | 61.202 | 99.943 | 1.173 | 0.276 | 0.740 | 1.967 | 38.740 | 8.75 | 0.0052 | 0.0002 | 9 | 0.000 |
| hysteresis_P2 | T250k | 51.184 | 115.836 | 167.019 | 1.007 | 0.210 | 0.483 | 1.819 | 51.184 | 10.23 | 0.0043 | 0.0005 | 7 | 0.000 |
| hysteresis_P2 | T500k | 123.071 | 193.683 | 316.754 | 0.955 | 0.205 | 0.542 | 2.371 | 123.071 | 11.57 | 0.0049 | 0.0011 | 9 | 0.000 |
| hysteresis_P4 | T100k | 39.714 | 43.142 | 82.856 | 0.972 | 0.229 | 0.759 | 2.017 | 39.714 | 7.41 | 0.0053 | 0.0002 | 5 | 0.000 |
| hysteresis_P4 | T250k | 64.749 | 74.235 | 138.984 | 0.838 | 0.175 | 0.611 | 2.301 | 64.749 | 8.30 | 0.0047 | 0.0007 | 5 | 0.000 |
| hysteresis_P4 | T500k | 151.886 | 121.341 | 273.227 | 0.824 | 0.176 | 0.668 | 2.926 | 151.886 | 9.42 | 0.0053 | 0.0015 | 7 | 0.000 |
| nearest_level | T100k | 13.886 | 344.427 | 358.313 | 4.206 | 0.991 | 0.265 | 0.705 | 13.886 | 19.61 | 0.0033 | 0.0010 | 3 | 5.808 |
| nearest_level | T250k | 19.289 | 774.195 | 793.484 | 4.786 | 0.999 | 0.182 | 0.686 | 19.289 | 28.94 | 0.0045 | 0.0026 | 2 | 8.849 |
| nearest_level | T500k | 35.272 | 1510.916 | 1546.188 | 4.661 | 0.999 | 0.155 | 0.680 | 35.272 | 45.78 | 0.0040 | 0.0038 | 3 | 16.631 |
| lookahead_boost | T100k | 26.557 | 186.999 | 213.556 | 2.507 | 0.590 | 0.507 | 1.349 | 26.557 | 14.92 | 0.0061 | 0.0028 | 3 | 0.000 |
| lookahead_boost | T250k | 37.974 | 409.376 | 447.350 | 2.698 | 0.563 | 0.358 | 1.350 | 37.974 | 22.35 | 0.0066 | 0.0042 | 3 | 0.000 |
| lookahead_boost | T500k | 76.262 | 843.277 | 919.539 | 2.772 | 0.594 | 0.336 | 1.469 | 76.262 | 35.79 | 0.0065 | 0.0056 | 4 | 0.000 |
| lookahead_vote | T100k | 19.693 | 341.973 | 361.667 | 4.245 | 1.000 | 0.376 | 1.000 | 19.693 | 19.63 | 0.0033 | 0.0010 | 3 | 0.000 |
| lookahead_vote | T250k | 28.137 | 766.071 | 794.209 | 4.790 | 1.000 | 0.265 | 1.000 | 28.137 | 28.95 | 0.0045 | 0.0026 | 2 | 0.000 |
| lookahead_vote | T500k | 51.903 | 1496.309 | 1548.212 | 4.667 | 1.000 | 0.228 | 1.000 | 51.903 | 45.81 | 0.0040 | 0.0038 | 3 | 0.000 |

Stop rule read-out per arm:
- learned_192: stop rule **stop**; total charged bytes at or below feedback's in every tier: no
- hold_H2: stop rule **go**; total charged bytes at or below feedback's in every tier: no
- hold_H4: stop rule **go**; total charged bytes at or below feedback's in every tier: no
- hold_H8: stop rule **go**; total charged bytes at or below feedback's in every tier: no
- confident_t0.5: stop rule **stop**; total charged bytes at or below feedback's in every tier: no
- confident_t0.7: stop rule **stop**; total charged bytes at or below feedback's in every tier: no
- confident_t0.9: stop rule **stop**; total charged bytes at or below feedback's in every tier: no
- feedback_plus_t0.5: stop rule **stop**; total charged bytes at or below feedback's in every tier: yes
- feedback_plus_t0.7: stop rule **stop**; total charged bytes at or below feedback's in every tier: yes
- feedback_plus_t0.9: stop rule **stop**; total charged bytes at or below feedback's in every tier: yes
- averaged_a0.3: stop rule **go**; total charged bytes at or below feedback's in every tier: no
- averaged_a0.5: stop rule **go**; total charged bytes at or below feedback's in every tier: no
- averaged_a0.7: stop rule **go**; total charged bytes at or below feedback's in every tier: no
- hysteresis_P2: stop rule **go**; total charged bytes at or below feedback's in every tier: no; would-be loss (stalls are still charged for this arm): see the table (off coarser / off finer / longest run)
- hysteresis_P4: stop rule **go**; total charged bytes at or below feedback's in every tier: yes; would-be loss (stalls are still charged for this arm): see the table (off coarser / off finer / longest run)
- nearest_level: stop rule **go**; total charged bytes at or below feedback's in every tier: no; quality loss beside the bytes: see the table (off coarser / off finer / longest run)
- lookahead_boost: stop rule **go**; total charged bytes at or below feedback's in every tier: no
- lookahead_vote: stop rule **stop**; total charged bytes at or below feedback's in every tier: no

Tuned settings (tier totals on the training path): {"T100k": {"lookahead_boost": {"K": 8, "N": 2, "M": 1.0, "H": 4, "rule_met": true, "charged_bytes": 797731776.0, "stall_bytes": 59096064.0}, "lookahead_vote": {"K": 4, "N": 1, "M": 0.5, "H": 0, "rule_met": true, "charged_bytes": 906885824.0, "stall_bytes": 26615808.0}}, "T250k": {"lookahead_boost": {"K": 8, "N": 2, "M": 1.0, "H": 4, "rule_met": true, "charged_bytes": 1790099840.0, "stall_bytes": 62483456.0}, "lookahead_vote": {"K": 4, "N": 1, "M": 0.5, "H": 0, "rule_met": true, "charged_bytes": 2022374272.0, "stall_bytes": 23441408.0}}, "T500k": {"lookahead_boost": {"K": 8, "N": 2, "M": 1.0, "H": 4, "rule_met": true, "charged_bytes": 3946151616.0, "stall_bytes": 49792000.0}, "lookahead_vote": {"K": 4, "N": 1, "M": 0.5, "H": 0, "rule_met": true, "charged_bytes": 4266970240.0, "stall_bytes": 33273856.0}}}

Pose error of the extrapolated views (degrees): median 61.05, 95th percentile 138.10.

GPU batch (inference only, reported): {"status": "measured", "device_name": "NVIDIA GeForce RTX 3080 Laptop GPU", "torch": "2.8.0+cu126", "batches": {"1": {"per_call_us": 305.75000000965247, "per_view_us": 305.75000000965247}, "2": {"per_call_us": 300.5000000086966, "per_view_us": 150.2500000043483}, "4": {"per_call_us": 316.5499999937538, "per_view_us": 79.13749999843844}, "8": {"per_call_us": 323.5000000074706, "per_view_us": 40.437.

## What this does not say

- Bytes and calls, not time; the timed step is not built.
- The network is idea 192's numpy copy; the look-ahead batch uses the same weights.
- A valid count is never a win.
