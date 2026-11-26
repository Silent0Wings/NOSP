# 195_mip_residency_lookahead - step 1 count (quick run)

gate: idea 195, step 1 (the untimed count) of plan_195, revised: validity of the count against idea 192's stored count. Scope: the count runs on idea 192's texture seeds 20280100, 20280200 and 20280300 (their stored networks); the test views of these texture seeds were already read by idea 192; this is a measurement, not a win claim; a timed step would use fresh seeds with newly trained networks. Validity, for every run (one per mesh and texture seed, coarse path): every pinned file matches its pin. PASS means only that the count is valid. It never means that any arm wins. The bytes, the stop rules, the quality losses and the timings are reported in the detail and the key metrics, never in the verdict.

MEASUREMENT ONLY, step 1 of plan_195 (the untimed count) on idea 192's texture seeds, which idea 192 already read: not a win claim. PASS means the count is valid, never that an arm wins.

Scope: idea 192's texture seeds 20280100, 20280200, 20280300. Their test views were already read by idea 192; this is a measurement, not a win claim; a timed step would use fresh seeds with newly trained networks. Idea 192's networks were trained on the tuning path, so the tuned settings are optimistic.

Stop rule per arm (the plan's addition): go only if its total charged bytes are below learned_192 in every tier AND its stall bytes are at most feedback's in every tier.

The look-ahead batch arrives one view late: it is computed from the poses up to view b and used from view b + 1, as idea 192's network and feedback use them.

Network scores of the parity arms and the arms: CUDA, idea 192's predict_stacked (torch, inference only). The look-ahead votes use the numpy copy in both cases.

| arm | tier | stall MB | prefetch MB | charged MB | charged / feedback | charged / learned_192 | stall / feedback | stall / learned_192 | missed MB | uploads per view | off coarser (share of pairs) | off finer (share of pairs) | longest run (views) | served one level off MB |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| feedback | T100k | 15.135 | 11.492 | 26.627 | 1.000 | 0.229 | 1.000 | 1.936 | 15.135 | 8.10 | 0.0482 | 0.0000 | 2 | 0.000 |
| learned_192 | T100k | 7.818 | 108.311 | 116.129 | 4.361 | 1.000 | 0.517 | 1.000 | 7.818 | 22.48 | 0.0038 | 0.0007 | 2 | 0.000 |
| hold_H2 | T100k | 7.896 | 77.067 | 84.963 | 3.191 | 0.732 | 0.522 | 1.010 | 7.896 | 18.57 | 0.0037 | 0.0009 | 2 | 0.000 |
| hold_H4 | T100k | 8.464 | 54.639 | 63.104 | 2.370 | 0.543 | 0.559 | 1.083 | 8.464 | 15.67 | 0.0045 | 0.0022 | 2 | 0.000 |
| hold_H8 | T100k | 8.983 | 36.721 | 45.704 | 1.716 | 0.394 | 0.594 | 1.149 | 8.983 | 12.39 | 0.0065 | 0.0022 | 4 | 0.000 |
| confident_t0.5 | T100k | 29.966 | 12.344 | 42.311 | 1.589 | 0.364 | 1.980 | 3.833 | 29.966 | 7.12 | 0.0114 | 0.0147 | 4 | 0.000 |
| confident_t0.7 | T100k | 33.631 | 8.892 | 42.523 | 1.597 | 0.366 | 2.222 | 4.302 | 33.631 | 7.41 | 0.0091 | 0.0125 | 4 | 0.000 |
| confident_t0.9 | T100k | 40.572 | 4.158 | 44.730 | 1.680 | 0.385 | 2.681 | 5.190 | 40.572 | 8.41 | 0.0058 | 0.0091 | 3 | 0.000 |
| feedback_plus_t0.5 | T100k | 15.135 | 11.492 | 26.627 | 1.000 | 0.229 | 1.000 | 1.936 | 15.135 | 8.10 | 0.0482 | 0.0000 | 2 | 0.000 |
| feedback_plus_t0.7 | T100k | 15.135 | 11.492 | 26.627 | 1.000 | 0.229 | 1.000 | 1.936 | 15.135 | 8.10 | 0.0482 | 0.0000 | 2 | 0.000 |
| feedback_plus_t0.9 | T100k | 15.135 | 11.492 | 26.627 | 1.000 | 0.229 | 1.000 | 1.936 | 15.135 | 8.10 | 0.0482 | 0.0000 | 2 | 0.000 |
| averaged_a0.3 | T100k | 7.720 | 21.243 | 28.963 | 1.088 | 0.249 | 0.510 | 0.988 | 7.720 | 5.27 | 0.0011 | 0.0004 | 2 | 0.000 |
| averaged_a0.5 | T100k | 7.624 | 29.874 | 37.498 | 1.408 | 0.323 | 0.504 | 0.975 | 7.624 | 7.03 | 0.0014 | 0.0003 | 2 | 0.000 |
| averaged_a0.7 | T100k | 7.159 | 42.642 | 49.801 | 1.870 | 0.429 | 0.473 | 0.916 | 7.159 | 9.32 | 0.0023 | 0.0004 | 2 | 0.000 |
| hysteresis_P2 | T100k | 10.058 | 23.079 | 33.138 | 1.245 | 0.285 | 0.665 | 1.287 | 10.058 | 10.32 | 0.0046 | 0.0002 | 2 | 0.000 |
| hysteresis_P4 | T100k | 10.716 | 15.619 | 26.335 | 0.989 | 0.227 | 0.708 | 1.371 | 10.716 | 8.56 | 0.0061 | 0.0001 | 5 | 0.000 |
| nearest_level | T100k | 5.307 | 108.719 | 114.026 | 4.282 | 0.982 | 0.351 | 0.679 | 5.307 | 22.47 | 0.0038 | 0.0007 | 2 | 2.511 |
| lookahead_boost | T100k | 10.181 | 199.532 | 209.713 | 7.876 | 1.806 | 0.673 | 1.302 | 10.181 | 40.60 | 0.0104 | 0.0052 | 2 | 0.000 |
| lookahead_vote | T100k | 7.818 | 108.311 | 116.129 | 4.361 | 1.000 | 0.517 | 1.000 | 7.818 | 22.48 | 0.0038 | 0.0007 | 2 | 0.000 |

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
- lookahead_boost: stop rule **stop**; total charged bytes at or below feedback's in every tier: no
- lookahead_vote: stop rule **stop**; total charged bytes at or below feedback's in every tier: no

Tuned settings (tier totals on the training path): {"T100k": {"lookahead_boost": {"K": 4, "N": 1, "M": 0.5, "H": 0, "rule_met": true, "charged_bytes": 511149632.0, "stall_bytes": 11970560.0}, "lookahead_vote": {"K": 4, "N": 1, "M": 0.5, "H": 0, "rule_met": true, "charged_bytes": 259401984.0, "stall_bytes": 6231040.0}}}

Pose error of the extrapolated views (degrees): median 61.05, 95th percentile 138.10.

GPU batch (inference only, reported): {"status": "measured", "device_name": "NVIDIA GeForce RTX 3080 Laptop GPU", "torch": "2.8.0+cu126", "batches": {"1": {"per_call_us": 272.1999999995006, "per_view_us": 272.1999999995006}, "2": {"per_call_us": 272.7499999997107, "per_view_us": 136.37499999985536}, "4": {"per_call_us": 266.400000000111, "per_view_us": 66.60000000002775}, "8": {"per_call_us": 267.5000000005312, "per_view_us": 33.43750.

## What this does not say

- Bytes and calls, not time; the timed step is not built.
- The network is idea 192's numpy copy; the look-ahead batch uses the same weights.
- A valid count is never a win.
