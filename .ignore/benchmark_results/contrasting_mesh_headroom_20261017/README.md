# Root-split headroom across meshes (2026-10-17)

Owner decision for `bunny-headroom-exhausted` / `baseline-strength-sbvh`: measure G1 headroom on contrasting meshes first.

**Method.** Every mesh is collected with the same settings: `nosp_datagen --views 40 --rays 64 --seed 1337 --radius-scales 0.4,0.6,1,2,4,8` (240 views). The bunny uses the cached dataset with the same flags. Each dataset is then scored by `nosp_headroom_audit --group-by-radius`.

| mesh | oracle vs SAH | oracle vs best constant cell | audit verdict |
|---|---:|---:|---|
| high_depth_complexity | 3.932 % | **3.932 %** | LEARNABLE |
| curved_torus | 1.976 % | 1.971 % | LEARNABLE |
| ellipsoid_cluster | 3.168 % | 1.841 % | LEARNABLE |
| bunny | 1.267 % | 1.279 % | LEARNABLE |
| elongated_diagonal | 1.235 % | 1.235 % | LEARNABLE |

**Reading.**
- This is the root axis split only (the headroom audit), the same measure as the G1 pre-checks.
- `high_depth_complexity` has about 3× the bunny's per-view headroom over the best constant split. It is the strongest candidate for continuing the per-view ideas.
- All five clear the audit's 1 % threshold. On the bunny, the per-family and multi-level G1 gates (ideas 02–08) failed with less than that.
- An earlier, non-comparable pass over idea 17's 80-view / 32² datasets gave similar ordering: high_depth_complexity 4.753 %, ellipsoid_cluster 1.706 %, curved_torus 1.752 %, elongated_diagonal 1.709 %.

**Files:** `*_v40_r64_shells.{md,csv}` (per-shell breakdown), the datagen and audit logs, and the datasets `*_v40_r64_shells.nospds`.
