# 04_free_oriented_split_family - free-oriented headroom audit (G1, quick run)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8_fam-free_oriented.nospds`  
views: 240 (240 with a valid family-3 oracle)  
**Caveat:** ordering residual on the oracle planes: mean 3.22 % of rays visit the far child first, max 71.09 %; 25/240 views over 5 %   (part of a measured gain may be an ordering artifact)  

**G1: mean per-view free-oriented headroom over SAH = 3.564 % (required >= 1.0 %)**

- pooled: 1 - sum(C_opt) / sum(C_SAH) = 2.643 %
- axis family (0) oracle, same views: mean 3.722 %
- views where the free-oriented oracle beats the axis oracle: 66/240
- recomputed headroom vs the sidecar's headroomPct: max |diff| 7.604e-07 pct-points

| shell | radius (from AABB centre) | views | mean free-oriented headroom % | mean axis headroom % |
|---:|---:|---:|---:|---:|
| 0 | 0.1499 | 40 | 2.614 | 3.013 |
| 1 | 0.2248 | 40 | 1.578 | 2.026 |
| 2 | 0.3747 | 40 | 3.918 | 4.268 |
| 3 | 0.7494 | 40 | 5.788 | 5.834 |
| 4 | 1.499 | 40 | 6.342 | 6.358 |
| 5 | 2.998 | 40 | 1.142 | 0.833 |
