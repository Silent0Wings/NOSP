# Pre-check 176: the tree winners 75 and 81 on a scene that fires rays

Date: 2026-11-20. Read-only. No tool, flow, benchmark or training was run. No git command that changes anything.
Scratch scripts and outputs: `C:\Users\Gica\AppData\Local\Temp\claude\a6b8ec732ca27106\ee711c67-63be-4980-a173-79cb51cd70d4\scratchpad\precheck176\`.
Percentages are % of counted cost unless the text says time. "Gain" means the winner's cost is that much lower.

precheck_176: CANNOT TELL

- Visibility rays from the camera paths (option a): NO ROOM. The gain is about 1 % to 3 % of counted cost. The per-view pick alone costs about as much as the whole traversal of a frame. Section 4.
- Shadow rays to the fixed sun (option b): CANNOT TELL. The winners never counted sun rays. The estimate sits near the 2 % line against plain bvh-index, and the strongest baseline may beat the rule on large meshes. One counted run (no timing) settles it: a per-object sun pick on the nine scene meshes, counted against default SAH, plain bvh-index and the best panel member, at S10, S40 and S160.
- Plan file: `.ignore/implementation/plan_ray_scene_tree_winners.md` (written, because the verdict is CANNOT TELL).

## Short answer

1. The per-view pick is the problem, not the counts. 81 timed the pick's lookup at about 0.09 ms per view. A visibility frame at S10 has about 5 visible objects, so the pick costs about 0.44 ms. The counted traversal of that frame is about 0.44 ms too. The gain is about 5 microseconds.
2. The counted gain is larger than the 170 note said. 170 weighted composite gains that include misses, which dilutes them. On the hit rays the gain is about 5 % at every distance (section 3).
3. A two-level tree is diluted by the top level. At S10 to S160 the mesh trees carry 22 % to 64 % of counted cost, depending on the top tree's cost (section 4).
4. Shadow rays start on the object itself, so every such ray enters its own mesh tree. The dilution then disappears. A fixed sun gives one pick per object, so no per-frame pick cost. This is the only route that could pay. It is unmeasured.

## 1. What 75 and 81 measured

| Item | What the record says | Where |
|---|---|---|
| Rays | Primary rays from each view's pinhole camera, M x M grid, M = 64, so 4096 rays per view. Field of view 45 degrees (the poses' `fovy`). | `winning_ideas/75_root_split_bvh_index/cpp/src/nosp_x75_root_bvh.cpp:627-628` (GenerateRayGrid per view); `configs/root.json` ("rays": 64); `playground/_output/72_baseline_panel/full/02_measure/<mesh>/poses.csv` (fovy 45) |
| Self-check rays | 32 x 32 grid per pose, only for the self-check | `nosp_x75_root_bvh.cpp:467` |
| Tree per plane | One of 153 axis planes at the root. Each side built with `BuildCountedBvhIndex`, bucket 4, 16 bins. Sides joined under a new root. A rejected plane has no tree. | `nosp_x75_root_bvh.cpp:57, 279-308`; `configs/root.json` ("bucket": 4, "bins": 16) |
| Builder of the sides | bvh-index (madmann91-style binned SAH, leaf clamped 1 to 15) | `playground/_output/72_baseline_panel/full/02_measure/bunny/entrants.json` (config B: bucket 4, depth 48, bins 16) |
| Default tree | default SAH, the panel's own tree; its config line is not printed in `entrants.json`; assumed to be the same config B (check) | `entrants.json`; `playground/_output/75_root_split_bvh_index/full/04_summary/gate_summary.md` |
| What is counted | Box tests and triangle tests per ray, summed over the view. Composite = Ct x box + Ci x tri, with Ct 1.0 and Ci 1.2. | `nosp_x75_root_bvh.cpp:310-314` (`TraceView`, `TraverseCountedTree<true>`) |
| Counted per view | 1440 views per mesh (240 directions x 6 shells). Gate on 216 held-out cap views (36 directions). | `playground/_output/75_root_split_bvh_index/full/03_score/scores.json`; `playground/_output/72_baseline_panel/full/02_measure/<mesh>/costs.npz` |
| What is timed (81) | Traversal only, `TraverseCountedTree<false>` over the view's ray grid, one thread, prebuilt trees, builds outside the timer. 26 meshes, 216 cap views, 50 timed rounds, warm-up 20. | `playground/80_root_bvh_retime/cpp/src/*` line 21 (timer); `winning_ideas/81_root_bvh_time_wider/scripts/sweep_core.py:287` (text "Traversal only, one thread"); `winning_ideas/81_root_bvh_time_wider/configs/sweep.json` |
| Pick lookup (81) | Not gated. Median 0.089 ms per view (range 0.082 to 0.123), measured as the batched `fit_predict` over 216 views, divided by 216. It includes the fit. | `winning_ideas/81_root_bvh_time_wider/scripts/sweep_core.py:164-182`; `playground/_output/81_root_bvh_time_wider/full/04_score/scores.json` |
| Time versus counted | Time ratio tracks the counted ratio (e.g. high_depth: time 0.957, counted 0.944). Median slope about 8.6 ns per composite unit (range 5.4 to 15.4). | `playground/_output/81_root_bvh_time_wider/full/05_summary/gate_summary.md`; `scores.json` (`delta_slope_ns_per_cost`) |

### Recorded gains (75, 81)

- Gated kNN pick versus default SAH, 9 meshes, counted, cap views: 0.845 to 0.985 ratio per mesh. Mean composite gain about 5.2 %. (`gate_summary.md`, lines 5 to 19.)
- Per shell, 9-mesh mean gain versus SAH (shells 0.4, 0.6, 1, 2, 4, 8 times R_auto): 5.2, 4.7, 4.7, 3.2, 1.6, 0.5 %. Same numbers as 170's note. (`gate_summary.md`, lines 49 to 61, averaged.)
- Gated versus plain bvh-index: 2.3 % mean (0.7 % to 7.2 % per mesh). (`gate_summary.md`, lines 21 to 33, column "kNN".)
- Gated versus the best panel member on the same mesh (`gate_summary.md`, lines 35 to 47): ratio 0.944, 1.017, 0.987, 1.073, 1.234, 0.985, 0.980, 0.988, 1.665. The rule is worse than the best panel member on 4 of 9 meshes: elongated_diagonal (2 %), curved_torus (7 %), suzane_lvl_1 (23 %), crytek_sponza (67 %). The gate used a "beats more than half of the panel" test, which these numbers pass, so the strongest-baseline view is new here.
- 81 timed on 26 meshes: time ratio versus SAH 0.13 to 0.99. Median by scene type: architecture 0.840, clutter 0.858, interior 0.932, organic 0.952, thin 0.971, low-poly 0.979. Versus plain bvh-index: 0.945 to 0.989 by type. Indicative: the README says each type has only 3 or 4 meshes. (`winning_ideas/81_root_bvh_time_wider/README.md`, Outcome paragraph.)

## 2. Ray workloads in the scene

Layouts: `playground/_output/166_real_scene_harness/scene_build/S10.json`, `S40.json`, `S160.json`. Paths: `paths_S10.json` etc. (9 paths of 600 frames each per size). Field of view 45 degrees, square (`playground/166_real_scene_harness/scripts/camera_paths.py:52, 315`). Objects are on a 2 x 5 (S10) grid with cell side about 8 units. Each object is one of nine pool meshes with a yaw and a translation (`objects[i].transform`).

### (a) Visibility rays from the camera paths

- Rays start at the camera. Each frame is a pinhole view with the same geometry as 72's poses.
- Shell unit: 75's shells are multiples of R_auto = 1.15 x half-diagonal / sin(22.5 degrees), about 3.0 half-diagonals (`src/camera/OrbitRig.cpp:274-288`; `include/nosp/camera/OrbitRig.hpp:114-118`). The scene pool's `unit_radius` uses the same formula (`scene_manifest.json`). 170's table used the pool's unit radius, which is the right unit. Its "sphere radius" column is not the 75 unit.
- Computed from the layouts (`scratchpad/precheck176/a4_pairs.py`): every 10th frame, 32 x 32 rays per frame, 540 frames per size. A visible pair is one object whose box is hit by at least one ray in that frame.

| Size | Visible objects per frame | Share of rays hitting no object box | Boxes hit per ray (mean / p99 / max) | Pairs by nearest shell 1R / 2R / 4R / 8R+ (%) |
|---|---:|---:|---|---|
| S10 | 4.9 | 83 % | 0.17 / 1 / 3 | 14 / 29 / 38 / 19 |
| S40 | 16.2 | 82 % | 0.21 / 2 / 4 | 2 / 11 / 28 / 59 |
| S160 | 31.4 | 78 % | 0.27 / 2 / 6 | 1 / 6 / 21 / 71 |

- The S10 shell shares match 170's table (13 / 33 / 37 / 17 %). The 170 shares are reproduced, so 170's shell weighting was right; its gain conversion was not (section 3).
- A ray that hits no object costs only the top level. About 80 % of rays do that.

### (b) Shadow rays to the fixed sun

- Sun directions from idea 169's config (`winning_ideas/169_scene_shadow_tables/configs/scene_shadow_tables.json`, `sun_seed_dirs`): azimuth, elevation in degrees: 222.39, 51.33 (seed 1337); 169.23, 59.13 (seed 2024); 116.58, 36.03 (seed 7). Elevations 36 to 59 degrees.
- In an object's frame the sun direction is the world direction turned by minus the object's yaw. Elevation is unchanged.
- Shadow rays start on the object's own surface. Every shadow ray from an object enters that object's mesh tree. So the top level is a small share of the work, and the mesh-tree share is high (estimate: 75 % to 95 %, not measured).
- The records hold no sun rays. 75 and 81 counted and timed camera-grid rays only.
- Shadow rays have no camera distance, so the shell argument does not apply directly. The nearest analog is a far camera (8 R or more), where the gain is smallest.
- Direction dependence (oracle gain, 9 meshes, by absolute elevation of the camera; `scratchpad/precheck176/a1_gain_by_shell.py` and the elevation bands run inline): shell 0.4 R: 5.2 % (below 20 degrees), 4.8 % (20 to 45), 7.5 % (above 45). Shell 2 R: 1.9 %, 2.5 %, 3.7 %. The sun's 36 to 59 degrees falls in the middle and upper bands. So the choice of key matters, but less than the distance does.

### Is the per-view pick meaningful for the sun?

- For a fixed sun, the key (direction in the object frame) is the same in every frame. So there is one pick per object and sun, as 169 does with stored rows. The per-frame pick cost then disappears.
- Whether a root picked for the sun direction beats a camera-view pick is not in the records. A per-direction oracle over the 153 planes would be a new count on sun rays. The 75 data show the oracle gap is small, so the kNN is not the weak point (oracle versus gated: 5.8 % versus 5.2 % at shell 0.4 R).

## 3. The two-level tree and dilution

Structure: one 153-plane tree per mesh in object frame (the 75 rule), plus a top tree over the instance boxes (bvh-index, default rule). Per ray: top tree first, then the mesh tree of each object whose box is hit.

- Mesh cost per hit ray (composite units, from 72's stored default SAH costs, per shell): 32.3, 27.2, 25.8, 26.1, 26.3, 26.0 (9-mesh mean; range about 21 to 44 across meshes). Method: `scratchpad/precheck176/a5_hitcost.py`. Misses are assumed to cost 1 box test, which is the root test.
- Share of 72's composite spent on hit rays, by shell: 99.8, 98.7, 90.9, 64.9, 30.3, 9.8 %.
- Key point: a ray that misses the mesh costs the same in every tree (one root box test). So the composite gain sits entirely on the hit rays. Dividing the composite gain by the hit-ray share gives the gain on mesh work: 5.2, 4.7, 5.2, 5.0, 5.4, 5.2 % by shell. Flat across distance. The 0.5 % at 8 R in 75's table is a dilution artifact of misses, not a weak rule.
- Top-level dilution: the top tree costs 4, 8 or 16 box tests per ray (estimates for a bvh top over 10, 40 or 160 boxes). The flat cull (N tests per ray) would dominate and is not a fair reference.
- Mesh-tree share of counted per-frame cost (estimate): S10 53 / 36 / 22 % (top 4 / 8 / 16). S40 58 / 40 / 25 %. S160 64 / 47 / 31 %.

Share of the scene's cost inside per-mesh trees: 22 % to 64 %, depending on the top tree. This is the dilution the owner asked about.

## 4. Expected gain (estimate from stored data)

Method: `a6_scene_gain.py` (vs default SAH) and `a7_vs_plain.py` (vs plain bvh-index). Mesh gain per hit ray by shell, weighted by the scene's hit rays per object-frame (64 x 64 rays, the 32 x 32 counts times 4).

| Size | Visibility, vs default SAH (top 4 / 8 / 16) | Visibility, vs plain bvh-index (top 4 / 8 / 16) | Pick cost per frame, per-view (ms) | Frame traversal, counted (top 8, ms, at 8.6 ns per unit) |
|---|---:|---:|---:|---:|
| S10 | 2.7 / 1.9 / 1.1 % | 1.6 / 1.1 / 0.7 % | 4.9 x 0.089 = 0.44 | about 0.44 |
| S40 | 3.0 / 2.1 / 1.3 % | 1.9 / 1.3 / 0.8 % | 16.2 x 0.089 = 1.44 | about 0.47 |
| S160 | 3.3 / 2.4 / 1.6 % | 2.1 / 1.6 / 1.0 % | 31.4 x 0.089 = 2.8 | about 0.53 |

- Reading: the gain versus plain bvh-index is 0.7 % to 2.1 % of counted cost. That is under the 2 % line for most top-tree choices.
- Time: time tracks counted cost in 81 (section 1), so the time gain is about the same percentage. Gain in microseconds at S10: about 5 microseconds per frame (1.1 % of 0.44 ms).
- Pick cost: 0.44 ms to 2.8 ms per frame, under the batched measure. The per-query cost (without the fit) was not measured and may be several times smaller. Even at one tenth of the batched cost, the pick is still about 9 times the gain at S10. So the visibility route has NO ROOM even if the counted gain were real.
- Shadow rays (b), estimate only: with little top dilution (mesh share 75 % to 95 %) and the hit-ray gain near 5 % versus SAH, the estimate is about 4 % to 5 % versus SAH and about 2 % to 3 % versus plain bvh-index. The strongest baseline per mesh can be better: the rule is worse than the best panel member on 4 of 9 meshes (section 1), and crytek_sponza, the largest recorded mesh (262k triangles), is the worst there. The scene meshes are 92k to 500k triangles. So the expected gain against the strongest baseline straddles 2 % and may be negative on the large meshes. Measured, not estimated, is the only way to decide.

Where the 170 note's 0.5 % to 2.4 % came from: pair-weighted composite gains with misses included. That understates the mesh-level gain (about 5 %) but ignores the top level and the pick cost. The corrected end-to-end visibility figure is 0.7 % to 2.1 % versus plain bvh-index. The 170 conclusion (no scene measurement for the winners' visibility case) still holds.

## 5. Cost of building it honestly

- Code: a new folder (for example `playground/176_scene_ray_tree_winners/`), copying 75's `nosp_x75_root_bvh.cpp` (plane classifier, join, counted trace) and adding (i) a top tree over instance boxes via `BuildCountedBvhIndex` (reads boxes only, existing code), (ii) a per-instance rigid transform of the ray in double precision, (iii) per-instance mesh-tree traversal with the adaptor that maps top leaves to instances. Estimate: 400 to 600 new C++ lines, plus the flow. Copy 75's kNN from idea 76 (`knn_core`, pinned in 75's config). No network. No GPU use is needed: the lookup is a CPU nearest-view query, and it is not a network.
- Fits: the stored views exist. All nine scene meshes have 1440-view datasets (240 directions x 6 shells, seed 1337, the same generator as 72): `playground/_cache/datasets/T*_v240_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` (nine files plus provenance). Poses can be dumped the way 72 and 75 did. These views are not the scene paths, so the rule "fit on other views" holds.
- Counting cost: 75 counted 154 trees per crytek mesh (262k triangles, 1440 views) in 15.2 s with 16 threads (one run, `playground/_output/75_root_split_bvh_index/full/state.json`). The scene meshes are 92k to 500k triangles. Estimate: 10 to 60 s per mesh. Plus the scene count: 22 million primary rays per size if every frame is counted; less if every 10th frame.
- Memory: 81's largest usable tree set is 280 MB (`scores.json`). A 500k-triangle mesh set is estimated at about 0.5 GB. Process one mesh at a time. The machine's RAM was not checked.
- Baselines: default SAH (config B), plain bvh-index (config B), the best panel member per mesh (from 75's gate table: tinybvh, uniform-grid or bvh-index depending on mesh). The top tree is the same in all arms.
- Gate, PROPOSED (not declared): counted cost of the sun shadow rays with the picked tree plus the top tree, at S10, S40 and S160, worst of the three suns (seeds 1337, 2024, 7, as 169), pooled ratio below 1 against default SAH, against plain bvh-index and against the best panel member, with the 95 % upper end below 1. The per-object sun pick is inside the cost. Holes reported only. The visibility route is not gated: it is rejected by the pick cost.
- Self-checks (planned, not run):
  1. Reproduce 75's recorded counts on one of its meshes (for example bunny) with the same poses: 0 difference against `x75_costs.bin`.
  2. Mixed-mesh check: a scene of two meshes, instance counts equal the single-mesh counts in object frame: 0 difference.
  3. Same hits with either tree: 0 differing closest hits (`t` and primitive) on sampled rays, as 75's self-check does.
  4. Top tree visits the same instances as a brute-force box test: 0 differing.
  5. Rigid transform round-trip: 0 differing ray directions beyond 1e-12.
- Run time estimate: counting only, about minutes per size (estimate). A timed follow-up would need a quiet machine (81's rule) and is not part of this pre-check.

## 6. Open points for the owner

1. Run the shadow-ray count (no timing) or stop here. Recommendation: run the count. It is cheap, it is the only route not killed by the pick cost, and it can settle the 2 % question. If the result is under 2 % against the strongest baseline, the route rests.
2. Top tree for both arms: a bvh over instance boxes with the default rule. Recommendation: yes. The top-level cost changes the visibility numbers by about 1.5 points, so the choice has to be fixed before any count.
3. Strongest baseline: the best panel member per mesh, or plain bvh-index only. Recommendation: the best panel member per mesh (the owner's standard gate), with plain bvh-index also reported.
4. Shell unit: keep R_auto from `OrbitRig` (as 75 and 170). Recommendation: yes.
5. Winner 157: keep it out of the scene (as 170 said). Recommendation: yes.

## Not verified

- No tool was built or run. All run times, pick costs, memory and tree sizes are estimates from stored records or from the struct sizes.
- The per-query cost of the pick (without the batched fit) was not measured. 0.089 ms per view includes the fit.
- Hit-ray cost per mesh assumes misses cost one box test in each tree. A ray that hits the root box but no triangle was counted as a hit.
- Shadow-ray gain has no stored data. The 3 to 5 % and 2 to 3 % figures are estimates from camera rays.
- The scene's meshes (92k to 500k triangles) are not measured; only crytek_sponza (262k) is in that size range, and its gain is the largest recorded (15.5 % versus SAH, composite).
- Top-level cost of 4, 8 or 16 box tests per ray is an assumption, not a measured bvh top.
- The per-mesh default SAH config (B, assumed) was not printed in `entrants.json`.
- The 32 x 32 hit counts were scaled by 4 to 64 x 64 (hits scale with pixel area). Not checked by a 64 x 64 count.
- The 81 time figures are indicative (the README says so; few meshes per scene type).
- The machine's RAM and free disk were not checked.
- The sun-direction dependence (section 2) uses the oracle gain, not the kNN pick, from 9 meshes.
