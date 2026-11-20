# Plan: the root-split tree winners on the scene's sun shadow rays (idea 176, not built)

Date: 2026-11-20. Status: PROPOSED. Not built, not run, no gate declared. Source of every number: the pre-check
`.ignore/audit/precheck_176_ray_scene_tree_winners_2026-11-20.md` (read it first; sections are cited below as PC section N).

## What it is

Idea 176 asks one question: does the winners' tree rule (75's per-view root split of bvh-index, counted by 75, timed by 81)
lower the cost of a scene's rays? The pre-check killed the visibility-ray version (PC section 4: the per-view pick costs
about as much as a frame's traversal, and the gain is 0.7 % to 2.1 % against plain bvh-index). This plan is the one route
left open: SUN SHADOW RAYS with a FIXED sun, where the pick is made once per object and sun, not per frame.

Scope:
- Workload: shadow rays from the visible surfaces of the scene's objects toward a fixed sun. Suns: idea 169's three
  (azimuth, elevation in degrees): 222.3910,51.3306 (seed 1337); 169.2327,59.1306 (seed 2024); 116.5798,36.0340 (seed 7).
- Scenes: idea 166's S10, S40, S160 layouts (10, 40, 160 instances of nine pool meshes, idea 95's T100k_1..T500k_3).
- Tree per mesh: 75's rule (153 root planes, bvh-index sides, bucket 4, 16 bins, Ct 1.0, Ci 1.2), built in object frame.
- Top tree over the instance boxes: bvh-index, default rule, the same in every arm.
- Per object: the root plane is picked by 75's kNN (idea 76's `knn_core`) with the object-frame sun direction as the key,
  fitted on the mesh's stored views (see below). One pick per object and sun, stored, as idea 169 stores its rows.

Not in scope: visibility rays (rejected, PC section 4); winner 157 (one mesh, needs training per mesh, PC section 3);
any change to winners 75, 81, 169, 166 or 76.

## Gate (PROPOSED, the owner confirms; not declared)

Counted only in the first step. Every cost inside the count: the top tree, the per-object sun pick (stored, so 0 per frame),
the mesh trees, and the triangle tests.

- For each scene size S10, S40, S160, and the worst of the three suns (seeds 1337, 2024, 7):
  - pooled counted cost of the shadow rays with the picked tree plus the top tree, divided by the same with default SAH
    plus the same top tree: below 1, and the upper end of the 95 % bootstrap CI over whole objects: below 1;
  - the same ratio against plain bvh-index plus the same top tree: below 1, CI upper below 1;
  - the same ratio against the best panel member per mesh (from 75's gate table) plus the same top tree: below 1.
- Holes (wrongly hidden parts) reported only, never a criterion.
- A later timed step (only if the counted gate passes) uses the owner's standard form: traversal time of the sun workload
  below the default tree, the upper end of the CI below 1, the A/A control within the 81 limits (half-width at most 0.5 %,
  ratio within 0.25 % of 1), one thread, a quiet machine.

Why the strongest baseline is in the gate: PC section 1 shows the 75 rule is worse than the best panel member on 4 of 9
meshes (crytek_sponza 1.67 times). A gate against SAH alone would pass what the owner's standard rejects.

## Baselines

- Default SAH tree (config B: bucket 4, depth 48, bins 16; check the config line of the panel's default-sah entry, not
  printed in `entrants.json`).
- Plain bvh-index (config B).
- Best panel member per mesh (from 75's `gate_summary.md`: tinybvh, uniform-grid or bvh-index by mesh).
- Top tree: the same bvh-index over instance boxes in every arm.

## What is counted and timed

- Counted (step 1): box tests, triangle tests, node visits, leaf tests, and composite (Ct x box + Ci x tri) per ray and
  per frame, per arm, per size, per sun. Plus the top tree's box tests separately.
- The sun pick is counted as a cost of 0 per frame (stored per object) and reported as a build cost (the kNN fit and
  lookup, counted once per object and sun).
- Timed (step 2, later, optional): traversal time of the sun workload, one thread, prebuilt trees, builds outside the timer.

## Pre-check of the four failure sources

1. The model fits the data? Yes, the 75 rule is a counted fact per view (PC section 1). Its fit does not need a network.
2. Data dense and good enough? The stored views exist for all nine scene meshes: `playground/_cache/datasets/T*_v240_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` (1440 views each, the same generator as idea 72; the scene's test paths are NOT used for the fit). Fit on those views, tune on the cap views of 75's split, freeze before the verdict (PC section 5).
3. Inference format fast? The lookup is a nearest-view query on the CPU, once per object and sun. The 81 batched cost was 0.089 ms per view (fit included). Per frame: zero, because the pick is stored. No network.
4. No CPU inference for GPU work? The traversal is CPU work and the scene workload is counted on the CPU. The pick is stored, so no read-back is in any frame. No GPU use. If a later timed step runs on the GPU instead, the shadow traversal would move to a compute shader and the pick would be a GPU buffer (copy the pattern of `playground/123_occlusion_gpu_driven_culling/cpp/src/`); that is a new decision, not part of this plan.

## Room to win (PC section 4, estimates)

- Shadow rays: about 4 % to 5 % against default SAH, and about 2 % to 3 % against plain bvh-index, if the camera-ray gain carries over and the mesh tree carries 75 % to 95 % of the work (estimates, no sun rays were ever counted).
- Against the best panel member: the 75 rule loses on 4 of 9 meshes (PC section 1). The gate result is unknown until counted.
- Verdict for this route: CANNOT TELL. The measurement that settles it is step 1 below.

## Steps

1. Count only (no timer). Build the nine per-mesh sets (one mesh at a time). Pick once per object and sun by kNN. Count the sun shadow rays of S10, S40, S160 (every 10th frame of the nine paths is enough; counts are deterministic, the sample only sets the spread), per arm, per sun. Report the gate.
2. If step 1 passes the counted gate: plan step 2 (timed, quiet machine, owner confirms the timing settings).
3. If step 1 fails: REST, and the note goes to the owner.

## Code

- New folder `playground/176_scene_ray_tree_winners/`: `cpp/` (copy of 75's `nosp_x75_root_bvh.cpp` with the plane classifier, the join and the counted trace; new: the top tree over instance boxes, the rigid object-frame transform in double precision, the per-instance mesh traversal with the top leaf mapped to an instance), `scripts/run_flow.py` on the shared pipeline, `configs/` (pins with `.ignore/context/tools/pin_config.py`), `tests/`, `run_all.bat`, README card (says where and when a network runs: nowhere).
- Estimate: 400 to 600 new C++ lines, a flow of about 300 lines, tests.
- Do not edit winners 75, 81, 169, 166, 76 or the engine. Copy and pin by sha256.

## Self-checks (before any count is trusted)

1. Reproduce 75's recorded counts on one of its meshes (for example bunny) with the same stored poses: 0 difference against `playground/_output/75_root_split_bvh_index/full/02_measure/<mesh>/x75_costs.bin`.
2. Mixed-mesh check: a two-mesh scene; each instance's counts equal the single-mesh counts in object frame: 0 difference.
3. Same triangles with either tree: 0 differing closest hits (`t` and primitive) on sampled rays, as 75's self-check does.
4. Top tree visits the same instances as a brute-force box test: 0 differing.
5. Rigid transform round trip: ray directions equal within 1e-12.

## Costs

- Counting: 75 counted 154 trees on crytek (262k triangles) in 15.2 s with 16 threads (one run). Scene meshes are 92k to 500k triangles: estimate 10 to 60 s per mesh. Whole step 1 is minutes per size (estimate).
- Memory: up to about 0.5 GB for one 500k-triangle mesh set (estimate; 81's largest usable set was 280 MB). One mesh at a time. The machine's RAM was not checked.
- Developer time: the code above. Not estimated in hours here.

## Open points for the owner (each with a recommendation)

1. Run step 1 (count only) or stop. Recommendation: run it. It is cheap and it is the only route the pick cost does not kill.
2. Top tree for all arms: bvh over instance boxes, default rule. Recommendation: yes. It changes the visibility numbers by about 1.5 points, so it must be fixed first.
3. Strongest baseline: best panel member per mesh plus plain bvh-index. Recommendation: yes, both.
4. Shell unit for any distance-based reading: R_auto from `OrbitRig`. Recommendation: yes (as 75 and 170).
5. Winner 157 out of the scene. Recommendation: yes.

## Not verified

- No tool was built or run. All numbers are estimates from stored records and struct sizes.
- The sun workload has no stored data. Its gain is an extrapolation from camera rays.
- The per-query pick cost without the batched fit was not measured.
- The scene meshes are not measured; only crytek_sponza (262k) is in that size range.
- The default SAH config line in `entrants.json` was not printed; config B is assumed.
- The top tree's cost (4, 8 or 16 box tests per ray) is an assumption.
- RAM and free disk were not checked.

## Status (2026-11-20): step 1 counted, verdict REST

- Built as `playground/176_ray_scene_shadow_count/` (the brief's folder name). Owner decision: count only, no timing, no gate.
- Reproduction: idea 75's rule on its bunny views is byte-identical to its recorded costs, plain and planes files. Default SAH (config B: bucket 4, depth 48, bins 16) matches idea 72's default-sah column exactly.
- Counted result against the strongest baseline (best panel member per mesh): -0.25 % (bootstrap 95 % -0.30 to -0.19). Against bvh-index +0.49 %, against default SAH +4.57 %.
- Decision line: under 2 %: rest.
- Self-checks passed: arms agree on every ray, top tree equals brute force, mixed-mesh swap changes 3945 of 60000 rays, rigid round trip 7e-15.
- Deviations: fit views generated here (not idea 72's stored sets); rule's k and lam tuned on a direction-parity split; rule75 trees are per object (per instance), as the plan says.
- Not verified: no timing; one layout per size; bootstrap covers ray sampling only.

## Status note 2026-11-20: rule-9 fix (seeded draws)

- The three `np.random.default_rng` uses (bootstrap in `count_math.py`, panel sample and shadow-ray sample in `run_count.py`) now use `scripts/hash_draws.py`: SHA-256 keys plus a vectorised SplitMix64 counter stream. Same seed numbers, new draws, so numbers differ from the first run.
- Re-run of the whole count: reproduce check still byte-identical to idea 75 and idea 72. Self-checks: arms differ on 0 occlusions; top tree equals brute force on 0 rays; mixed-mesh swap changes 3961 of 60000 rays (S10 sun 1).
- Pooled gain, new draws (bootstrap 95 %): against default SAH +4.61 % (4.53 to 4.69); against plain bvh-index +0.45 % (0.41 to 0.48); against best fixed tree -0.23 % (-0.29 to -0.17). Old run: +4.57, +0.49, -0.25.
- Decision line unchanged: under 2 %: rest. The rule loses to the best fixed tree in 8 of 9 cases (wins only S10 sun 3, +0.11 %).
- `tests/lint/test_playground_rule9.py`: 1 passed. Idea 176 pytest: 5 passed.
