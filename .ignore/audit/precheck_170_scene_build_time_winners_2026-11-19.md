precheck_170: ADDS LITTLE (recommend a short written note instead)

# Pre-check 170: build-time winners 75, 81, 157 on the real scene

Date: 2026-11-19. Read-only. No tool, flow, benchmark or training was run. No git command that changes anything.
Sources: the frozen folders `winning_ideas/75_root_split_bvh_index/`, `winning_ideas/81_root_bvh_time_wider/`,
`winning_ideas/157_grid_classifier_offset_bins/` (READMEs, GRADUATION.md, configs, scripts, tool sources), the stored
outputs `playground/_output/75_root_split_bvh_index/full/`, `playground/_output/166_real_scene_harness/scene_build/`,
the owner's answers in `.ignore/implementation/plan_real_scene_test.md`, and `include/nosp/spatial/CountedTree.hpp`.
Percentages are % of the counted cost unless the text says time. "Less" means the winner's cost is that much lower.

## Short answer

- The three winners each change one thing: where the root split of one mesh's tree goes. Each was scored on single
  meshes, on fixed camera views, as a counted cost. None was scored on many objects.
- 75 and 81 are one rule. 81 only times 75's rule. Their gain over the default SAH tree is about 4.8 % less on average
  (1.5 % to 15.5 % per mesh). Against plain bvh-index it is 0.2 % to 7.2 % less.
- Objects are independent in a count, so the per-mesh gain does carry over. But the scene's cameras mostly see the
  objects from far away, where 75's gain is smallest. Weighted by the scene's view distances, the expected gain is
  about 0.5 % to 2.4 % less (depends on which radius defines the shells, see section 4).
- 157 is trained on the bunny only. It cannot be placed on the scene's nine meshes without new training per mesh.
- The cheapest honest option for 75 is one counted run of about one hour. 157 should stay out of the scene.
- Counted cost is not frame time. Nothing here changes a frame-time verdict.

## 1. What each winner decides, scored on, and its recorded gain

| | 75 root split (bvh-index) | 81 timing sweep | 157 grid classifier |
|---|---|---|---|
| Decides | The ROOT split only: one of 153 axis planes per view. Its two sides get plain bvh-index subtrees (bucket 4, 16 bins), joined under a new root. Sub-trees are not changed. | Same rule as 75 (picks recomputed from 75's cost matrices). Adds no new rule. | The ROOT split plane per view: a normal (21 icosphere normals) and an offset bin (25 grid offsets). Plane goes to the rebuild of the bunny's tree. |
| Per view or once | Per view (camera pose). One pick per view, by a kNN lookup (idea 76's `knn_core`) on the joined-tree costs. A rejected plane costs plain bvh-index. | Per view, as 75. | Per view, one network decision per rebuild. |
| Key or input | Unit direction of the camera from the mesh centre, plus log radius, plus shell. | 75's key. | 30 view features from the camera pose, built with the bunny's geometry descriptors (idea 16's encoder). |
| Scored on | Counted composite per view: Ct x box tests + Ci x triangle tests, summed over 64 x 64 rays (Ct 1.0, Ci 1.2; jitter 0). | Traversal time, idea 80's timer. Time, not counted. | nosp_pred_eval's rebuild and ray trace (its own cost units, SAH units). Composite not re-read here. |
| Meshes and views | 9 meshes of idea 72 (192 to 262,000 triangles). 1,440 poses per mesh; 1,224 train rows; 216 held-out cap views. | 26 meshes of idea 75 and 78 (not the scene's meshes). | The bunny only (one mesh). 600 held-out views. Trained on the GPU, decided on the CPU (AVX2, 1.5 us mean, 2.0 us p99). |
| Recorded gain (cap views) | Vs default SAH: 1.5 % to 5.6 % less on 8 meshes; crytek_sponza 15.5 % less. Vs plain bvh-index: 0.2 % to 7.2 % less. Per shell (9-mesh mean, vs SAH): shell 0.4 R 5.2 % less, 0.6 R 4.7 %, 1 R 4.7 %, 2 R 3.2 %, 4 R 1.6 %, 8 R 0.5 %. | Time vs SAH by scene type (median): architecture 16 % less, clutter 14 %, interior 7 %, organic 5 %, thin 3 %, low-poly 2 %. Vs plain bvh-index: median 1 % to 5.5 % less by type (single picks range from 0.15 % more to 11.5 % less). Indicative only. | 0.9 % less than AA-SAH (ratio 0.9910, 95 % upper 0.9934); 3.9 % less than PCA. Gain is small and is a counted cost, one mesh. |
| Gate status | 75 PASS 9/9 (counted); 81 PASS 26/26 (time). 157 PASS 3/3 seeds (bunny only). | | |

Notes:
- 75's kNN lookup is not timed or counted in its own record. Its per-pick cost is unknown here.
- 75's recorded rejected planes: 0 % (high_depth_complexity) to 48 % (curved_torus) of picks had no tree.
- 157's 1.5 us per decision is for the bunny. Its rebuild (the tree it drives) is not in that number.

## 2. What "on the scene" can mean, and the cost of each option

(a) Two-level tree. One tree per mesh, built once in object frame with the winner's rule (75's 153 joined trees per
mesh), plus a top tree over the instance boxes (default rule). Rays from the scene's camera paths, converted to each
object's frame.
- Counts: box tests per ray at mesh level, winner's rule against default SAH. Top-level box tests reported separately.
- New code: the object-frame pose conversion (small); the instance loop (ray transform, visiting only instances whose
  box is hit, and the adaptor so a top leaf points to an instance, not a triangle) (moderate); the glue to build the top
  tree over instance boxes. `BuildCountedBvhIndex` reads only the boxes, so it can take instance boxes (existing code).
- Memory: a 153-tree set per mesh is about 24 to 44 bytes per triangle (40-byte node, 4-byte primitive id). Estimate
  per mesh set: 0.35 to 0.65 GB for T100k, 0.9 to 1.7 GB for T250k, 1.8 to 3.4 GB for T500k. Process one mesh at a
  time so only one set is in memory. Estimate only.
- Run time: about 10 to 40 minutes of counting for all three sizes (estimate).

(b) Winner's rule only on the top-level split over the 10, 40 or 160 instance boxes.
- Counts: box tests per ray over the top tree, winner's rule against default.
- New code: a plane classifier over boxes. 75's `ClassifyTriangles` works on triangles, not boxes. Moderate.
- Expected effect: small. The flat cull of 160 boxes costs about 0.9 us of about 594 us per frame (plan_real_scene_test
  section 8). A top-level tree over 10 to 160 boxes has few levels, so the room is small. This is a guess from that
  number, not measured.
- Run time: seconds.

(c) One flat tree over all triangles of the scene (2.3 M, 9.2 M or 38.1 M).
- Existing tool: yes in principle. `nosp_x75_root_bvh --mesh OBJ --poses CSV` takes one OBJ and world-space poses, so
  no transform is needed. A merged OBJ is new work (a short script).
- Limits: 75's flow stops below 5 GB free disk and skips a mesh whose projected time is over 7,200 s. Both limits would
  need new values for this scale.
- Memory: per tree about 60 bytes per triangle for boxes and triangles plus the tree. Estimate: about 0.2 GB at S10,
  about 0.7 GB at S40, about 3 to 5 GB at S160. This machine's RAM was not checked.
- Time: 75's stored measure stage took 6 to 17 s per mesh (1,440 views, 153 joined builds) for meshes of 192 to 262,000
  triangles. A linear extrapolation gives minutes at S10 and about an hour at S160. One size point, so very rough.
- It is a flat tree. It does not match how the scene is built (instances). Reference only.

Which options the winners' tools support as they are: 75's tool runs one mesh per call, so it supports (c) directly and
nothing else. (a) and (b) need new code. No winner is re-run here. A copy in a new folder is what would run, with its own build.

## 3. Do the per-view picks transfer to objects?

- 75 and 81: yes, in principle. The pick depends on the camera direction and radius relative to the mesh. If each
  object's tree is in object frame, the instance's camera converts to object frame the same way 168's tables do
  (`eye_obj = Rot(-theta) (eye - t)`). The kNN can then run per instance on `eye_obj`.
- The fit data must not be the scene paths. Tuning on the test paths would break the rule (tune on views that are not
  the held-out views). The fit set needs new poses per scene mesh, made the way 72 made its scatter poses.
- Cost per frame if the pick is made for every visible instance: estimate from the stored paths, 4.5 visible
  object-frames per frame at S10, 16.4 at S40, 46.5 at S160 (see section 4). The kNN cost per query is not measured;
  it is a few microseconds at 1,224 rows if done naively (estimate). Changing the pick means changing the tree in use,
  so the picks should be cached per instance, as 149 does.
- 157: no, not in the scene as it is. Its network is trained on the bunny's views and features, and the bunny is not in
  the scene's nine meshes (the scene uses idea 95's T100k, T250k and T500k). A scene use needs a dataset of 525
  candidate rebuilds per view per mesh, then training, then a check. Nothing of that exists for the scene meshes.
- 157's decision cost if it were made for every visible object-frame: about 7 us per frame at S10, about 25 us at S40,
  about 70 us at S160 (1.5 us each, bunny, estimate). That is small, but the rebuild each new plane triggers is not in
  that number and is the real cost. Not measured.

## 4. Where the scene's cameras sit in the shells (stored data, read-only)

75's gain depends on the shell (distance from the mesh, in units of its radius). The scene's cameras were checked
against the object spheres in the stored paths (every 10th frame of the nine paths per size, cone test of 22.5
degrees). This was computed inline from the stored files, with no tool run.

Shares of visible pairs, pool unit radius: 1 R / 2 R / 4 R / 8 R or farther.
Shares, sphere radius: 4 R / 8 R or farther (the rest is 2 R or nearer, under 2 %).

| size | visible object-frames per frame | shares, pool unit radius | shares, sphere radius | 75's weighted gain (pool unit radius) | 75's weighted gain (sphere radius) |
|---|---:|---|---|---:|---:|
| S10 | 4.5 | 13 / 33 / 37 / 17 % | 18 / 80 % | about 2.4 % less | about 0.8 % less |
| S40 | 16.4 | 2 / 13 / 28 / 57 % | 4 / 96 % | about 1.3 % less | about 0.6 % less |
| S160 | 46.5 | 1 / 5 / 15 / 79 % | 2 / 98 % | about 0.9 % less | about 0.5 % less |

Reading the table: most visible pairs fall at 4 R and 8 R or farther, where 75's gain is 1.6 % and 0.5 %. The radius that defines the shells in idea 72 and idea 96 was not checked. The pool's `unit_radius`
gives the wider spread; the sphere radius gives the far-only picture. The honest range is about 0.5 % to 2.4 % less.
This is a counted estimate of a mix, not a measured scene result.

## 5. Recommended design (short; detail in the plan file)

- Scope: 75's rule only, on the nine scene meshes (idea 95's T100k, T250k, T500k), with the scene's camera paths in
  object frame. Option (a), plus (b) if cheap. Option (c) only as reference, at S10 and S40.
- 157 out of the scene. Its bunny number can be quoted as a note.
- Counted only. No timer, no gate. Metrics: box tests, triangle tests, node visits, leaf tests, composite; per ray and
  per frame.
- Full detail: `.ignore/implementation/plan_scene_build_time_winners.md`.

## 6. Owner decisions (summary; see the plan's section 10)

1. Verdict: a short note now, or the counted run of 75 (about one hour). Recommendation: the note. This departs from
   the owner's answer 2 ("one short measurement"), so the owner should confirm.
2. Which radius defines the shells. Recommendation: check the definition in 72's pose generator first (read-only);
   until then use the pool's `unit_radius`.
3. 157: drop from the scene, keep the bunny number as a note. Recommendation: yes.
4. Option (c) at S160: skip. Recommendation: yes.
5. Frames: every 10th frame (60 per path). Counts are deterministic, so the sample only sets the path spread.

## Not verified

- No tool was built or run. All run times and memory figures are estimates from stored timings and the struct sizes.
- The shell radius definition in idea 72 and idea 96 was not read.
- The kNN lookup cost and the 157 rebuild cost were not measured.
- The composite cost definition of `nosp_pred_eval` (157) was not read line by line.
- The visible-pair counts use a cone approximation (22.5 degrees, no near or far plane), every 10th frame.
- The T250k and T500k triangle counts were taken from the scene's pool entries, not re-counted.
- This machine's RAM and free disk were not checked.
- 81's timing figures are the recorded ones, not re-checked. They are indicative only.
- 75's per-mesh timings (6 to 17 s) come from one run on the 72 meshes; they are not a scaling law.
