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

## Static-baseline strength per mesh (owner decision 2026-10-17: report both SAH and SBVH)

`nosp_tinybvh_compare --mesh M --views 64 --rays 64` traces every tree with the project's kernel. Hit/miss disagreements are 0 on every mesh. Values are composite cost relative to the project's SAH.

| mesh | tinybvh binned SAH | tinybvh SBVH | per-view oracle vs best constant (above) |
|---|---:|---:|---:|
| high_depth_complexity | **0.8927** | **0.8927** | 3.932 % |
| ellipsoid_cluster | 0.9750 | 0.9750 | 1.841 % |
| elongated_diagonal | 0.9764 | 0.9768 | 1.235 % |
| bunny | 0.9952 | 0.9892 | 1.279 % |
| curved_torus | 1.0483 | 1.0483 | 1.971 % |

**Reading.**
- On `high_depth_complexity` a better STATIC builder (tinybvh) is 10.7 % cheaper than the project's SAH, about 2.7× the per-view headroom measured against the project's SAH. Before any per-view work on that mesh, headroom must be re-stated against the strongest static tree, or the project's builder improved.
- On `curved_torus` the project's SAH beats tinybvh by 4.8 %.
- Per-mesh reports: `sbvh_<mesh>.md`.
