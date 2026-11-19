# Audit: idea 165 full run (2026-11-19), read only

Scope: stored outputs in `playground/_output/165_configurable_onion_cache/full/` and the code in `playground/165_configurable_onion_cache/` (read only). Helper script: `.ignore/audit/scratch_audit_165_full_run/analyse.py` (reads CSVs, writes nothing else). No flow, tool or timed run. Frame rule as in `scripts/run_flow.py::_frame`: GPU = mean of cold and warm, frame = max(GPU, host submit) + host decide. Numbers below are pooled means over 9 meshes x 3 seeds x 108 held-out views unless stated.

## 1. Held-out arms against the chosen setting

Only these arms were timed on held-out views: whole mesh, V2 (K=1, zone 2, linear, per view), V2 twin (A/A), chosen onion, and the reported two-layer arm (K=1, zone 2, outer zone 4, refresh 16; reported, not gated). The 48 grid points were timed only on the 72 tuning views.

Whole frame time, microseconds (chosen setting in last column of each row, faster by the % shown):

| protocol | tier | whole | V2 | V2 twin | two_layer | chosen |
|---|---|---|---|---|---|---|
| per view | T100k | 12.81 | 10.43 | 10.43 | 9.03 | 7.43 |
| per view | T250k | 28.07 | 19.43 | 19.40 | 18.12 | 16.53 |
| per view | T500k | 58.03 | 33.68 | 33.64 | 31.78 | 29.48 |
| tour | T100k | 12.80 | 10.32 | 10.32 | 9.03 | 6.83 |
| tour | T250k | 28.08 | 19.35 | 19.33 | 18.12 | 15.87 |
| tour | T500k | 58.03 | 33.50 | 33.46 | 31.80 | 28.67 |

No reported arm is faster than the chosen setting on the held-out views at any mesh size. The closest arm is two_layer: the chosen setting is faster by a median of 19.8 / 9.0 / 7.3 % (per view, T100k / T250k / T500k) and 26.5 / 12.6 / 9.9 % (tour). The smallest mesh-seed margin is 6.6 %.

## 2. Tuning hygiene

- Tuning uses only the 24 tuning directions per tuning mesh (T100k_1, T250k_1, T500k_1: 72 views). Held-out views are idea 149's 108 rows per mesh (ids 924-959, 1164-1199, 1404-1439), not used by tuning.
- Split rule (`onion_rule.split_tuning_directions`, seed 165): each tuning direction is at least 5 degrees from every held-out direction. Checked on T100k_1: closest tuning-to-held angle 5.11 degrees.
- `HeldOutGuard` only checks ids 100000+i against held ids, so it can never fire. Disjointness rests on the 5-degree geometry rule. I checked it on T100k_1 only.
- Choice: per view, K=4 zone 4 linear scored 13.83 us on the tuning views (V2 17.29 us, rank 1 of 24). Tour, K=4 zone 4 linear 13.29 us (V2 17.10 us). Both are the argmin in `frozen_settings.json`.
- Frozen file: written 06:47:21 UTC, the end of the tune stage. First timed CSV 06:47:58. Recomputed digest (`settings_sha256`, canonical JSON) equals the stored `4a9fbd1b...734e378`. `verify_frozen` runs at timing start.

## 3. Fairness

- Yes. V2 is run by the same binary (x165, sha 3d9954...), same args, same views, same protocol, same frame rule. Its host decide is inside the frame. Tour uses the same order (`split_tour_order`, seed 20261165) for every arm.
- A/A: the V2 baseline is run twice in one process (`base`, `base_b`), positions rotate across rounds (0/1/2).
- Worst of 3 seeds per mesh: yes (`worst_seed_choice`). The bootstrap is over held-out views (directions), 10000 resamples, joint across meshes.
- Caveat: the gate's baseline is V2 (K=1, zone 2), as in config `v2_setting`, which matches 160's V2. The two-layer arm is a separate reported arm.

## 4. Holes

Holes per view = (holes_cold + holes_warm) / (2 x visible_parts), averaged over views. Reported only.

- V2: 0.429 / 0.585 / 0.409 %. Chosen: 0.429 / 0.587 / 0.410 %. Two-layer: 0.430 / 0.586 / 0.410 % (T100k / T250k / T500k). Whole mesh: 0 by definition.
- The larger zone (4 vs 2) does not raise holes measurably on these views.

## 5. Estimate

- The full estimate (64.5 min) is `per x views x rounds x procs x 2 x 9 x seeds`, with procs = 3. Each (mesh, seed, protocol) runs 6 arm-slots: base process 3 (whole, V2, V2 twin), tuned process 2 (whole, tuned), two-layer 1. So the formula counts half the work.
- Corrected: 0.008842 s x 108 views x 25 rounds (20 + 5 warm-up) x 6 slots x 54 = 7735 s. Plus tune 764 s, plus about 1.6 s per process (162 processes). Total about 8750 s, against 8757 s measured (146 min).
- The estimate also labels itself "from the quick run" in full mode, but it uses the full run's own tune time. The quick per-view-round (4.56 ms, one mesh, two grid points) is half the full value (8.84 ms, three meshes, 48 points).
- The warning for a run over 3 hours prints only in quick mode. A full estimate between 180 and 270 min runs silently.

## 6. What could make the pass wrong

- Median mesh: the median mesh of each tier is the tuning mesh (_1): T100k 0.689, T250k 0.853, T500k 0.879. Views are not shared, so this is not a leak. The two non-tuning meshes per tier stay below 1 (0.580-0.800 vs V2).
- The estimate label and the missing full-mode warning do not touch the verdict.
- Hardware: the foreign load peak (OneDrive, 130 % of a core at sample #26, 07:28 UTC) is the separate record problem. Clock dips at #6 and #16 (1545 and 1245 MHz) carry bit 0x1 (idle clock), not thermal bits.

CLEAN apart from the hardware record
