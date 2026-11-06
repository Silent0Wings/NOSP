# 57_bucket_table_vs_sah - gate summary (quick run)

frames per path: 60, replay rays: 16 x 16, datagen: 8 directions x 0.4,0.6,1,2,4,8 shells at 16 rays, blocks of 30 frames, 200 resamples  
gate: for every mesh the lead never saw (dragon_res4, dragon_res3, suzane_lvl_1): over the six nosp_runtime_replay paths, pooled bucket cost / pooled SAH cost < 1, and the upper bound of its 95 % block-bootstrap CI < 1, and the upper bound of the same CI on pooled bucket cost / pooled best-single-tree cost < 1  
Gate declared by the owner on 2026-11-06 (owner_decisions.md, 'Goal 2 decisions'), before any code or run.

**Verdict: FAIL - 0/3 meshes pass**

| mesh | role | bucket / SAH [95 % CI] | bucket / single tree [95 % CI] | mean per-frame bucket / SAH | passes |
|---|---|---:|---:|---:|---|
| bunny | reported | 1.01936 [1.01215, 1.02438] | 0.99110 [0.98232, 0.99692] | 1.01894 | - |
| dragon_res4 | gated | 0.98707 [0.98323, 0.99098] | 1.00335 [1.00069, 1.00507] | 0.98732 | no |
| dragon_res3 | gated | 1.00067 [0.99754, 1.00454] | 1.01812 [1.01577, 1.02047] | 1.00077 | no |
| suzane_lvl_1 | gated | 1.00741 [1.00375, 1.01123] | 0.98977 [0.98544, 0.99340] | 1.00767 | no |

## Per mesh

### bunny (reported, not gated)

4968 triangles. 9 buckets [78, 91, 73, 127, 61, 25, 20, 66, 4]. Best single tree: candidate 18 (axis 0, step 18, not in the table); on the selection poses it costs 0.99721 x SAH.

Pooled over 6 paths x 60 frames: bucket / SAH 1.01936 [1.01215, 1.02438], bucket / single tree 0.99110 [0.98232, 0.99692], single tree / SAH 1.02852 [1.02470, 1.03258]. Mean of per-frame bucket / SAH (the lead's statistic): 1.01894.

| path | share of SAH cost | bucket / SAH | single / SAH | bucket / single | mean per-frame bucket / SAH | flips | buckets used |
|---|---:|---:|---:|---:|---:|---:|---:|
| static | 0.157 | 1.00017 | 1.03198 | 0.96917 | 1.00017 | 0 | 1 |
| slow_orbit | 0.165 | 1.04265 | 1.03275 | 1.00959 | 1.04176 | 5 | 4 |
| fast_orbit | 0.173 | 1.02882 | 1.02174 | 1.00693 | 1.02975 | 3 | 4 |
| jitter | 0.157 | 1.00051 | 1.03101 | 0.97042 | 1.00051 | 0 | 1 |
| revisit | 0.180 | 1.02216 | 1.01350 | 1.00855 | 1.02228 | 6 | 4 |
| teleport | 0.168 | 1.01939 | 1.04191 | 0.97839 | 1.01918 | 2 | 3 |

### dragon_res4 (gated)

11102 triangles. 9 buckets [72, 19, 130, 73, 81, 37, 60, 66, 82]. Best single tree: candidate 18 (axis 0, step 18, not in the table); on the selection poses it costs 0.96867 x SAH.

Pooled over 6 paths x 60 frames: bucket / SAH 0.98707 [0.98323, 0.99098], bucket / single tree 1.00335 [1.00069, 1.00507], single tree / SAH 0.98378 [0.98115, 0.98677]. Mean of per-frame bucket / SAH (the lead's statistic): 0.98732.

| path | share of SAH cost | bucket / SAH | single / SAH | bucket / single | mean per-frame bucket / SAH | flips | buckets used |
|---|---:|---:|---:|---:|---:|---:|---:|
| static | 0.167 | 0.98546 | 0.99434 | 0.99106 | 0.98546 | 0 | 1 |
| slow_orbit | 0.163 | 1.00085 | 0.98889 | 1.01210 | 1.00089 | 1 | 2 |
| fast_orbit | 0.162 | 0.96547 | 0.96014 | 1.00555 | 0.96543 | 2 | 3 |
| jitter | 0.166 | 0.98908 | 0.99991 | 0.98917 | 0.98914 | 0 | 1 |
| revisit | 0.175 | 0.97041 | 0.96051 | 1.01031 | 0.97100 | 4 | 3 |
| teleport | 0.167 | 1.01172 | 0.99957 | 1.01215 | 1.01198 | 2 | 3 |

### dragon_res3 (gated)

47794 triangles. 20 buckets [129, 20, 77, 15, 75, 111, 19, 130, 28, 60, 69, 13, 64, 116, 32, 128, 65, 21, 135, 12]. Best single tree: candidate 19 (axis 0, step 19, slot 6 of the table); on the selection poses it costs 0.98875 x SAH.

Pooled over 6 paths x 60 frames: bucket / SAH 1.00067 [0.99754, 1.00454], bucket / single tree 1.01812 [1.01577, 1.02047], single tree / SAH 0.98286 [0.98028, 0.98670]. Mean of per-frame bucket / SAH (the lead's statistic): 1.00077.

| path | share of SAH cost | bucket / SAH | single / SAH | bucket / single | mean per-frame bucket / SAH | flips | buckets used |
|---|---:|---:|---:|---:|---:|---:|---:|
| static | 0.169 | 1.01631 | 0.98440 | 1.03242 | 1.01631 | 0 | 1 |
| slow_orbit | 0.162 | 1.00660 | 0.99413 | 1.01255 | 1.00663 | 4 | 3 |
| fast_orbit | 0.159 | 0.98694 | 0.97348 | 1.01383 | 0.98642 | 5 | 5 |
| jitter | 0.169 | 1.01605 | 0.98611 | 1.03036 | 1.01610 | 0 | 1 |
| revisit | 0.171 | 0.98281 | 0.97185 | 1.01128 | 0.98357 | 6 | 4 |
| teleport | 0.171 | 0.99502 | 0.98719 | 1.00793 | 0.99557 | 2 | 3 |

### suzane_lvl_1 (gated)

3936 triangles. 20 buckets [124, 72, 89, 15, 17, 86, 71, 37, 125, 73, 126, 128, 18, 35, 29, 91, 70, 13, 85, 59]. Best single tree: candidate 125 (axis 2, step 23, slot 8 of the table); on the selection poses it costs 0.98480 x SAH.

Pooled over 6 paths x 60 frames: bucket / SAH 1.00741 [1.00375, 1.01123], bucket / single tree 0.98977 [0.98544, 0.99340], single tree / SAH 1.01782 [1.01472, 1.02156]. Mean of per-frame bucket / SAH (the lead's statistic): 1.00767.

| path | share of SAH cost | bucket / SAH | single / SAH | bucket / single | mean per-frame bucket / SAH | flips | buckets used |
|---|---:|---:|---:|---:|---:|---:|---:|
| static | 0.164 | 1.00168 | 1.03575 | 0.96711 | 1.00168 | 0 | 1 |
| slow_orbit | 0.170 | 1.00575 | 1.00466 | 1.00108 | 1.00587 | 5 | 3 |
| fast_orbit | 0.168 | 0.99718 | 0.99851 | 0.99866 | 0.99669 | 3 | 4 |
| jitter | 0.164 | 1.00531 | 1.03941 | 0.96720 | 1.00532 | 0 | 1 |
| revisit | 0.175 | 1.00961 | 1.00571 | 1.00388 | 1.01050 | 5 | 4 |
| teleport | 0.159 | 1.02566 | 1.02500 | 1.00064 | 1.02598 | 2 | 3 |

## What this does not show

- **The cost is the proxy** Ct * boxes + Ci * triangles on a 16 x 16 ray grid per frame, not wall time.
- **Swap time is not counted.** A flip is charged nothing, and the lookup's time is not compared.
- **One seed per mesh.** The direction lattice is the lead's (nosp_datagen's scatter ignores --seed), so the CI covers which replay blocks were drawn, not which dataset or bucket table was.
- **The replay paths are deterministic and scripted**, and they are the lead's six. A CI over their blocks says nothing about other camera motion. Static and jitter hold one pose, so their blocks barely vary.
- **Bunny is the lead's own mesh and paths**, so it is reported, not gated.
