# Plan: a real scene test (many objects) for the winners

Date: 2026-11-19. Status: PROPOSED. The main session builds from this plan. Nothing here is built, run or declared yet.
Pre-check numbers: `.ignore/audit/precheck_real_scene_test_2026-11-19.md`.
Plain English. Percentages are % of the frame. "Winner" means a frozen idea in `winning_ideas/`.

## 0. What the owner chose (binding, 2026-11-19)

1. A real scene test. Every winner so far was measured on one object. Now: many objects at different distances.
   The winners are frozen. Each one is measured as a NEW variant (own folder). Its tool is called by pinned
   sha256, or copied into a new folder with one option added, and the copy says so.
2. Three scene sizes: about 1, 4 and 16 million triangles.
3. Copies are instances. A per-mesh table or network is built once and reused for every copy.
4. The gate's camera is a walk-through mix (section 2). Slow-only and fast-only paths are reported beside it.
5. Baseline: frustum plus occlusion per object (each object's box against the view and against a depth pyramid,
   then draw), beside "draw everything".
6. Order of winners: visibility caches (149 V3, 160 V2, 165), stored tables (145, 147), shadow tables (146, 162),
   then the older build-time winners (09, 14, 47, 56, 59, 61, 62, 75, 81, 157).
7. Standard gate (section 6). A full run at most 3 hours.

## 1. The scene

### 1.1 Object pool and sizes (decided here; one owner option in section 9)

- The pool is the three T100k meshes of idea 95: `T100k_1` (92,507 triangles), `T100k_2` (120,414), `T100k_3` (86,431).
  They are read from `playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/` and checked by sha256 from
  its `manifest.json`. Mean 99.8k triangles.
- Why this pool: 10, 40 and 160 objects give 1.0, 4.0 and 16.0 million triangles. That is what the owner asked for.
  The other six meshes (about 241k on average) would give about 4, 17 and 66 objects. See section 9.

| scene | objects | triangles (about) | geometries (instances per mesh) |
|---|---:|---:|---|
| S1 | 10 | 1.0 M | 3 geometries, about 3 or 4 copies each |
| S4 | 40 | 4.0 M | 3 geometries, about 13 copies each |
| S16 | 160 | 16.0 M | 3 geometries, about 53 copies each |

### 1.2 Layout rule (seeded, fixed)

- Seed for the layout: 20261119 (one layout per size; the same for every variant).
- Radius R of a pool mesh: the radius of its bounding sphere about its rig centre (the rig centre that 149 uses).
- Grid: S1 is 2 x 5, S4 is 4 x 10, S16 is 8 x 20. Cell side = 2.6 R.
- Each object sits at its cell centre plus a seeded jitter of at most 0.25 cell in x and z. Its height is fixed so that
  its lowest point is on the ground plane y = 0.
- Yaw: a seeded angle in [0, 2 pi). No scaling, so the triangle counts and the table frames stay valid.
- Type: a seeded assignment of the 3 geometries, balanced to within one copy.
- No overlap: the rotated bounding boxes of any two objects are at least 0.1 R apart (the same gap as idea 95's merge).
  A candidate that fails is re-drawn with the next seed value (the rule is fixed; the seed sequence is recorded).
- The layout is written once to a JSON file (object id, geometry, yaw, translation) with its sha256. It lives in the
  harness folder's run output (`playground/_output/166_real_scene_harness/<run>/01_scene/`). Every variant reads
  the same file by sha256. It is never regenerated inside a run.
- Distances: the camera walks inside the grid, so objects are seen from about 1 R to about 60 R. This is the
  "different distances" part of the owner's request.

### 1.3 How the instances are drawn

- One vertex buffer per geometry (3 buffers), loaded once. The same index buffer for every copy of that geometry.
- One storage buffer `Transforms[instance]` (yaw and translation, 16 floats per instance).
- Per frame, the cull (a compute pass, one thread per instance) writes one indirect command per kept instance:
  `DrawElementsIndirectCommand` with `baseInstance` = the instance index. The vertex shader reads
  `Transforms[gl_BaseInstance]`. One `glMultiDrawElementsIndirect` per geometry, the count taken from an atomic
  counter. No CPU read-back in the timed path.
- Per-part culls inside an instance (149's per-part pass) are not part of the baselines. Each variant adds its own
  part list per instance (section 5).

### 1.4 Where the scene files live

- Harness folder: `playground/166_real_scene_harness/` (folder card, configs, cpp, scripts, tests).
- Layout and camera paths: written by the harness into the run output, pinned by sha256 in `configs/`.
- Mesh files are not copied. They are read from idea 95's output by their sha256 pins.

## 2. The camera paths

All paths use the same scene (S1, S4 or S16) and the same layout. Each path is 600 frames. Each path is walked twice:
a cold pass (fresh caches) and a warm pass (the same path again), as in idea 149.

### 2.1 The walk-through mix (the gate's path set: 4 paths)

- The path is a list of segments of 100 frames each. The segment kinds are drawn with a seed, in this proportion:
  - **slow** (40 % of frames): a turn about a centre at 0.25 degrees per frame, and a move of 0.01 R per frame.
  - **turn** (40 % of frames): an orbit about a centre at 1 degree per frame (camera view turns and the eye moves on a circle,
    looking at the centre). This is the same kind of motion as idea 149 and 163, so their hit rates apply.
  - **jump run** (20 % of frames): every 16 frames the camera is teleported to a seeded free position (at least 2 R from
    every object surface), facing a seeded direction. Between jumps it moves slowly as in "slow".
- Height of the eye: 1.0 R above the ground plane. Pitch: 0.
- Expected network runs per visible object per frame for this mix: about 0.23 (pre-check section 3).
- Four mix paths, seeds 1, 2, 3 and 4 for the path generator (the seed numbers are recorded).

### 2.2 Slow-only and fast-only (reported beside the mix, not gated)

- Slow-only: 2 paths, the orbit at 0.125 degrees per frame, no jumps (the speed of idea 163's slow setting).
- Fast-only: 2 paths, the orbit at 1 degree per frame, a jump every 16 frames.

### 2.3 In-place turn (reported beside, not gated)

- 1 path: the eye stays put and the view turns in place at 1 degree per frame. This tests whether a cache key uses the
  view direction (pre-check risk 1). Reported only.

### 2.4 Count

- 4 mix paths + 2 slow + 2 fast + 1 in-place = 9 paths, each 600 frames, cold and warm passes.
- Frames per arm per seed and size: 9 x 600 x 2 = 10,800 frames. Repeated for rounds (section 6.3).

## 3. The shared scene harness (idea 166, one new folder)

Name: `166_real_scene_harness`. Card title: "Real scene harness: many instances, one camera walk, the three per-object baselines".
Family: the harness. Root: yes (a new question: many objects at once). Its one-line catalog text names no earlier idea as a
parent. It reads idea 95's meshes and idea 149's tool as builds-on links only. Ideas 167 to 170 are its variants.
The main session sets the parent wording (PLAYGROUND_RULES section 12).

What the harness does:

- Loads the three pool meshes (sha256 checked), builds the instance buffers, writes or reads the layout (section 1).
- Builds the camera paths (section 2) from a seed and writes them to the run output.
- Runs an ARM INTERFACE (below) for each arm in shuffled rounds (A/A protocol of 149 and 163).
- Times each frame with the GPU timer query plus the host clock, and adds the host decision time of the arm.
- Writes `reported_arms.json` (through `tools/runq/reported_arms.py`) and `breakdown.json` (through `tools/runq/breakdown.py`).
- Writes the scores: per path, per pass, per arm, the frame time, the drawn share, the holes (reported only).

The baseline arms (in the harness itself, no variant code):

| arm | what it does |
|---|---|
| `draw_all` | every instance drawn, one multi-draw per geometry, no decision |
| `obj_frustum` | per-object frustum test (box against the 6 planes), kept instances drawn whole |
| `obj_frustum_pyr` | per-object frustum test, then a per-object occlusion test against the depth pyramid of the previous frame (the strong baseline); kept instances drawn whole |
| `aa` | a copy of `obj_frustum_pyr` run as a second upload (the A/A control) |

The strongest baseline for the gate is `obj_frustum_pyr`. The pyramid is built from the previous frame's depth, as in
idea 149's live cull, but per object (one box per instance, not per part).

The arm interface (the way a variant plugs in):

- A variant provides one function `decide(frame, instanceList, camera) -> keptPartsPerInstance` on the GPU, plus its
  own buffers. The harness calls it after the per-object cull of the baseline (so the variant's work is always on top of
  the strongest baseline's kept list, see section 5).
- The variant's code is built into its own folder (`cpp/`), linked to the harness library built from 166. Each variant
  pins the harness library by sha256, and the 149-family tool by its pinned sha256 (the tool that holds the network
  kernel and the table code).

Self-checks (in 166's `tests/`, run by `python -m pytest` and the tool's `selfcheck`):

- The layout: no overlap, the same layout from the same seed, the transforms match the yaw and translation.
- The per-object cull keeps exactly the instances whose boxes meet the frustum (checked against a CPU reference on a sample).
- The draw of `draw_all` covers every triangle (count check).
- The A/A arm and the `obj_frustum_pyr` arm give the same drawn instance list.

## 4. The variant folders (one per winner group)

Ids are proposed. The main session confirms them in the catalog.

### 4.1 Idea 167: visibility caches in a scene (group 1)

Arms: 149 V3 (table; network on a miss), 160 V2 (onion, network when the camera leaves the zone), 165 (tuned onion,
4 anchors, 4-degree zone, `--anchors 4 --zone-deg 4`). Each arm is a copy of 149's tool with its options set.

- Reuses read-only: the trained networks and tables of 149 for the three pool meshes, per seed (1337, 2024, 7),
  from `playground/_output/149_gpu_resident_visibility/full/05_export/T100k_1..3`. 160 and 165 reuse the same files.
- Built per mesh: nothing new. The table or onion structure is per geometry: one copy per geometry, shared by all its
  instances (rule 3).
- Per-instance state: section 5.
- Where the network runs: GPU only, in the cull compute pass (149's kernel, unchanged), on a miss. Training: none needed
  (the 149 weights are reused). If a new seed is ever needed, training on the GPU through `_shared/gpu_train.py` only.
- Gate: section 6. Expected: 165 best, V3 wins at 4 M and 16 M only if misses are cheap, V2 expected to lose on the mix.

### 4.2 Idea 168: stored tables in a scene (group 2)

Arms: 145 (bucket table, any-view-keeps, merged ranges, no network), 147 (145 with normal bins).

- Reuses read-only: the 145 and 147 table files per pool mesh and seed (from their `full/` outputs, pinned).
- Per-instance: the camera is moved into the object frame (section 5), then the bucket is looked up. The lookup is a
  CPU or GPU lookup: 145 does it on the CPU (cost recorded), so the variant keeps the same device path (rule 14).
  A CPU lookup is counted in the frame. A GPU lookup is an option if the CPU lookup is above 1 % of a frame at S16.
- Where any network runs: none.

### 4.3 Idea 169: shadow tables in a scene (group 3)

Arms: 146 (light-pose table, frustum on a miss), 162 (the same table with the tuned frustum), against `obj_frustum_tuned`
(the per-object light frustum with the tuned test of 162).

- A directional light fixed in the world, 30 degrees field of view, as in 146 and 162. The light shells are 1.25 and 1.75 R.
- Frame = camera frame (baseline arms of 166) + shadow pass. The gate is on the whole frame.
- Per-object: each instance has a fixed light pose relative to its own frame (the light is fixed in the world), so the
  table key is fixed. Hit rate is then near 100 % after the first frame.
- If the light is moved with the camera in any path, that is a separate reported path (no gate). This changes the room a lot.
- Reuses read-only: the 146 and 162 tables per pool mesh and seed.

### 4.4 Idea 170: build-time structures in a scene (group 4)

Arms: the structure each winner (09, 14, 47, 56, 59, 61, 62, 75, 81, 157) builds, used for per-instance queries on the
160 instance boxes (a two-level BVH over instances, built once per layout). Baseline: the flat list of instance boxes
(the cull of 166).

- Measured: build time, and query time for a fixed ray set (for example 1 M rays over S16) and per-instance cull time.
- NOT a frame gate. Counted cost only. Reported apart. Section 8 explains why.

## 5. Per-instance state (camera in the object's frame)

Each instance `i` has a yaw `theta_i` and a translation `t_i` (section 1.2). The table, the onion and the light table are built
in the mesh's own frame, so for each instance:

- `eye_obj = Rot(-theta_i) * (eye - t_i)` and `fwd_obj = Rot(-theta_i) * fwd`. One 3 x 3 rotation per instance per frame.
  The cost is a few multiplies per instance, and it is inside the frame time.
- The zone key (149's zone key: view direction bucket; plus the distance shell for 165 with `--shells-per-octave`) is computed from
  `eye_obj` in the mesh's frame. The distance shell is needed because a camera 1 R away and one 50 R away see different parts
  (the table of 145 keys on direction only; this is a known limit that the scene shows).
- Cache state per instance: the onion ring of 165 (4 anchors) or 149's zone slot (64 slots), stored as one array indexed by
  `[instance][slot]` in one GPU buffer. Size: 160 x 64 x parts. Small.
- Upkeep (one decision per visible instance per frame): 0.12 to 0.19 us from 163's measurement. Counted.
- No CPU read-back: the cache keys, the hit flags and the network inputs stay on the GPU; the miss list is a GPU buffer.
- Batched misses: one dispatch per frame, one workgroup per miss instance, the weights in one GPU buffer. The dispatch count
  is recorded. The batched cost is the largest unknown (pre-check risk 2) and is measured in the quick run.

## 6. The standard gate (as it applies here; PROPOSED)

The owner's standard gate (PLAYGROUND_RULES section 16) applies. Stated for this test:

1. For each scene size (S1, S4, S16) and each variant group: the variant's WHOLE frame time (cull, decision, lookup, network,
   upkeep, hand-off, draw; for shadows also the shadow pass) is below the strongest baseline `obj_frustum_pyr` AND below
   `draw_all`.
2. Unit: the 4 mix paths, cold and warm passes pooled. Ratio = pooled variant time / pooled baseline time, per seed.
3. Worst of the 3 seeds (the three 149 weight seeds: 1337, 2024, 7).
4. Confidence: a bootstrap over the 4 mix paths, 10,000 resamples, seed 20261109. The upper end of the 95 % range must be below 1,
   against both baselines.
5. A/A control: `aa` run as a second upload. Its ratio to `obj_frustum_pyr` must be within 0.25 % of 1 with a half-width of at most 0.5 %.
   Else the run is INCOMPLETE, not a fail.
6. Same device path for variant and baseline (the GPU). Renderer must be the RTX 3080 (else INCOMPLETE).
7. Holes (instances or parts a variant did not draw that the full draw shows) are reported only. Never pass or fail.
8. Reported only, never gated: slow-only, fast-only, in-place turn, the batched and serial network cost, the drawn share, the
   network runs per frame, the decision time (p50, p95, p99), the hit rate.
9. Every cost of the method is inside the timed number. This includes the cull that the baseline also pays.

What each flow writes:
- `reported_arms.json`: the gated arm (the variant) and every other arm (baselines, sibling variants, `aa`), each with its cost against the
  gated arm and whether it is a real method (the baseline is not a method). The graduation checker reads it.
- `breakdown.json`: where the time went per arm: cull, decision, lookup, network, upkeep, draw, hand-off, host, device.
- `verdict.json` from the shared pipeline; `hardware_run.json` from the run queue (valid or INVALID).

Expected result of the gate (pre-check): the 165 variant passes at 4 M and 16 M in the model; at 1 M it is close to a tie.
V2 is expected to fail on the mix. V3 is expected to fail at 1 M, and to fail on fast-only at every size. These are the
results the main session must report, not hide.

## 7. Quick mode, time estimates, and the 16 M run

### 7.1 Quick mode (required before any full run)

- Smallest scene (S1, 10 objects, 1.0 M triangles), one seed (1337), one mix path, 3 rounds, the same frames per sample as the
  full run. Real timing, real GPU, same device path.
- Checks: wiring, every arm present, A/A steady (within the limits of section 6), the network really runs (count of network
  dispatches > 0 and the decision guard), the batched and serial network time, the hit rates, the time per stage, the estimate for the full run.
- Expected duration: about 3 to 5 minutes. No run longer than 3 minutes in one command (the harness runs in background
  and reports at the end).

### 7.2 Timing settings (decided here)

- Frames per sample: S1 = 128, S4 = 32, S16 = 8 (one timer query covers that many consecutive frames).
- Warm-up 5 samples; repeats 20 rounds at S1 and S4; 10 rounds at S16 (a shrink, see 7.4).
- Shuffled arm order per round (the 149 rule).

### 7.3 Time estimates (from the stored rates; to be replaced by the quick run's real rate)

Basis: frame times from the pre-check (draw everything: 0.14 ms at S1, 0.54 ms at S4, 2.2 ms at S16; baseline 0.05 / 0.16 / 0.59 ms).
Frames rendered per arm per seed per size = 9 paths x 600 x 2 passes x rounds.

| size | arms (per group, incl. draw_all, obj_frustum, obj_frustum_pyr, aa, variant arms) | rounds | frames rendered, all arms, 3 seeds | estimate per full run |
|---|---|---:|---:|---|
| S1 | 4 baseline + 2 to 3 variant | 20 | about 0.6 M | about 6 min |
| S4 | same | 20 | about 0.6 M | about 18 min |
| S16 | same | 10 | about 0.3 M | about 27 min |
| total for one variant group | | | | about 50 to 60 min, plus about 5 min for layout and paths |

- Idea 167 (3 arms, one tool build each): about 1 h per full run (all three sizes).
- Idea 168 (2 arms): about 45 min.
- Idea 169 (3 arms, light shell): about 50 min.
- Idea 170 (counted cost, no frame gate): about 10 min.
- Total for a quiet block of 167 + 168 + 169: about 2.5 to 3 h. Below the limit, with little margin.
  If the quick run shows a rate 1.3 times worse, the shrink rule of 7.4 applies first.
- These are estimates. Each full run gets its own estimate written into `queue.md` before it starts (rule of 2026-11-19).

### 7.4 How the 16 M scene is shrunk if it does not fit

No shrink is needed at the estimate. If the quick run's rate at S16 gives more than 60 min per variant group, the shrink is:
1. rounds at S16: 10 to 5 (the A/A check must still pass at 5 rounds, else the next step);
2. paths at S16: 9 to 5 (keep the 4 mix paths; drop the in-place turn and one slow and one fast path, and say so);
3. frames per sample at S16: 8 to 16 (fewer samples, but A/A must still hold).
The shrink is written in the result, loudly. Seeds are never cut (the worst of 3 seeds is the gate).

## 8. The build-time winners (group 4): can they reach a frame time?

Ideas 09, 14, 47, 56, 59, 61, 62, 75, 81, 157 choose how a structure is built (a split chooser, a BVH shape, a classifier for
a split). Their measured quantity is a counted cost: build time and query time, not a frame time.

In a scene they could only act on the per-instance queries. The baseline's cull over the 160 instance boxes costs about 0.9 us
(scalar, 5.4 ns per box) out of 594 us at S16. A perfect structure over that list saves at most about 0.2 % of the frame.
The fixed cost of the cull's compute passes (12 us) is not reduced by any structure choice.

Conclusion: they cannot be brought to a frame-time room of 2 % or more in a scene. Plan:

- Idea 170 measures them as a counted cost only: build time, nodes, and the time of a fixed set of instance queries and ray queries
  at S1, S4 and S16, against the flat list. Reported apart. Not gated on frame time.
- This goes to the owner (section 9), with the recommendation: report apart, do not gate, do not count as a scene win.

## 9. Questions for the owner (to the owner's inbox; the main session does not wait)

1. Pool: the three T100k meshes (10, 40, 160 objects; default in this plan) or all nine meshes (about 4, 17, 66 objects)?
   Recommendation: the default. The all-nine pool can be added later as a fourth scene set.
2. Build-time winners (group 4): report apart as a counted cost and never gate them on frame time? Recommendation: yes (section 8).
3. Variant 165 with the 4-degree zone: its drawn share is 5 points higher than V3's (an assumption). Confirm 165 as the
   tuned variant to run in the scene (the owner's own idea). Recommendation: yes.
4. Shadow group: keep the light fixed in the world (the gate) and report a moving light beside it? Recommendation: yes.

Nothing in this plan changes a winner. All variants are new folders. Winners are read and copied only.

## 10. Order of work, waves, what one worker can do, risks

### 10.1 Waves

- **Wave 1 (one worker):** idea 166, the harness: layout, instance buffers, camera paths, the three baseline arms, the A/A arm,
  the arm interface, the self-checks, `reported_arms.json` and `breakdown.json` writing. Build into `build-variants/x166/` only.
  Build time for the worker: about 4 to 6 hours. Main session: run its selfcheck and the quick run of the harness alone
  (baselines only, S1, one seed), before any variant starts.
- **Wave 2 (three workers in parallel, separate folders):** 167 (caches), 168 (tables), 169 (shadow tables). Each builds its
  arm code into its own `build-variants/x16x/`. Each worker: about 3 to 4 hours. No timing by workers.
  Main session: the quick run of each, one at a time, as each finishes.
- **Wave 3 (one quiet block, main session only):** full runs of 167, 168, 169 in sequence. No workers while a run is timing.
  Total about 2.5 to 3 hours.
- **Wave 4 (one worker, counted cost only):** 170. It can run in parallel with wave 2 because it is not timed for a frame.
  Its timing is counted cost, indicative only, and is re-run in a quiet block if it is reported.

### 10.2 What one worker does per wave

- A worker stays in one folder. It never edits 149, 160, 165, 145, 147, 146, 162, the winners, `playground/_shared/`, the engine, the catalog,
  the todo or the queue. It copies 149's source (read only) and adds its option in its own copy.
- It builds with its own `build_tool.bat` into its own `build-variants/` folder. It pins sha256 with `pin_config.py`.
- No git command that changes anything. No timed run. Its report is a claim; the main session re-runs the checks.

### 10.3 Risks

1. **Cache key uses the view direction.** Turns in place would miss on every frame (pre-check section 7). Mitigation: the mix uses
   orbits; the in-place path is reported beside it. If it loses, it is reported as a loss.
2. **Batched network cost.** One dispatch per frame versus one per object decides group 1's room at 4 M and 16 M. Measured in the quick run; both counts reported.
3. **Per-instance transform bug.** A wrong yaw gives wrong answers that look like speed. Mitigation: the harness self-check
   compares the object-frame camera with a CPU reference on a sample of instances.
4. **Shadow room depends on a fixed light.** If the light is camera-attached in the gate, the room is about 0. Mitigation: fixed light in the gate.
5. **Distance shells.** A table keyed on direction only misses more at close range. 165's shells are the fix; 145 and 147 are run as they are and the loss is reported.
6. **Timer noise.** Other programs (GitHub Desktop, OneDrive) make a hardware record INVALID. The run queue's rules apply.
   A quick run that shows noise stops the full run.
7. **Rounds and samples at S16.** Fewer samples per frame may make the A/A control fail. Then the shrink order of 7.4 applies, and the
   result says so.
8. **Layout overlap at S16.** Dense cells may overlap at the jitter limits. The layout check re-draws with the next seed; it is recorded.
9. **Budget.** Three workers at once plus one for 170 is four workers. Within the rule of 20 at once.

### 10.4 Catalog and todo text (for the main session to merge)

- 166 real_scene_harness: "Real scene harness: many instances (1, 4, 16 million triangles), one camera walk (mix, slow, fast, in-place), per-object frustum and pyramid baselines and an A/A control." Root (a new test set). Parents named in the variants.
- 167 scene_visibility_caches: "Idea 166's scene with the 149 table (V3), 160 onion (V2) and 165 tuned onion, one per instance, network on a miss." Parents: 149, 160, 165, 166.
- 168 scene_stored_tables: "Idea 166's scene with 145's bucket table and 147's normal bins, one per instance, no network." Parents: 145, 147, 166.
- 169 scene_shadow_tables: "Idea 166's scene with 146's and 162's light-pose tables, one per instance, fixed light in the gate." Parents: 146, 162, 166.
- 170 scene_build_structures: "Idea 166's scene with the structures of 09, 14, 47, 56, 59, 61, 62, 75, 81 and 157, counted cost only." Parents: 09, 14, 47, 56, 59, 61, 62, 75, 81, 157, 166.

The lineage graph (`doc/ideas/`) is rebuilt by the main session after the catalog entries are merged (PLAYGROUND_RULES section 12).

## Owner's answers to the plan's open questions (multiple choice, 2026-11-19 13:33; binding)

1. Mesh pool: ALL NINE meshes, with more copies: the scenes keep 10 / 40 / 160 objects and so hold about 2.5 / 10 / 40 million triangles. The large scene's run is shrunk to fit 3 hours (rounds first, then paths), and the result says so.
2. Build-time winners (09, 14, 47, 56, 59, 61, 62, 75, 81, 157): reported apart, no frame gate: one short measurement of their counted cost on the scene's objects; no frame-time variant.
3. Shadow tables (146, 162): the gate uses a light FIXED in the world; a slowly moving light is measured and reported beside it.
4. Caches: ALL THREE are built and measured (149's table with a network on a miss, 160's plain onion, 165's tuned onion with 4 anchors and a 4-degree zone), although the model expects 160's onion to lose.
5. Where this file says otherwise (a pool of the three small meshes; 1 / 4 / 16 million triangles), these answers win.
