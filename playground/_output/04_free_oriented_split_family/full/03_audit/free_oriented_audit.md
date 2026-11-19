# 04_free_oriented_split_family - free-oriented headroom audit (G1, full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8_fam-free_oriented.nospds`  
views: 6000 (6000 with a valid family-3 oracle)  
**Caveat:** ordering residual on the oracle planes: mean 1.00 % of rays visit the far child first, max 71.02 %; 225/6000 views over 5 %   (part of a measured gain may be an ordering artifact)  

**G1: mean per-view free-oriented headroom over SAH = 0.969 % (required >= 1.0 %)**

- pooled: 1 - sum(C_opt) / sum(C_SAH) = 1.215 %
- axis family (0) oracle, same views: mean 1.231 %
- views where the free-oriented oracle beats the axis oracle: 1218/6000
- recomputed headroom vs the sidecar's headroomPct: max |diff| 6.672e-07 pct-points

| shell | radius (from AABB centre) | views | mean free-oriented headroom % | mean axis headroom % |
|---:|---:|---:|---:|---:|
| 0 | 0.1499 | 1000 | 1.913 | 2.197 |
| 1 | 0.2248 | 1000 | 0.509 | 0.829 |
| 2 | 0.3747 | 1000 | 0.353 | 0.679 |
| 3 | 0.7494 | 1000 | 0.674 | 1.032 |
| 4 | 1.499 | 1000 | 1.353 | 1.569 |
| 5 | 2.998 | 1000 | 1.013 | 1.080 |
