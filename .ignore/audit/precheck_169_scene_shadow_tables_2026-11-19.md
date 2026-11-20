precheck_169: ROOM

# Pre-check 169: shadow-caster tables (146 and 162) in the scene

Date: 2026-11-19. Read-only. No tool, flow, benchmark, build or training was run. Numbers come from the recorded files of
ideas 146 and 162 (gate summaries, room.json, table headers, estimate.json) and from reading their source. Percentages are
of the shadow pass. Sample for the recorded numbers: 9 meshes x 3 seeds x 128 held-out light poses per mesh (64 directions
on 2 distance shells).

## Short answer

- The tables have room. Inside one object, the table draws 35 % to 66 % less than the whole object, and 33 % to 46 % less
  than the tuned frustum test (records below). Expected in the scene: about 30 % to 45 % less shadow-pass time at 10, 40
  and 160 objects. Rough, not measured.
- The tables cannot be reused as they are for ONE world sun. They were labelled for one light pose per object (a 30 degree
  perspective from 1.0 to 2.0 radii away, aimed at that object). A single sun map is a different view. Relabelling is
  needed: about 21 minutes of GPU labels (not training). This is the main build risk, not the room.
- The table is the safe kind: it drops only groups the light cannot see from that object's own pose. Such groups cannot
  cast into the sun map in a scene either.
- Owner choices are needed on six points (section 5). Recommended answers are given.

## 1. How the tables are keyed, what a row lists, sizes, costs, files

Key (146 and 162, same code):
- The light position, relative to the object's rig centre (centre of its bounding sphere), in the mesh's own frame.
- Shell: |light - rig| / R, with R the bounding radius. Two shells, edges 1.0, 1.5 and 2.0 (read from the table header).
  146's light poses sit at 1.25 and 1.75 R, one in each shell.
- Direction: the octahedral map of the light direction onto a 16 x 16 grid. Total 2 x 16 x 16 = 512 cells.
- Code: `winning_ideas/146_shadow_caster_table_frustum/cpp/src/x146_table.hpp:410-435` (`CellOf`), mirrored in
  `winning_ideas/146_shadow_caster_table_frustum/scripts/shadow_table_core.py:122` (`cell_of`).
- No dependence on the camera. No dependence on distance inside a shell. Translation of the object does not change the key.

What a row lists:
- The groups that own a shadow texel, the union over the training poses of the cell (about 16 poses per cell; 8,192 per
  seed). Header comment `x146_table.hpp:24-26`; build `shadow_table_core.py:165` (`build_table`).
- "Owns a texel" is a visibility test from the light: a depth prepass of the mesh alone, then one samples-passed query per
  group (`nosp_x146_shadow_table.cpp:18-20`, query loop 883-906). Self-occlusion only. No other objects are drawn.
- Light: 30 degree perspective, map 1024, near 0.05 R, far 20 R (`winning_ideas/146_shadow_caster_table_frustum/configs/shadow_table.json`, `light_poses`).

Recorded sizes and keeps (146 gate summary, per mesh and seed):
- All 512 cells are filled on every mesh read (T100k_1, T100k_2, T100k_3, T500k_1, seed 31337).
- A cell lists 13 % to 29 % of a mesh's groups on average (mean 20.5 %, 28.7 %, 13.3 % at T100k_1, _2, _3; 20.9 % at T500k_1).
- Per mesh, the table keeps 13.0 % to 36.2 % of groups. The frustum keeps 44.6 % to 78.0 %. The oracle keeps 8.5 % to 26.6 %.
- Held-out hit rate 100 % on every mesh and seed.
- Table file size per mesh and seed: 0.38 MB (T100k_3) to 3.58 MB (T500k_3). One seed for all nine meshes: 17.7 MB.
  Three seeds: about 53 MB.

Files (checked by listing, all present):
- 146: `playground/_output/146_shadow_caster_table_frustum/full/07_table/<mesh>/table_seed{31337,4242,9001}.bin`, 27 files.
- 162: `playground/_output/162_shadow_caster_table_tuned_baseline/full/07_table/`, 27 files (9 per seed).
- The seeds are 31337, 4242 and 9001. They are not the scene seeds (1337, 2024, 7). The plan maps them in order.
- Nine meshes: the idea 96 merged meshes. The owner's answer (plan_real_scene_test.md, answer 1) uses all nine.
- No table needs building for the recorded setup. Relabelling for one world sun does (section 2, item d).

Per-decision cost (162 gate summary, seed 4242, per mesh):
- Table decision (planes, lookup, box tests of the listed groups, ranges): mean 1.1 to 3.3 us, p95 1.1 to 11.5 us.
- Hand-off (multi-draw call): 0.4 to 1.2 us.
- The lookup alone is not split out. The box tests over the listed groups dominate (mean list length 182 to 1,321 groups).

Relabelling cost (for one world sun):
- 146's estimate file (`playground/_output/146_shadow_caster_table_frustum/full/04_estimate/estimate.json`):
  222,336 light poses, 1,244 s (20.7 min) on the GPU. The label tool is 146's own (`RunLabels`), not training.
- One shell instead of two would be about half of that. Estimate only.

## 2. Validity in a scene

a. A row for an object alone, used with other objects in the scene. A dropped group is invisible from the light because
   of the object's own parts. Other objects can only hide more. So such a group could never write the nearest depth in
   the scene either. Dropping it is safe. Kept groups are unchanged.

b. Exactly which kind 146's table is. It drops only groups that cannot own a texel of the light's own map from that object's
   pose (self-occluded, or outside the light's view volume). It keeps every group that casts into the map, including those
   that shadow other objects or the ground, because those are visible from the light. It drops nothing by distance and
   nothing by what the group shadows. Final keep = list AND frustum (`final_keep`, `shadow_table_core.py:287`;
   `PickTable`, `x146_table.hpp:437-460`; a miss runs the frustum loop over every group, 452-458).

c. Rotation. With a directional sun, place the light at rig + d x sun (d = 1.25 or 1.75 R). Then the light position in the
   object's frame depends only on the object's rotation and on d. A yaw change gives a new key. A translation does not.
   Pitch and roll do not occur in idea 166 (yaw only). So the row is right after a yaw change if the key is computed in the
   object's frame.

d. THE PROBLEM. The labels use one light pose per object: a 30 degree perspective from rig + d x dir, aimed at that object's
   rig centre. One world sun needs one shadow map for the whole scene. That map has a different centre, a different
   projection (or ortho), and a different view of the group boxes. The visible set of one is not the visible set of the
   other. Read-only reuse of 146's or 162's tables is therefore NOT valid for the owner's gated setup.
   Options: (A) relabel for the scene's sun map with 146's label tool (about 21 min GPU); the tables then match the gate.
   (B) keep one light per object (per-object 30 degree frusta, as 146 did). Tables reuse as they are, but the shadow pass
   is then not one shared sun map. The owner's gated setup says one sun. Recommend A.

e. Holes. The union over a cell's 16 training poses misses some groups for held-out poses: 0.19 % to 0.78 % of visible groups
   per mesh (146 summary). Reported only, as the owner rules. A hole is a missing shadow piece. Holes must be measured
   against the scene's own sun-map depth (all objects drawn), not against the object alone (see section 4, item 2).

f. Distance. The table covers shells 1.0 to 2.0 R only (the file's edges). The sun pose must sit inside that band. Outside it,
   the table misses and the arm runs the plain frustum loop, which gives no gain.

g. Camera. The keys and the light frustum do not use the camera. With one fixed sun, the shadow pass is the same on every
   camera path. The walk-through, slow, fast and in-place sets add nothing to the shadow-pass gate. The moving-sun path is
   the only path that changes the work. Recommend: the gate uses rounds and seeds; the moving sun is reported beside it.

## 3. Room to win

Recorded, single object (per mesh frame = shadow pass + decision + hand-off, the 146/162 gate definition):
- 146 gate, table against whole mesh (T100k / T250k / T500k): 40.9 % / 43.8 % / 51.7 % faster. Against flat frustum:
  48.7 % / 50.7 % / 54.7 % faster (frame).
- 162 gate, table against whole mesh: 45.8 % / 50.6 % / 58.3 % faster. Against the tuned flat frustum: 32.7 % / 38.7 % /
  46.3 % faster.
- Per mesh, seed 4242 (162 table): table against whole mesh 35 % to 66 % faster (for example T100k_3 45 %, T100k_1 55 %,
  T250k_1 61 %, T500k_1 66 %).
- Holes: 0.19 % to 0.78 %. Reported.

In the scene:
- Kept objects. A sun map that covers the whole scene keeps every object. Then obj_light_frustum equals shadow_all, except
  for the cost of one box test per object. The strongest baseline then is obj_light_frustum with the tuned test (162's
  kernel). The table arms still have room inside every kept object, because they drop groups. The share kept by the real
  sun map is not known from the records. Cannot tell, until the sun direction and map are fixed.
- Expected gain: inside kept objects the table is about 35 % to 50 % faster (both baselines). Scene-level gain is that share
  times the share of the pass in kept objects. Rough expected gain: about 30 % to 45 % at S10, S40 and S160. Cannot tell
  exactly. It is above 2 %, so this is ROOM.
- Host costs (decision, hand-off) are already inside the per-object numbers above. The scene adds one draw per kept object
  for both arms, so it does not change the gap much. Single-object runs have no neighbours, so scene cache effects are not
  measured here.

Why the verdict is ROOM and not CANNOT TELL: the recorded room is large inside any kept object, and the arms beat both
baselines whatever the share of kept objects. The open part is the label fix (section 2d), not the room.

## 4. Lessons from 167, 168 and 171 that the build must carry

1. Self-check with nine meshes in one scene (not one mesh). Idea 171's fault came from the part table of the last mesh built
   (audit_171_drawn_list_order_2026-11-19.md). Cache arms timed a wrong list. Test: draw the objects in two orders; the depth
   maps must be identical.
2. Check what each arm really puts into the depth map, not only its list. After each arm, read the depth map and compare
   with shadow_all's. Count pixels where an arm is farther (holes) and where it is nearer (must be 0). Holes reference:
   the scene's own depth (all objects), not the object alone. Idea 167's hole report used the object alone and ignored
   neighbours (audit_167_holes_2026-11-19.md, section 4).
3. Per-object buffers bound per object. The row, the group boxes and the index list of this mesh must be bound before that
   object's call. A timed loop that binds once leaves the last mesh's data in place (171).
4. Draw count. In the multi-draw, the count array sums to the groups of the kept list. Every count is at most the row's own
   length. Test per object: drawn groups equal table AND frustum.
5. The reported-arms file names the gated arms: t146 and t162, each its own verdict unit; shadow_all and obj_light_frustum
   as baselines; the A/A twin "not a method". A test fails if a baseline is named as gated. Idea 168 graduated with the wording
   "at least one table arm must pass": avoid that wording here, or say it on purpose.
6. Conditional tables (moving sun, other paths) say "decides nothing". Rows that are the gate are marked as the gate.
7. Back-face culling in the depth pass. 146 and 162 turn it on in the shadow pass (`rlEnableBackfaceCulling`,
   `nosp_x146_shadow_table.cpp:300`). Idea 168's camera-side part culling is a different thing. The build must set it for every
   arm and check the state (glIsEnabled) at each arm's start. Labels of 146 were not read line by line for this.

## 5. Open points only the owner can decide

A. One world sun map with relabelling (option A, about 21 min GPU labels), or one light per object with the existing tables
   (option B)? Recommended: A, since the owner's gated setup is one sun.
B. Projection of the sun map: 146's 30 degree perspective (the tables then match), or an orthographic map (the usual sun)?
   Recommended: 146's projection, with a coverage check of the scene box. If it does not cover the view's receivers, stop
   and ask again.
C. Verdict units: each table arm its own verdict (as 168 declared), or "at least one table arm" (as 168 graduated)?
   Recommended: each arm its own unit.
D. Baseline strength: obj_light_frustum with the tuned test (162's kernel) as the gated baseline, and 146's scalar test
   reported beside it. Recommended: yes.
E. A fixed sun gives one key per object. A precomputed per-object kept list (as idea 171's caches) would be cheaper than a
   lookup each frame. Recommended: report it as a note, no arm.
F. Scene seed to table seed: 1337 to 31337, 2024 to 4242, 7 to 9001, in order. Recommended: yes, written in the config.

## Not verified

- Any scene timing, the shadow pass in the scene, the share kept by a real sun map (no sun direction or map is fixed yet).
- The 146 label stage with a new light: only the recorded 20.7 min estimate was read.
- That the 146 labels used back-face culling in the depth pass (the draw does; the label pass was not read line by line).
- The lookup cost on its own (not split out in the records).
- The per-object cost of the tuned box test with one box (not recorded).
- That the 27 tables of 162 equal 146's labels byte for byte (only the file count was checked).
- The scene's world extent and whether one sun map covers it (166's scene build files were not opened).
- Whether scene cache or neighbour effects change the per-object numbers (single-object records only).
