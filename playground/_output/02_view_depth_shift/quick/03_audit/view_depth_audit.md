# 02_view_depth_shift - wide-band view-depth headroom audit (G1, quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8_fam-view_depth_view-depth-range_cameratofar_view-depth-steps_64.nospds`  
views: 240 (240 with a valid family-1 oracle)  
camera_to_far stations: 64 per view; 77.8 % degenerate (one-sided, kept as +inf; never the oracle)  

**G1: mean per-view wide-band view-depth headroom over SAH = -0.919 % (required >= 1.0 %)**

- pooled: 1 - sum(C_opt) / sum(C_SAH) = -1.725 %
- axis family (0) oracle, same views: mean 3.722 %
- views where the wide-band view-depth oracle beats the axis oracle: 5/240
- recomputed headroom vs the sidecar's headroomPct: max |diff| 5.938e-07 pct-points

| shell | radius (from AABB centre) | views | mean wide-band view-depth headroom % | mean axis headroom % |
|---:|---:|---:|---:|---:|
| 0 | 0.1499 | 40 | -1.348 | 3.013 |
| 1 | 0.2248 | 40 | -2.581 | 2.026 |
| 2 | 0.3747 | 40 | -2.138 | 4.268 |
| 3 | 0.7494 | 40 | -0.084 | 5.834 |
| 4 | 1.499 | 40 | 0.747 | 6.358 |
| 5 | 2.998 | 40 | -0.113 | 0.833 |
