# 03_camera_frame_split_family - camera-frame headroom audit (G1, quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8_fam-camera_frame.nospds`  
views: 240 (240 with a valid family-2 oracle)  

**G1: mean per-view camera-frame headroom over SAH = 1.266 % (required >= 1.0 %)**

- pooled: 1 - sum(C_opt) / sum(C_SAH) = -0.333 %
- axis family (0) oracle, same views: mean 3.722 %
- views where the camera-frame oracle beats the axis oracle: 17/240
- recomputed headroom vs the sidecar's headroomPct: max |diff| 5.589e-07 pct-points

| shell | radius (from AABB centre) | views | mean camera-frame headroom % | mean axis headroom % |
|---:|---:|---:|---:|---:|
| 0 | 0.1499 | 40 | -0.512 | 3.013 |
| 1 | 0.2248 | 40 | -1.207 | 2.026 |
| 2 | 0.3747 | 40 | 0.662 | 4.268 |
| 3 | 0.7494 | 40 | 3.161 | 5.834 |
| 4 | 1.499 | 40 | 4.696 | 6.358 |
| 5 | 2.998 | 40 | 0.797 | 0.833 |
