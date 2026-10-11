# 02_view_depth_shift - wide-band view-depth headroom audit (G1, full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8_fam-view_depth_view-depth-range_cameratofar_view-depth-steps_64.nospds`  
views: 6000 (6000 with a valid family-1 oracle)  
camera_to_far stations: 64 per view; 77.8 % degenerate (one-sided, kept as +inf; never the oracle)  

**G1: mean per-view wide-band view-depth headroom over SAH = -2.244 % (required >= 1.0 %)**

- pooled: 1 - sum(C_opt) / sum(C_SAH) = -2.595 %
- axis family (0) oracle, same views: mean 1.231 %
- views where the wide-band view-depth oracle beats the axis oracle: 44/6000
- recomputed headroom vs the sidecar's headroomPct: max |diff| 6.903e-07 pct-points

| shell | radius (from AABB centre) | views | mean wide-band view-depth headroom % | mean axis headroom % |
|---:|---:|---:|---:|---:|
| 0 | 0.1499 | 1000 | -1.896 | 2.197 |
| 1 | 0.2248 | 1000 | -3.390 | 0.829 |
| 2 | 0.3747 | 1000 | -3.531 | 0.679 |
| 3 | 0.7494 | 1000 | -2.940 | 1.032 |
| 4 | 1.499 | 1000 | -1.285 | 1.569 |
| 5 | 2.998 | 1000 | -0.424 | 1.080 |
