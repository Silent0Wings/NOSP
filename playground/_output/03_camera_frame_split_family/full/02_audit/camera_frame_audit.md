# 03_camera_frame_split_family - camera-frame headroom audit (G1, full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8_fam-camera_frame.nospds`  
views: 6000 (6000 with a valid family-2 oracle)  

**G1: mean per-view camera-frame headroom over SAH = -0.812 % (required >= 1.0 %)**

- pooled: 1 - sum(C_opt) / sum(C_SAH) = -1.385 %
- axis family (0) oracle, same views: mean 1.231 %
- views where the camera-frame oracle beats the axis oracle: 254/6000
- recomputed headroom vs the sidecar's headroomPct: max |diff| 5.671e-07 pct-points

| shell | radius (from AABB centre) | views | mean camera-frame headroom % | mean axis headroom % |
|---:|---:|---:|---:|---:|
| 0 | 0.1499 | 1000 | -1.067 | 2.197 |
| 1 | 0.2248 | 1000 | -1.920 | 0.829 |
| 2 | 0.3747 | 1000 | -1.805 | 0.679 |
| 3 | 0.7494 | 1000 | -1.042 | 1.032 |
| 4 | 1.499 | 1000 | 0.328 | 1.569 |
| 5 | 2.998 | 1000 | 0.635 | 1.080 |
