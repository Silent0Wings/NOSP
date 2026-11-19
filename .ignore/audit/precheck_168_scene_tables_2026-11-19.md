precheck_168: ROOM

# Pre-check 168: stored tables (145 and 147) in the scene

Date: 2026-11-19. Read-only. No tool, flow, benchmark, or training was run. Numbers come from the recorded files of
ideas 145, 147, 132, 166 and 167. Percentages are of the frame. Sample sizes: 145 and 147 each used 9 meshes x 3 seeds
x 108 views (per their records); idea 167 used 4 walk-through paths, 3 seeds, 3 sizes.

## Short answer

- Idea 145's table (the arm `t145`): about 12 % to 20 % faster than per-object frustum culling at each size, by a rough
  estimate from the records. Not measured in a scene. That is above the 2 % line, so there is room.
- Idea 147's bins (the arm `t147`): about 5 % more than 145's table in its records. The host cost of the bin test per
  kept object is not separated in the records, and the CPU bounded many of the views. Cannot tell at 40 and 160 objects.
- No network anywhere in 145, 147 or 168. The four failure sources do not apply in their usual form (section 4).
- Tables exist for all nine meshes and all three seeds. Nothing needs to be built.

## 1. How the tables are keyed, their size, lookup cost, per-frame needs

- Key: 96 direction cells x 3 distance bands = 288 rows (idea 73's `cell_band` mode, `BANDS = 3`).
  - Direction: cube-map cell of the unit direction, 6 faces x 4 x 4 (idea 65's `cell_index`).
  - Distance: the view's shell (idea 96's distances, 0.4, 0.6, 1, 2, 4, 8 x the mesh's unit radius), mapped to three
    bands: shell 0 (0.4 R), shell 1 (0.6 R), and shells 2 to 5 (1, 2, 4, 8 R) together.
  - So distance is in the key, but coarsely. 1 R, 2 R, 4 R and 8 R share one band.
- Built at: idea 100's training views, all shells from 0.4 to 8 R. Held-out directions are served by the nearest filled
  bucket of the same band.
- Size: each table file (one per mesh and seed) is 158,112 bytes. Nine meshes x three seeds = 27 files, about 4.3 MB.
  The in-memory layout was not checked.
- Lookup: 55 ns per decision (idea 132's recorded figure, quoted in idea 145's README; not re-measured here). Lookup is a
  cube-face pick, two floors and one multiply-add (idea 132's `serve_core`).
- Per frame, per kept object: the camera moved into the object frame (a 3 x 3 rotation and a translation), the key, one
  row read, the kept groups merged into ranges, and one draw. `t147` adds one bin test per group (SSE2, 4 at a time),
  one test per bin in mixed groups, and the range merge.

## 2. Validity for objects seen from 1 to 60 object radii, and the tables for nine meshes and three seeds

- Within 1 to 8 R: the table was fitted on those shells, so the answer is valid in principle.
- Above 8 R (up to 60 R): no training view. The nearest band is band 2 again, so the table serves the answer fitted on
  1 to 8 R views. Expected effect: the union of near views keeps more groups than a far view needs, so the saving may
  shrink. Holes beyond 8 R were never measured. Cannot tell.
- Below 0.4 R: band 0 (nearest). The scene's waypoints stay outside each sphere by 0.2 R, so this is rare. Not checked.
- Tables exist: `playground/_output/145_table_vs_live_occlusion/full/03_masks/<mesh>/table_seed<S>.bin` for all nine
  meshes and seeds 1337, 2024 and 7 (27 files). The 147 copies are the same size and seeds. None need building.
- Cost if a table must be rebuilt: idea 132's recorded stages were export 261 s, tables 224 s, keys 107 s, fill 151 s,
  guard 41 s, about 13 minutes for the three network families together. Its export step ran network inference on ONNX
  Runtime per its README. That is inference, not training. The owner's GPU rule for build-time inference would apply.
  Not needed here.
- Check still open: the distance unit of idea 132 (idea 95's unit radius) must equal the scene's R (the bounding sphere
  about the rig centre, plan 1.2). If they differ, the bands shift. Not checked.

## 3. Room to win (recorded numbers)

Idea 145, table against the whole mesh, both with hardware back-face culling (its gate's baseline):
- Pooled per tier: 17.9 % faster (T100k), 15.5 % (T250k), 28.6 % (T500k).
- Per mesh, the table's frame is 48 % to 100 % of the whole mesh's frame (T100k_3 is 48 %, T100k_1 is 100 %).
- Triangles sent by the table: 45 % to 99 % of the mesh, mean about 75 %.

Idea 147, bins against the whole mesh:
- 18.2 % faster (T100k), 22.4 % (T250k), 33.4 % (T500k).
- Bins against 145's table: 0.5 % slower to 7.4 % faster (worst seed). Mean about 4 %.
- Triangles sent by the bins: 39 % to 80 % of the mesh, mean about 63 %.
- The CPU bounded the frame on 46 % to 100 % of views (by tier: 91 %, 46 %, 100 % at T100k; 100 %, 92 %, 54 % at T250k;
  97 %, 98 %, 69 % at T500k). So the host bin work matters.

Idea 167, walk-through mix, obj_frustum baseline (per frame):
| size | draw_all | obj_frustum | kept objects | draw_all per object | obj_frustum per kept object |
|---|---:|---:|---:|---:|---:|
| S10 | 228.9 us | 149.0 us | 5.45 | 22.9 us | 27.3 us |
| S40 | 872.1 us | 456.3 us | 17.77 | 21.8 us | 25.7 us |
| S160 | 3529.8 us | 1521.4 us | 72.25 | 22.1 us | 21.1 us |

Reading: the draw of kept objects is most of the obj_frustum frame (about 84 % at S10, about 85 % at S40, most at S160).
Lookup cost: 55 ns x kept objects = 0.3 us at S10, 1.0 us at S40, 4.0 us at S160 (about 0.2 % to 0.3 % of the frame).

Expected gain, rough:
- `t145`: its draw saving of about 15 % to 30 % per kept object (from the records), applied to the draw part of
  obj_frustum, gives about 12 % to 20 % at S10, S40 and S160. Host costs (table row, range merge, one draw per object)
  are not in the records. Expected gain vs obj_frustum: about 15 %, range 12 % to 20 %. Vs draw_all: far more.
- `t147`: adds about 5 % more in the records, minus the host bin test per kept object, which is not separated.
  Cannot tell.
- Gains above 8 R may be smaller than these (section 2).

Verdict: `t145` ROOM (rough, about 15 %). `t147` CANNOT TELL. Whole idea: ROOM.

## 4. The four failure sources (no network here)

1. Wrong model for the data: no network. What replaces it: the table is a fit (any-view-keeps over training views). The
   check that replaces it is the holes against the exact reference in the scene, reported only (not a criterion).
2. Thin data: the table comes from idea 100's training views, per mesh and seed. What replaces it: count, per scene
   decision, the fill source (own bucket, nearest same-band bucket, or constant; idea 132's fill rule). Report the share.
3. Slow inference format: none. What replaces it: the 55 ns lookup, counted per kept object inside the frame.
4. CPU inference for GPU work: none. The table and the bin test are host work. Their output (kept ranges) is a draw call per
   object. No read-back in the timed path. The owner's device rule is met. If the host bin test costs too much at 160
   objects, the option is a GPU bin pass like idea 167's cull pass (its own variant, not built here).

## 5. Risks seen in idea 167 that apply

a. Wrongly hidden parts (holes) for poses the stored data never covered. Idea 167's smoke runs showed 21 % to 38 % of
   visible parts hidden for its cache arms (cold start, 8 frames, not results). Its README says this is unexplained.
   Idea 168 must explain its own holes before anyone reads them. Holes stay reported only.
b. reported_arms.json. In idea 167's full run the file names `"gated": "obj_frustum"` (the baseline) and sets
   `"winner": null` for every arm, although the per-arm verdicts were PASS. For 168 the file must name `t145` and `t147`
   as the gated arms (one unit each), `obj_frustum` and `draw_all` as baselines, and `obj_frustum_b` as "not a method".
   A test must check this.
c. Conditional table wording. Idea 167's table repeats "the arm beats both baselines only on the X path set" in every
   row, including the walk-through rows that pass the gate itself. That reads as if the mix did not pass. For 168 the
   wording must say the arm also beats both baselines on that set, mark the rows that are the gate, and say the table
   decides nothing.
d. Back-face culling. Idea 145's and 147's gate baselines use hardware back-face culling in every draw. A grep of idea
   167's scene code found no call that turns it on. If 168's arms are not all culled, the numbers do not match the
   winners' rule. Plan: turn it on in all five arms (owner question 1).
e. Idea 147's README still says "Not verified yet" for the bins arm. Its card says PASS (2026-11-18, full run, record
   valid). The card is the current status. The README line is stale.

## Not verified

- The distance thresholds between shells in idea 132's `serve_core` (midpoints) were not read line by line.
- That idea 132's unit radius equals idea 166's R (bounding sphere about the rig centre).
- The in-memory layout and size of a table; the 158,112-byte file size is the only figure.
- The 55 ns lookup, the host bin cost per object, and the host draw overhead in the scene: none measured here.
- Whether idea 167's scene arms use hardware back-face culling (grep only, no run).
- The cause of idea 167's 21 % to 38 % holes.
- The full-run minutes for 168 (estimate only, section 6 of the plan).
- No timing taken, no flow run, no build. All numbers are recorded or derived.
