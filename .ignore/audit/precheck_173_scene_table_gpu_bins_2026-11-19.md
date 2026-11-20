# Pre-check 173: scene stored table with GPU normal bins (2026-11-19)

**Verdict: CANNOT TELL.** On the walk-through mix the room is 3 to 9 % over t145, if one compute pass costs 6 us. The pass cost at 5 to 72 objects is not measured. Read only: no run, no timing.

Sources: idea 168 full run (`winning_ideas/_output/168_scene_stored_tables/full/`, timing rows in `04_timing/runs/`). Tool: `winning_ideas/168_scene_stored_tables/cpp/src/nosp_x168_scene_stored_tables.cpp`. Idea 161: README and `.ignore/implementation/plan_table_normal_bins_gpu.md`. Scratch scripts: `C:/Users/Gica/AppData/Local/Temp/claude/a6b8ec732ca27106/ee711c67-63be-4980-a173-79cb51cd70d4/scratchpad/precheck173/`.

Method: medians of timed rounds, pooled over 12 files per size (4 mixes, 3 seeds).

## 1. Where t147's time goes (walk-through mix)

| size | t145 frame | t147 frame | t147 decide | t147 GPU | t147 submit | decide share of loss |
|---|---:|---:|---:|---:|---:|---:|
| S10 | 119.7 us | 244.8 us | 105.2 us | 142.0 us | 33.1 us | 84 % |
| S40 | 357.3 us | 801.1 us | 360.9 us | 440.2 us | 93.0 us | 81 % |
| S160 | 1 486.6 us | 3 545.6 us | 1 589.1 us | 1 950.1 us | 445.5 us | 77 % |

- Decide is 75 to 89 % of t147's loss in all 12 cells. The cost is the bin test: `BuildBinRanges` (1674-1722), `ClassifyGroups` (1451), called per kept object (`DecideBinFrame` 1964-1983). t145's decide is about 0.4 us.
- Submit is never on the critical path. The frame is `max(gpu, submit) + decide` (`2302`).
- Draw calls: both arms make one GL draw per kept object. t145: `SubmitTableFrame` 1887-1900. t147: `SubmitBinFrame` 1987-2002, one `glMultiDrawElements` with host range arrays. Kept objects: 5.8, 19.4, 74.7 per frame.
- Command counts are not stored. The `parts` field counts drawn groups (`2355-2372`): 14 407 / 46 803 / 196 414 for t145 and 12 607 / 41 309 / 172 596 for t147.
- t147's GPU timer is 11 to 33 % above t145's, though it draws about 14 % fewer triangles. A fit suggests host starvation: the timer roughly equals `max(GPU work, decide + submit)`, within 10 % for t147 in all 12 cells. This is a fit, not a measurement.

## 2. Best case for GPU bins

- Triangle drop t145 to t147: 14 %.
- GPU cost per million triangles, fitted on draw_all, obj_frustum and t145: 76 us (S10), 61 us (S40), 76 us (S160).
- Saving with host bin cost at zero: 10 us, 25 us, 134 us, which is 8.5 %, 7.1 %, 9.0 % of t145's frame.
- Ideal frame: 110, 332, 1 353 us. Gain over t145: 8.5 %, 7.1 %, 9.0 %. Over obj_frustum: about 27 %.
- Cross-check: idea 161's plan has idea 147's GPU draw 7.8 % under 145's at T100k (plan line 62 area).
- With one 6 us compute pass (cheapest measured, idea 149): 116, 338, 1 359 us. Gain over t145: 3.4 %, 5.4 %, 8.6 %.
- Pass cost that still leaves 2 %: 7.7, 18, 104 us. At 6 us, three of 12 cells fall under 2 % (S10 slow and in-place, S40 slow).

## 3. Why idea 161 was rested

- At T100k the gate-rule break-even pass cost is 0.7 us (2.9 us at T250k, 5.6 us at T500k, plan lines 79 and 93). Its GPU saving over t145 was about 0.8 us. One 6 us pass ate the margin.
- In the scene the saving is 10 to 134 us, so one 6 us pass fits.
- The cost returns if the pass runs per object: 5.8 x 6 us = 35 us at S10, 74.7 x 6 us = 448 us at S160.

## 4. Design options

- (a) One compute dispatch for all kept objects, writing range commands. About 6 us for one object; likely more at 75 objects with up to 6 318 groups. Compaction adds passes; at 20 us, S10 and S40 fail.
- (b) Same cost as (a). GL 4.3 cannot skip triangles before the vertex stage.
- (c) Precomputed masks per row and direction cell. Bitmask (6 bits per group): 0.31, 0.70, 1.33 MB per mesh per cell (T100k, T250k, T500k). It still needs a per-frame expansion, so it is (a). Full ready command lists: up to 56, 128, 243 MB per cell (worst case). Too large. A cell mask must hold for every eye in the cell, so it draws more than exact bins.
- (d) GPU back-face culling already rejects these triangles after the vertex stage. Bins save only vertex and setup work. That is the 7 to 9 % in section 2; the split is not measured.

## 5. Verdict and what settles it

**CANNOT TELL.** Timed measurements for the build phase:
1. Oracle arm: t147's ranges built before the timed loop (zero host cost). If its GPU time falls about 8 % under t145's, the saving is real.
2. One compute pass for all kept objects, with compaction, at S10, S40, S160 (p50, p95, p99).
3. Untimed stats pass: count t147 ranges and t145 commands per frame.

## Not verified

- Host starvation explains t147's GPU surplus: a fit only.
- GPU model: R2 0.78 at S40; some t145 cells sit up to 38 % off.
- Compute pass cost at 5 to 72 objects: only the one-object 6 us is known.
- Command and range counts per frame: not stored.
- Vertex versus setup split of back-facing triangles.
- Pooled medians differ 1 to 2 % from the gate summary.
