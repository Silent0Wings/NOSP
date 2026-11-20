# Plan: idea 170, build-time winners (75, 81, 157) in the real scene, counted cost only

Date: 2026-11-19. Status: PROPOSED. Nothing here is built, run or declared.
Pre-check: `.ignore/audit/precheck_170_scene_build_time_winners_2026-11-19.md` (verdict: ADDS LITTLE, recommend a short
written note instead). This plan is the design if the owner still wants the counted run.
Plain English. Percentages are % of counted cost. Winners are frozen: read and copy only.

## 0. Scope (from the owner's answers, 2026-11-19)

- Group 4 of the real scene test. Reported apart, no frame gate, one short measurement of counted cost on the scene's
  objects (owner answer 2). No frame-time variant.
- Winners: 75 root split (per view, 153 planes), 81 (the same rule, timed; adds no new rule), 157 grid classifier
  (bunny only). The seven others of the owner's group 4 (09, 14, 47, 56, 59, 61, 62) are out of this idea's scope as narrowed.

## 1. Folder and files

New folder `playground/170_scene_build_time_winners/`:

```
README.md                    card: what is counted, where, the scope (no frame gate)
configs/scene_counts.json    sizes, paths, rays, seeds (one), pins (pin_config.py)
cpp/                         copy of 75's tool source + the instance and box additions (new code, see section 3)
cpp/build_tool.bat           builds nosp_x170_counts into build-variants/x170 (never the shared build/)
scripts/run_flow.py          stages: source, layout, fit_poses, mesh_trees, scene_counts, top_tree, score, report
scripts/root_core.py         copy of 75's pure rules (picks, pooled, arm report)
scripts/pose_convert.py      166 camera path -> object-frame pose CSV (new)
tests/                       unit tests for the conversion and the additive count (new)
run_all.bat                  integrity check, then the flow
```

Reused by path, pinned by sha256 (not copied): `playground/76_fair_knn_lookup/scripts/knn_core.py` (the kNN),
`playground/166_real_scene_harness/scene_build/` (layouts, camera paths; read only), `playground/_shared/` helpers.
Not used: idea 80's timer (no timing here), idea 81's flow (time only).

## 2. What is copied from which winner

| piece | from | how |
|---|---|---|
| counting kernel, joined tree, plain bvh-index, kNN pick | 75 `cpp/src/nosp_x75_root_bvh.cpp`, `scripts/root_core.py` | copied; the copy records the source sha256 |
| the 153 axis planes, the join, the bucket 4 and 16 bins | 75 (`ClassifyTriangles`, `JoinSubtrees`) | unchanged |
| kNN fit and pick | 76 `knn_core.py` | by path, pinned |
| camera paths, layouts | 166 `scene_build/` | by path, read only |
| counting constants Ct 1.0, Ci 1.2, 64 x 64 rays | 75 `configs/root.json` | copied values |

No winner's folder is edited. The copy's `--self-check` and the reproduction check (section 6) prove the copy counts
the same as the winner.

## 3. New code (the honest part)

1. Object-frame poses. For each instance: `eye_obj = Rot(-theta) (eye - t)`, `fwd_obj = Rot(-theta) fwd`, up `(0,1,0)`
   (levels the camera). Written as 75's pose CSV (`px..uz, fovy, azimuth, elevation, radius`).
2. Instance loop (for option (a)): a top tree over instance boxes (default rule); visit each instance whose box is hit;
   transform the ray; traverse that mesh's tree; count every visit. Without closest-hit pruning the count is an upper
   bound. Say so in the table. (The top tree's leaves hold instance ids, so the top traversal needs a small adaptor.)
3. Top-level plane classifier over boxes (option (b)). Same 153 planes as 75, but on boxes. New, small.
4. Flat merged OBJ (option (c), reference only): a short script that writes one OBJ in world space.

Everything else is 75's code, unchanged.

## 4. Scene, rays, metric

- Scenes: S10, S40, S160 from `scene_build/`. Pool: nine meshes of idea 95 (T100k_1..3, T250k_1..3, T500k_1..3), as
  the owner chose (plan_real_scene_test section 1.1, answer 1).
- Camera paths: the nine per size (mix x4, slow x2, fast x2, in place x1). Every 10th frame: 60 per path, 540 per size.
  Counts are deterministic; the sample only sets the spread across paths.
- Rays: 64 x 64 per frame, the 75 convention. Each object-frame is traced with the same grid. An object whose sphere is
  outside the 45-degree frustum is skipped and its skip is counted (the frustum is a separate baseline).
- Metric per object-frame and per frame: box tests, triangle tests, node visits, leaf tests, composite
  `Ct x box + Ci x tri` (Ct 1.0, Ci 1.2). Per ray: the same divided by 4096.
- Additivity: objects do not share a tree and the count has no occlusion. So the scene count is the sum over objects.
  Process one mesh at a time: its 153 trees are built, all its instances and frames are counted, then freed. Memory is
  bounded by the largest mesh (estimate 1.8 to 3.4 GB for T500k; check on the machine first).
- Fit poses: new scatter poses per scene mesh (72's scatter rule), 1,224 train rows and 216 held out per mesh. They are
  NOT the scene paths. The 166 paths are only the test set (tuning on them would break the rule).

## 5. Arms and comparisons

Per scene size, per set (mix, slow, fast, in place), per mesh:
- Default: the default SAH tree (75's baseline, counted by 75's code).
- Winner's rule, gated kNN pick per object-frame (75's gated arm).
- Reported, not gated: plain bvh-index, best static root, oracle over the 153 joined trees, rejected-pick share.
- (a) two levels: mesh level (default vs winner) and top level (default). Two rows.
- (b) top level only: default vs winner's plane on the instance boxes.
- (c) flat: default SAH vs winner's root on one flat tree, S10 and S40 only (reference).
- Shell share of visible object-frames (for section 4 of the pre-check), and the kNN's pick histogram.

## 6. Self-checks (run before any count)

1. Reproduction: the copied tool on 72's bunny poses reproduces `playground/_output/75_root_split_bvh_index/full/02_measure/bunny/x75_costs.bin`
   and `x75_plain.csv` with 0 difference (the 75 run is deterministic; 1,440 views x 153 planes). Same check on
   crytek_sponza (262,000 triangles). Any difference stops the flow.
2. Mixed-mesh check: a two-object scene (one T100k, one T250k) with each object's count equal to that mesh counted alone.
   This proves each object is traversed with its OWN mesh's tree (the tree ids map to the scene's mesh index).
3. Frustum check: objects skipped by the sphere test contribute 0 counts; the skipped count matches a reference count.
4. Pose check: the converted object-frame poses reproduce the eye and forward vectors of the 166 path to 1e-6.
5. Additivity check: for one size, the sum over objects equals the total of a run that counts objects in one loop.

## 7. Report tables

- Table 1: per size and set, composite per frame (default, winner, plain, oracle), ratio to default in %, and the spread
  over the nine paths (min to max).
- Table 2: box tests and triangle tests per ray, both arms.
- Table 3: (a) mesh level and top level, (b), (c) reference.
- Table 4: per mesh (nine rows): gain vs default and vs plain, rejected-pick share, kNN k/beta/lam.
- Table 5: shell shares of the scene and the pre-check's weighted estimate next to the measured count.
- A "not charged" block: kNN lookups per frame, cache upkeep, rebuilds when a pick changes, memory.
Headline in %, one plain sentence per table.

## 8. Estimate (before a run is queued; counting only, no timing)

| step | estimate | basis |
|---|---|---|
| build the copy (`build_tool.bat`) | 5 to 10 min | one tool build |
| self-checks (section 6) | 2 min | 75's stored measure times: 15 s crytek, 16 s bunny |
| fit poses, nine scene meshes | 5 to 15 min | not measured; generator cost unknown |
| 153-tree sets, nine meshes, 1,440 views | 3 to 10 min | 75's stored measure: 6 to 17 s per mesh at small scale; large meshes slower |
| scene counts S10, S40, S160 (540 frames, both arms) | 5 to 30 min | rays x visible object-frames: about 4.5 / 16 / 47 per frame |
| (a) top tree and (b) | under 1 min | 10 to 160 boxes |
| (c) reference at S10 and S40 | 5 to 40 min | one size point (75); very rough |
| total without (c) | about 25 to 60 min | |

If the quick run is more than 1.5 times slower than these estimates, the flow stops and says so; no shrink is
needed at these sizes. Memory: the largest mesh set (T500k) is the limit; not checked on this machine.

## 9. Deliberately left out

- Timing of any kind. 81 already timed 75's rule on other meshes; this idea is counts only.
- A frame gate, a declared gate, and the standard gate. No pass/fail.
- 157 in the scene. Its network is trained on the bunny's views and features. A scene use needs a dataset of 525 candidate
  rebuilds per view per mesh, training and a check. Reported as a note only (bunny).
- Closest-hit pruning across instances. The instance count is an upper bound.
- kNN and cache costs (counted separately as a number of queries; not timed).
- Holes. Not a criterion (rule: holes are reported only).
- The other eight build-time winners (09, 14, 47, 56, 59, 61, 62): out of scope.

## 10. Owner decisions (multiple choice; no answer = the recommendation)

1. Build at all? (a) short written note from the pre-check; (b) counted run of 75's rule only, about one hour.
   Recommendation: (a). It departs from owner answer 2 ("one short measurement"), so the owner must confirm.
2. Shell radius: the pool's `unit_radius` or the sphere radius? Recommendation: check the definition in 72's pose
   generator first (read only); until then `unit_radius`.
3. 157: drop from the scene, keep the bunny number as a note. Recommendation: drop.
4. Option (c) at S160: skip. Recommendation: skip; at S10 and S40 only if (b) is chosen.
5. Frames: every 10th frame. Recommendation: yes.

## 11. Risks

- The shell radius changes the expected gain between about 0.5 % and 2.4 % (pre-check section 4).
- Memory for T500k sets (estimate 1.8 to 3.4 GB per mesh) and for (c) at S160 (estimate 3 to 5 GB). Not checked.
- 75's flow stops below 5 GB free disk and skips meshes over 7,200 s projected: new limits are needed for (c).
- The pick changes the tree in use; a real scene would pay a rebuild per change. Not counted here. Cache per instance
  is the fix, as 149 does. Not designed here.
- Counted cost is not frame time. A counted gain of 1 % does not say anything about frame time.
