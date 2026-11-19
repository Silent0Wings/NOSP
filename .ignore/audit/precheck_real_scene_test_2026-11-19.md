# Pre-check: room of each winner in a real scene (many objects), 2026-11-19

Read-only pre-check. No flow, no timed benchmark, no training was run. Every number comes from a stored run
or from a stated model. Model numbers are estimates until the quick run of the scene harness (idea 166) measures
them. Plain English; % of the frame.

## 1. Stored numbers used

| number | value | source |
|---|---|---|
| whole-mesh draw, one object of about 100k triangles | 12.8 us (T100k mean of 3 meshes: 12.0, 15.9, 10.6) | `playground/_output/149_gpu_resident_visibility/full/10_summary/gate_summary.md` |
| whole-mesh draw, about 200k triangles | 28.1 us (29.2, 27.7, 27.3) | same |
| whole-mesh draw, about 415k triangles | 58.0 us (59.3, 62.7, 52.3) | same |
| draw cost rule used for scenes | 13.5 us per 100k triangles | the three rows above, rounded |
| share of parts drawn by 149 V3 (table, network on a miss), one object | 41 % (mean of the 9 meshes, seed 1337) | same file, per-mesh table |
| share of parts drawn by 149 V2 (onion), one object | 42 % | same |
| share of object drawn by 145 table (any-view-keeps mask) | about 78 % (table 15.5 % to 28.6 % faster than the whole mesh with back-face culling) | `playground/_output/145_table_vs_live_occlusion/full/` (verdict text, "earned" line) |
| 147 table with normal bins | about 74 % (18 % to 33 % faster than the whole mesh; 0.5 % ahead of 145 on one size) | `.ignore/todo/final_report_2026-11-19.md` |
| network runs per frame per object, walk-through hit rates | V3: 0.07 (0.125 deg/frame), 0.23 (0.5 deg), 0.76 (2 deg); V2: 0.11, 0.40, 1.00 | idea 163 gain table, `playground/_output/163_gpu_visibility_jumpy_camera/full/07_summary/gate_summary.md` |
| V3 decision time per object per frame | 0.12 to 0.19 us | idea 163, per-frame host decision table |
| one network run | 27 us | brief (binding) |
| one compute pass | 6 us | brief (binding) |
| 165 tuned onion, 4-degree zone | not measured in a scene; assumed 0.12 network runs per object at the walk-through mix and 46 % of parts drawn (5 points more than V3) | assumption; 165 pre-check (4-degree zone: 15 %, 8 %, 5 % room on single objects) |

## 2. Scene sizes and object counts

The 9 merged meshes of idea 95 (`playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/`) have
92.5k to 439.7k triangles. Their mean is 241k. Three of them (T100k_1, T100k_2, T100k_3) have 86k to 120k
triangles, mean 99.8k.

| scene | triangles | objects if the pool is the three T100k meshes | objects if the pool is all 9 meshes (mean 241k) |
|---|---:|---:|---:|
| 1 M | 1.0 M | 10 | about 4 |
| 4 M | 4.0 M | 40 | about 17 |
| 16 M | 16.0 M | 160 | about 66 |

The brief asks for about 10, 40 and 160 objects. The default pool is therefore the three T100k meshes.
The all-9 pool is listed as an owner option (section 9 of the plan).

## 3. Assumptions for the per-object baseline

- Share of objects outside the view (frustum): 55 % (range 40 % to 70 %, from the brief).
- Share of the rest hidden by other objects (occlusion, depth pyramid): 40 % (range 30 % to 50 %).
- Share of objects kept by the baseline, K: 0.45 x 0.60 = 0.27 (range 0.15 to 0.42).
- Baseline cull cost: two compute passes (object test and pyramid), 12 us, plus 0.03 us per object.
- Walk-through mix (plan section 2): 40 % slow (0.25 deg/frame), 40 % turns (1 deg/frame), 20 % jump runs
  (teleport every 16 frames). Network runs per visible object per frame, V3:
  0.40 x 0.12 + 0.40 x 0.41 + 0.20 x 0.08 = 0.23. The 0.12 and 0.41 are linear interpolations of the stored
  hit rates. V2 at the same mix: 0.34.
- Network runs are counted at 27 us each, one after another. A batched dispatch can be cheaper (section 4).

## 4. Draw everything, the baseline, and the room per winner

Draw everything = the whole scene drawn with no culling.
Per-object baseline B = 12 us + K x draw-everything.

| scene | draw everything (us) | visible objects (K x N) | per-object baseline B (us) | B as share of draw-everything |
|---|---:|---:|---:|---:|
| 1 M | 135 | 2.7 | 48 | 36 % |
| 4 M | 539 | 10.8 | 158 | 29 % |
| 16 M | 2156 | 43.2 | 594 | 28 % |

Room = (B - winner) / B. Positive = the winner is faster than the strongest baseline.
Mid assumption K = 0.27. Sensitivity for K = 0.15 to 0.42 is in section 5.

| group | winner | 1 M | 4 M | 16 M | note |
|---|---|---:|---:|---:|---|
| 1 visibility caches | 149 V3, mix, network runs counted serially | -3.5 % | +7.1 % | +10.5 % | batched misses (one dispatch, about 27 us + 3 us per extra run): about +5 % at 1 M, +28 % at 4 M, +45 % at 16 M |
| 1 visibility caches | 149 V3, slow-only path (0.125 deg/frame) | +21 % | +37 % | +42 % | reported beside the mix |
| 1 visibility caches | 149 V3, fast-only path (1 deg/frame) | -83 % | -91 % | -94 % | loses at every size |
| 1 visibility caches | 160 V2 onion, mix | -21 % | -14 % | -12 % | loses at every size on the mix |
| 1 visibility caches | 165 tuned onion (4 anchors, 4-degree zone), mix | +9 % | +23 % | +27 % | best of the three in the model |
| 2 stored tables | 145 bucket table (no network), mix | +16 % | +20 % | +21 % | no network; cost is the per-object lookup |
| 2 stored tables | 147 table with normal bins | +19 % | +23 % | +25 % | small extra over 145 (0 to about 4 points) |
| 3 shadow tables | 146 / 162 light-pose table, light fixed in the world | +7 % | +8 % | +9 % | depends on the light cone keeping about 8 % of objects; if the light follows the camera, hit rates fall and the room goes to about 0 |
| 4 build-time structures | 09 ... 157 (choice of how a structure is built) | at most 0.1 % | at most 0.1 % | at most 0.2 % | the cull of 160 instance boxes costs about 1 us of 594 us; no frame room. Counted cost only (plan section 8) |

Reading: the winners do not lose to draw-everything at any size. The question is the per-object baseline.

## 5. Sensitivity to K (the share of objects kept by the baseline)

| scene | K | 145 table | 165 tuned | V3 mix | V2 mix |
|---|---:|---:|---:|---:|---:|
| 1 M | 0.15 | +13 % | -0.5 % | -11 % | -26 % |
| 1 M | 0.27 | +16 % | +9 % | -4 % | -21 % |
| 1 M | 0.42 | +18 % | +15 % | +1 % | -18 % |
| 4 M | 0.15 | +19 % | +19 % | +4 % | -16 % |
| 4 M | 0.27 | +20 % | +23 % | +7 % | -14 % |
| 4 M | 0.42 | +20 % | +25 % | +9 % | -13 % |
| 16 M | 0.15 | +21 % | +26 % | +10 % | -13 % |
| 16 M | 0.27 | +21 % | +27 % | +11 % | -12 % |
| 16 M | 0.42 | +21 % | +28 % | +11 % | -12 % |

The result is stable at 4 M and 16 M. At 1 M the answer depends on K: a 1 M scene has only about 3 visible
objects, so one or two network runs decide the frame.

## 6. Where each winner is expected to LOSE in a scene, and why

- **149 V1 (network every frame):** loses at every size. One network run per visible object per frame costs
  27 us x 43 objects = 1.2 ms at 16 M, more than the whole baseline (0.6 ms). Not run in the scene (known loser).
- **160 V2 (onion, network on leaving the zone):** loses on the walk-through mix at every size (-12 % to -21 %).
  Its network runs grow with speed: 0.34 per object per frame on the mix, against 0.23 for V3. It wins only on the slow path.
- **149 V3 (table, network on a miss):** loses at 1 M on the mix (-4 % serial counting; about +5 % with batched misses)
  and loses on the fast path at every size. It wins at 4 M and 16 M on the mix only if network misses are cheap.
- **Any cache at 2 degrees per frame:** misses on about 76 % of frames per object. The gain goes negative at every size.
- **Table-only winners (145, 147):** they do not depend on the network, so they hold up in the mix. Their expected
  limit: the table ignores other objects, so a table keeps parts hidden behind a neighbour. This is already in the
  78 % drawn share, measured on one object. The room is roughly flat from 4 M to 16 M.
- **Shadow tables (146, 162):** win only on the share of the shadow pass. Room is about 7 % to 9 %.
  If the light moves with the camera, the table misses on each new light pose and the room goes to about 0.
- **Build-time winners (09 ... 157):** no frame room (at most about 0.2 % of the frame at 16 M). Their gain is
  build and query time, which is a counted cost, not a frame time.

## 7. Risks found in the pre-check

1. The cache key may include the view direction (`fwd`). Turns in place would then miss on every frame. The plan
   therefore makes the mix's turns orbits about a centre (as idea 163 did), and reports one in-place-turn path beside
   the mix. If the key includes `fwd`, V3 on the mix falls to about -34 % at 16 M (estimate: 0.46 network runs per object).
2. The batched cost of network misses (one dispatch per frame or one per object) is the largest unknown for group 1.
3. The 27 us per run and 6 us per pass are one-mesh numbers. A scene may cost more per run (more parts in the pool).
4. Instances rotate (yaw). The table is per mesh in its own frame; the camera must be moved into the object's frame
   (plan section 5). A wrong transform would give wrong answers that look like speed.

## 8. Verdict of the pre-check (per the brief's rule)

- Group 1, V3 on the mix: no room at 1 M, room of 7 % to 11 % at 4 M and 16 M on serial counting. Above 2 %, so not rested. Goes to the quick run.
- Group 1, V2: negative room at every size on the mix. Expected to lose; run it so the result is measured.
- Group 1, 165 tuned: room 9 % to 27 %. Best candidate.
- Group 2, 145 and 147: room 16 % to 25 %. Good candidates.
- Group 3, shadow tables: room 7 % to 9 %, conditional on a fixed light. Not rested.
- Group 4, build-time structures: under 2 % of frame time at every size. Under the owner's rule it rests for frame time,
  and only a counted-cost report is left. The main session puts this to the owner (plan section 8).

Sample size: the pre-check uses the stored 149 numbers (9 meshes, 3 seeds, 108 views per mesh) and the 163 hit
rates (6 settings, 3 tiers, base seed). The scene numbers are a model with no scene measurement. Indicative only.
