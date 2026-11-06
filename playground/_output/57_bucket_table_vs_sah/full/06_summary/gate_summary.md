# 57_bucket_table_vs_sah - gate summary (full run)

frames per path: 300, replay rays: 32 x 32, datagen: 1000 directions x 0.4,0.6,1,2,4,8 shells at 64 rays, blocks of 30 frames, 10000 resamples  
gate: for every mesh the lead never saw (dragon_res4, dragon_res3, suzane_lvl_1): over the six nosp_runtime_replay paths, pooled bucket cost / pooled SAH cost < 1, and the upper bound of its 95 % block-bootstrap CI < 1, and the upper bound of the same CI on pooled bucket cost / pooled best-single-tree cost < 1  
Gate declared by the owner on 2026-11-06 (owner_decisions.md, 'Goal 2 decisions'), before any code or run.

**Verdict: FAIL - 2/3 meshes pass**

| mesh | role | bucket / SAH [95 % CI] | bucket / single tree [95 % CI] | mean per-frame bucket / SAH | passes |
|---|---|---:|---:|---:|---|
| bunny | reported | 0.99312 [0.99210, 0.99424] | 0.99118 [0.99043, 0.99195] | 0.99303 | - |
| dragon_res4 | gated | 0.98278 [0.98078, 0.98470] | 0.99105 [0.98946, 0.99264] | 0.98261 | yes |
| dragon_res3 | gated | 0.99066 [0.98902, 0.99233] | 0.99304 [0.99144, 0.99477] | 0.99047 | yes |
| suzane_lvl_1 | gated | 0.99001 [0.98833, 0.99163] | 1.00164 [0.99999, 1.00323] | 0.98989 | no |

## Per mesh

### bunny (reported, not gated)

4968 triangles. 10 buckets [73, 18, 16, 40, 87, 28, 83, 32, 19, 76]. Best single tree: candidate 73 (axis 1, step 22, slot 0 of the table); on the selection poses it costs 1.00035 x SAH.

Pooled over 6 paths x 300 frames: bucket / SAH 0.99312 [0.99210, 0.99424], bucket / single tree 0.99118 [0.99043, 0.99195], single tree / SAH 1.00196 [1.00137, 1.00258]. Mean of per-frame bucket / SAH (the lead's statistic): 0.99303.

| path | share of SAH cost | bucket / SAH | single / SAH | bucket / single | mean per-frame bucket / SAH | flips | buckets used |
|---|---:|---:|---:|---:|---:|---:|---:|
| static | 0.162 | 0.98736 | 1.00719 | 0.98031 | 0.98736 | 0 | 1 |
| slow_orbit | 0.173 | 0.99429 | 0.99873 | 0.99556 | 0.99433 | 13 | 2 |
| fast_orbit | 0.164 | 0.99758 | 0.99994 | 0.99764 | 0.99757 | 53 | 8 |
| jitter | 0.161 | 0.98734 | 1.00713 | 0.98035 | 0.98734 | 0 | 1 |
| revisit | 0.176 | 0.99646 | 0.99942 | 0.99704 | 0.99647 | 20 | 4 |
| teleport | 0.164 | 0.99521 | 0.99985 | 0.99536 | 0.99511 | 14 | 5 |

### dragon_res4 (gated)

11102 triangles. 9 buckets [17, 19, 29, 18, 79, 59, 69, 60, 30]. Best single tree: candidate 18 (axis 0, step 18, slot 3 of the table); on the selection poses it costs 0.97888 x SAH.

Pooled over 6 paths x 300 frames: bucket / SAH 0.98278 [0.98078, 0.98470], bucket / single tree 0.99105 [0.98946, 0.99264], single tree / SAH 0.99166 [0.98954, 0.99379]. Mean of per-frame bucket / SAH (the lead's statistic): 0.98261.

| path | share of SAH cost | bucket / SAH | single / SAH | bucket / single | mean per-frame bucket / SAH | flips | buckets used |
|---|---:|---:|---:|---:|---:|---:|---:|
| static | 0.161 | 0.98573 | 1.00195 | 0.98380 | 0.98573 | 0 | 1 |
| slow_orbit | 0.177 | 0.98790 | 0.99139 | 0.99647 | 0.98794 | 14 | 6 |
| fast_orbit | 0.162 | 0.97872 | 0.98645 | 0.99216 | 0.97810 | 30 | 5 |
| jitter | 0.161 | 0.98475 | 0.99869 | 0.98604 | 0.98476 | 0 | 1 |
| revisit | 0.177 | 0.98026 | 0.98272 | 0.99750 | 0.98028 | 16 | 5 |
| teleport | 0.162 | 0.97913 | 0.98963 | 0.98939 | 0.97887 | 12 | 4 |

### dragon_res3 (gated)

47794 triangles. 11 buckets [19, 30, 15, 13, 28, 29, 130, 20, 77, 61, 27]. Best single tree: candidate 19 (axis 0, step 19, slot 0 of the table); on the selection poses it costs 0.99192 x SAH.

Pooled over 6 paths x 300 frames: bucket / SAH 0.99066 [0.98902, 0.99233], bucket / single tree 0.99304 [0.99144, 0.99477], single tree / SAH 0.99760 [0.99603, 0.99914]. Mean of per-frame bucket / SAH (the lead's statistic): 0.99047.

| path | share of SAH cost | bucket / SAH | single / SAH | bucket / single | mean per-frame bucket / SAH | flips | buckets used |
|---|---:|---:|---:|---:|---:|---:|---:|
| static | 0.161 | 0.99215 | 1.00510 | 0.98712 | 0.99215 | 0 | 1 |
| slow_orbit | 0.176 | 0.99561 | 0.99942 | 0.99619 | 0.99543 | 13 | 5 |
| fast_orbit | 0.163 | 0.98778 | 0.99224 | 0.99551 | 0.98739 | 51 | 9 |
| jitter | 0.161 | 0.99212 | 1.00299 | 0.98916 | 0.99213 | 0 | 1 |
| revisit | 0.177 | 0.99285 | 0.99467 | 0.99817 | 0.99277 | 18 | 6 |
| teleport | 0.163 | 0.98290 | 0.99146 | 0.99136 | 0.98294 | 14 | 4 |

### suzane_lvl_1 (gated)

3936 triangles. 8 buckets [130, 125, 89, 72, 35, 73, 133, 25]. Best single tree: candidate 130 (axis 2, step 28, slot 0 of the table); on the selection poses it costs 0.98436 x SAH.

Pooled over 6 paths x 300 frames: bucket / SAH 0.99001 [0.98833, 0.99163], bucket / single tree 1.00164 [0.99999, 1.00323], single tree / SAH 0.98839 [0.98731, 0.98946]. Mean of per-frame bucket / SAH (the lead's statistic): 0.98989.

| path | share of SAH cost | bucket / SAH | single / SAH | bucket / single | mean per-frame bucket / SAH | flips | buckets used |
|---|---:|---:|---:|---:|---:|---:|---:|
| static | 0.166 | 0.99562 | 0.98431 | 1.01149 | 0.99562 | 0 | 1 |
| slow_orbit | 0.174 | 0.99291 | 0.99405 | 0.99886 | 0.99288 | 17 | 5 |
| fast_orbit | 0.159 | 0.98602 | 0.98668 | 0.99933 | 0.98583 | 39 | 7 |
| jitter | 0.166 | 0.99545 | 0.98811 | 1.00743 | 0.99544 | 0 | 1 |
| revisit | 0.174 | 0.98964 | 0.98916 | 1.00049 | 0.98970 | 28 | 5 |
| teleport | 0.162 | 0.97989 | 0.98763 | 0.99217 | 0.97984 | 14 | 6 |

## What this does not show

- **The cost is the proxy** Ct * boxes + Ci * triangles on a 32 x 32 ray grid per frame, not wall time.
- **Swap time is not counted.** A flip is charged nothing, and the lookup's time is not compared.
- **One seed per mesh.** The direction lattice is the lead's (nosp_datagen's scatter ignores --seed), so the CI covers which replay blocks were drawn, not which dataset or bucket table was.
- **The replay paths are deterministic and scripted**, and they are the lead's six. A CI over their blocks says nothing about other camera motion. Static and jitter hold one pose, so their blocks barely vary.
- **Bunny is the lead's own mesh and paths**, so it is reported, not gated.
