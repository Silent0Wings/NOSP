# Plan - idea 149, GPU-resident visibility

Folder: `playground/149_gpu_resident_visibility/`. Tool: `build-variants/x149/bin/nosp_x149_gpu_visibility.exe`.
Root idea (a new question; it reads ideas 101 and 95 for its meshes and views, and copies the approach of idea 123's
tool). Built 2026-11-18 by a worker. Not run: no quick run, no full run. The gate is PROPOSED, not declared.

## 1. The owner's design, condensed

Source: the owner's pasted note of 2026-11-18 ("GPU-resident partition-aware visibility").

- The CPU submits one fixed chain per frame and never reads back. Cache, model, refill and draw list live on the GPU.
- Frustum and back-face tests are cheap and exact; occlusion is the test a learned or cached answer can pay for.
- A wrong "hidden" pops geometry out; a wrong "visible" only costs a draw. So: loss with a wrong "hidden" about 20
  times dearer, hide only above a high threshold (0.98), a verification sample and a fallback.
- Cache: a hash table in a GPU buffer, entries with verdict, confidence, age; "onion" = nested validity shells.
- Cost gate: on a miss, ask the model or run the exact depth-pyramid test, whichever is cheaper.
- Pre-check first, then the gate: whole frame (GPU and host, see the host section) against the live culls, worst of 3 seeds, a tier with
  no room marked.

The owner's own words for the idea: one model infers visibility (occlusion, frustum, back-face) for the parts of a
mesh, with onion caching, on the GPU; "cpu only ticks the work to get the frame and that is all". He chose: all four
variants in one build.

## 2. The arms (one tool, the same camera paths and rounds)

| arm | what runs per frame | where and when a network runs |
|---|---|---|
| `whole` | the whole mesh, one draw, hardware back-face culling (reference) | never |
| `live`, `live_b` | compute pass: frustum + back-face cone + depth-pyramid test per part -> indirect multi-draw -> pyramid of this frame. The baseline, run twice (A/A) | never |
| `v1` | compute pass: the network answers all three culls per part -> indirect multi-draw | GPU, every frame |
| `v2` | v1 + onion cache: the stored list is redrawn while the camera stays in its validity ball | GPU, only when the camera leaves the ball |
| `v3` | a table of lists indexed by camera cell (as idea 145's table), filled live | GPU, only on a table miss (for the cell centre) |
| `v4` | compute pass: frustum + back-face exact, occlusion verdict from a per-part cache -> indirect multi-draw | GPU, only for occlusion, only on a cache miss |

Pre-check arms (no network): `cull_f`, `cull_b`, `cull_o`, `cull_fbo` (the compute pass alone), `pyr` (pyramid alone),
`drawlist` (the indirect draw of a stored list), `empty` (our pass with an empty model + draw), `v4_hit` (v4 with every
probe a hit). Also `v4_model`, `v4_exact` (v4 with the miss path forced).

Mapping to the pasted design: `live` = its "exact baseline" (variant D without reprojection); `v4_exact` = cache with
the exact path only (phase 2); `v4` = phases 3-4 (verification sample, model on the miss path, cost gate); `v2`, `v3` =
variant A (view-cell shells holding a visible list); `v1` = variant B run every frame. Not built: variant C (hash-grid
field), E (online training), the node tree.

## 3. Data

- Meshes: idea 96's 9 merged meshes (T100k / T250k / T500k, 3 each), from idea 95's output, as ideas 125 and 145.
- Parts: idea 79's groups (at most 64 triangles), built by the same code (compiled by path). 1464 to about 6900 parts.
- Views: the held-out far cap views (108 per mesh: 36 directions x distances 2, 4, 8 units), from idea 101's record.
- Each view is walked as a camera path: 64 frames, the camera turns about its own up axis through the target out to
  4 degrees and back (0.125 degrees per frame). A cold pass (caches empty) then a warm pass over the same path.
- Training cameras: 1024 per mesh, random directions at least 6 degrees from every held-out direction, distances
  1.6 to 9.5 units (log-uniform). Their labels are measured by the tool, never computed from a rule.
- All inputs are pinned (19 files) and only read.

## 4. GPU buffers and formats

| buffer | content |
|---|---|
| vertex, index | the mesh welded, triangles ordered by part (one resident copy for every arm) |
| parts (binding 0) | 48 bytes per part: sphere (centre, radius), cone (unit mean normal, cos half angle; -2 = never culled), first index, index count, sin half angle, pad |
| commands (1) | 5 x uint32 per kept part (count, 1, first index, 0, part id); v3 holds `slots` lists |
| counter (2) | uint32 per list: kept parts; the indirect draw reads it on the GPU (`glMultiDrawElementsIndirectCount`) |
| weights (3), embedding (4) | FP32: W1, b1, W2, b2, W3, b3 row major; then parts x 8 embedding |
| cache (5), v4 | uint32 per (slot, part): bits 0-1 verdict (0 unknown, 1 hidden, 2 visible), bit 2 exact, 3-10 confidence, 11-18 age (frame), 19-31 tag of the zone key (never 0) |
| stats (6), v4 | uint32: model false culls found, parts verified, stale exact verdicts found |
| depth pyramid | R32F, level 0 = 512 x 512, 4 levels, farthest depth of 2 x 2; built by ONE compute dispatch from the frame's depth |

Weights file `X149NET1`: 8 bytes magic, uint32 nIn, h1, h2, emb, parts, float32 hide threshold, float32 weights, then
the embedding. Written by `visibility_core.pack_weights`, read by the tool. Precision: FP32 (FP16 not built).

Outputs of the tool: `_parts.bin` (the 48-byte records), `_counts.bin` (uint32 poses x parts, pixels), `_flags.bin`
(uint8: 1 frustum pass, 2 back-face pass, 4 pyramid pass), `_logits.bin` (float32), `_time.csv`, `_samples.csv`.

## 5. Passes per frame

`live`: (1) counter reset, compute dispatch over the parts with the pyramid of the last frame, barrier; (2) clear,
one indirect multi-draw; (3) pyramid of this frame (one dispatch). One-phase: no reprojection, no second pass.

`v1`: (1) compute dispatch, the network per part; (2) clear, indirect multi-draw.

`v2`, `v3`: the CPU computes the camera's cell or ball from the camera it already owns (a few float operations, no
read-back) and picks which stored list to draw. Hit: (2) only. Miss: (1) the network writes the list, then (2).

`v4`: (0) on a verify frame, or on a miss with the exact path, the pyramid of the last frame's depth; (1) compute
dispatch: frustum and back-face exact, cache entry read; on a miss the network (or the pyramid test) writes the entry;
on a verify frame a hashed sample of parts is retested against the pyramid, false culls are counted and the entry is
corrected; (2) clear, indirect multi-draw.

Cost gate of v4: at start-up the tool times a miss frame with the network and one with the pyramid (timer queries,
untimed part of the run) and keeps the cheaper. The choice is written in the CSV header.

Safety built (never gated): the asymmetric loss, the 0.98 threshold, v4's verification sample (every 16th frame, one
part in 8) which corrects entries, v4's fallback (after 64 model false culls a "hidden" from the model is not
trusted), parts culled exactly at fill time stored as "unknown" (drawn, never hidden).

## 6. Cache keys and validity

- Cell (v3, v4): elevation band of 2 degrees, azimuth cell of about 2 degrees (fewer cells near the poles), distance
  shell (2 per doubling). Direct-mapped table, 64 slots, slot = hash(key) mod 64; a collision overwrites.
- v3 computes an entry for the cell centre, so an entry does not depend on where the camera entered.
- v4 computes an entry at the camera that missed; the 13-bit tag lets the shader see a miss by itself.
- Ball (v2, the onion): the stored answer holds while the camera is within 1 degree of the direction it was computed
  for and within half a distance shell. One entry: the last answer.
- Mirrors: `x149_math.hpp` (tool) and `visibility_core.py` (tests and the score stage's expected network runs).

## 7. The model

- Inputs (23): camera direction from the rig centre (3), log2 distance / 3, cos between the view ray and the part's
  normal, the cone's cos, the part's angular size, the part's centre relative to the rig (3), its normal (3), cos to
  the view direction, depth relative to the rig; then an 8-number embedding learned per part.
- Size: 23 -> 24 -> 16 -> 1, ReLU, FP32. One network per mesh, seed and kind. Evaluated in `cull.comp`, one thread
  per part, weights read from a storage buffer.
- Kinds: `all` (v1, v2, v3): target = the part has pixels. `occ` (v4): same target, rows the exact frustum or
  back-face test already removes have weight 0.
- Loss: BCE on "visible"; a visible row weighs `wrong_hidden_weight` times (fix wave: 4, was 20; see section 14).
  Adam, 12 epochs (quick: 20), 32 poses per step, 10 % of the poses held for model choice.
- Threshold (fix wave): CALIBRATED per network, not fixed. After training, on the held training poses (never the
  gate's views), the cut is the logit between the m-th and (m+1)-th smallest visible logit, m = floor(0.01 x visible
  part-views): the most parts hidden while at most `max_wrongly_hidden_share` (1 %) of the visible ones are hidden.
  The threshold t = P(visible) at that cut is written into the weights file; the tool reads it and the flow uses it.
  Hide when P(visible) < t.
- Training on the GPU through `playground/_shared/gpu_train.py` (CUDA or a loud error). Labels on the GPU (the tool:
  the mesh drawn with part ids, pixels counted per part by a compute pass). Guard inference on the GPU (the shader).

## 8. What is counted

Every arm: one `GL_TIME_ELAPSED` query around a pass; inside it every dispatch, barrier, clear, draw and pyramid build
of the arm. Nothing is read back inside a query. Path cost of a view = mean of the cold and the warm pass, so filling
a cache is paid. Untimed: start-up, the priming of the frame before the path, the hole audit. Counted since 2026-11-18 (the fix, see the section at the end): the host decision time and the host submit time of every
arm, per frame; the frame is max(GPU, host submit) + host decision, idea 145's rule.

Query length (fix wave 2026-11-18): the cold pass is one 64-frame path (its caches start empty and cannot be repeated
inside one query). The warm pass is the same path repeated `warm_cycles` = 8 times inside ONE query, so a warm query
covers 512 frames, as idea 145's one-call arms cover 512 draws per query. The counts of the warm pass are written per
cycle; the per-frame times are divided by the frames of the whole query. Warmup 5 and repeats 20 rounds, as idea 145.

## 9. Gate (DECLARED by the owner 2026-11-18; the proposal below is superseded, see section 15)

> for every size tier, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled path cost
> of v4 / the live baseline < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1. A/A control
> (live twice) inside the limits, renderer the RTX 3080, the network hides something; else INCOMPLETE. v1, v2, v3,
> the whole mesh and holes are reported.

Config: `gate.status = PROPOSED`, `gate.declared = false`. Until the owner declares it a run writes its report and
ends INCOMPLETE. `gate.no_room_tiers` marks tiers the pre-check finds without room; they stay in the report.

## 10. Pre-check (2026-11-18, indicative; `precheck/precheck.md`)

One mesh per tier, 12 views, 3 runs, microseconds per frame:

| tier | all three culls alone | draw after culling | live frame | whole mesh | ours, empty model | ours, 100 % hit (v4) |
|---|---:|---:|---:|---:|---:|---:|
| T100k | 18.6 | 10.3 | 43.1 | 12.0 | 29.3 | 30.0 |
| T250k | 18.8 | 24.2 | 56.5 | 29.5 | 46.3 | 42.4 |
| T500k | 18.9 | 42.6 | 78.8 | 60.2 | 77.5 | 62.7 |

- Room against the live baseline: 46 % to 76 % with a stored list (v2, v3 on a hit), 20 % to 30 % for v4 on a hit.
- The whole mesh in one draw is faster than the live baseline on every tier (24 % to 72 %). v4 on a full hit is
  slower than the whole mesh on T100k and T250k and about equal on T500k. A stored list is 14 % to 29 % faster than
  the whole mesh.
- A frame that mixes a compute dispatch with a draw costs about 14 to 17 microseconds more than the two alone.
- The exact tests keep 68 % to 78 % of the parts; 18 % to 27 % are truly visible. The pyramid test removes almost
  nothing on these views (the mesh is about 200 pixels wide, parts are a few pixels).
- Frustum culling removes nothing on these views (the whole mesh is in view).
- Baseline spread over 3 runs: 0.3 % to 2.9 %.

## 11. Simplified against the pasted design, and why

- Flat part list, no octree: the meshes have 1464 to 6900 parts; the whole per-part pass costs about 6 microseconds.
- OpenGL 4.3 compute and indirect count draw in the idea's own tool, not D3D12 or Vulkan; no engine edit.
- One cache level (cells of 2 degrees, 2 shells per doubling), not nested coarse-to-fine shells.
- Confidence and age are stored but not used for eviction or decay; a slot is overwritten on collision.
- The cost gate is one choice per run (start-up calibration), not per part: the pyramid build is a fixed cost per
  frame and the test itself is 4 texel reads.
- Verification is scheduled by frame number on the CPU (no read-back); no verify queue buffer.
- No online training, no dirty propagation (static mesh), no double-buffered weights.
- FP32 weights, not FP16.
- v2, v3: the CPU picks the list from the camera cell (it owns the camera); the lists are on the GPU.
- The tool links the engine's `nosp_core.lib` for the OBJ loader, which imports `onnxruntime.dll`; it is never called.
- The baseline's indirect draw has one command per kept part (no merging of neighbouring parts), as ours has.
- The baseline bounds a part by a sphere; an oriented box would cull a little more.

## 12. Not verified yet

- No flow run: `run_flow.py` lists its stages and passes the static integrity check, but no stage has run in the
  pipeline. Its pieces ran in the unit tests on tiny real data (labels, a 2-epoch network, infer, all arms timed).
- Whether a network trained on 1024 cameras hides anything at the 0.98 threshold, and how many holes it makes.
- The time estimate of the full run (the quick run writes the rates).

## 13. To settle with the owner

1. The gate: which arm carries the verdict (v4 only, each variant, or the best)? Proposed: v4.
2. The baseline: the live culls lose to the plain whole-mesh draw on every tier. Is the gate against the live culls
   (his words) enough, or must the gated arm also beat the whole mesh (rule 11: no reported arm faster)?
3. Frustum never culls on these views and the pyramid culls almost nothing. Accept, or add closer views?
4. The camera path (4 degrees out and back, 0.125 degrees per frame) and the zone size (2 degrees) set the hit rate.
5. Path cost = mean of the cold and the warm pass. Or warm only, or cold only?
6. GPU time by timer query only, or max(GPU, CPU submit) as ideas 145 and 147 score? Answered 2026-11-18: max(GPU, host submit) + host decision, idea 145's rule for every arm.
7. The paste wants 0 false culls; the standing rule says holes are reported only. Built: reported only.
8. Network size 24 / 16 and the 0.98 threshold with the 20x loss weight: unmeasured; the guard stops a run where the
   network hides under 1 % of the parts.
9. A/A limits (0.25 % and 0.5 %) are idea 145's; the pre-check spread was up to 2.9 % on T100k.
10. v4's verification: every 16th frame, one part in 8.
11. The wrongly hidden target (fix wave: 1 % of the visible part-views on the calibration poses, `max_wrongly_hidden_share`).
    A tuning target, never a gate: is 1 % right, or should the owner set another?
12. The A/A limits (0.25 % ratio, 0.5 % half-width) are idea 145's and unchanged (the owner fixes the gate). The
    pre-check spread was up to 2.9 %; the timing changes of section 14 are meant to shrink it, not to pass it.
13. Whether the verdict arm must also beat the whole mesh drawn with one call (item 2 above).

## 14. Fix wave 2026-11-18 (after the quick run ended INCOMPLETE: "the network decides nothing")

The quick run trained 9 steps (3 epochs at 32 poses) and hid 0.00 % of the parts asked. Changes, each in the file named:

1. Quick epochs 3 -> 20 (`configs`, `training.quick_epochs`). Unit test on synthetic data (96 poses, 30 parts, the
   same training call as the quick run): with 3, 6 and 12 epochs one or two of three seeds are not trained (held loss
   above the base rate); at 20 all three are. Full stays at 12 (not tested by a run: the guard reports "NOT TRAINED"
   if a full network does not beat the base rate).
2. Not trained vs trained but hides nothing: `train_visibility_net` returns `base_rate_held_loss` (the best constant
   on the fit rows, weighted like the loss, scored on the held rows) and `trained` = held loss < that. The guard's
   BLOCKED message names each case separately.
3. Calibrated cut (`visibility_core.calibrate_cut`, `train_visibility_net`): see section 7. The fixed 0.98 is gone
   from the config and from the flow; the timing stage no longer passes `--hide-threshold`; the tool uses the
   network's own threshold from its weights file (`cpp` BindNet). The guard reads the cut from each weights file.
   Per network the record holds: cut, threshold, hidden share and wrongly hidden share on the calibration poses; the
   guard report holds the same on the held views.
4. Loss weight 20 -> 4 (`training.wrong_hidden_weight`). Probe on the same synthetic scene, 3 seeds, calibrated at 1 %:
   at 20 epochs weight 20 hides 23 % to 29 % of the not-visible rows, weight 4 hides 33 % to 47 %, both with the wrongly
   hidden share at 0.65 % to 0.70 %; at 30 epochs 40 % to 46 % against 46 % to 50 %. So the moderate weight hides more
   at the same wrong share on this scene. Only synthetic evidence: the owner's real run decides.
5. Per-part prior (`visibility_core.never_visible`, `prior_stats`; guard report `prior`, summary table "Networks
   against the per-part prior"): hide the parts never visible on the training poses. The summary lists each network
   that hides no more than the prior or wrongly hides more than it ("does not beat the prior"); flagged, not a stop.
6. Estimate (`run_flow.estimate_stage`): the 30-minute limit now applies per network (one mesh, one seed, one kind);
   `max_network_total_minutes` = 120 bounds all network stages together; both are printed. Without a completed quick
   run (`quick_rates.json` with `complete: true`) the estimate says "unknown: no completed quick run" and stops the
   full run; nothing is printed as 0. The quick run writes `complete` only from its summary stage.
7. Timing (`cpp/src/nosp_x149_gpu_visibility.cpp`, `--warm-cycles`; `configs` warmup, repeats, warm_cycles):
   side by side with idea 145 (winner, read only):

   | | idea 145 | idea 149 before | idea 149 now |
   |---|---|---|---|
   | warmup rounds | 5 | 3 | 5 |
   | repeats (rounds kept) | 20 | 12 | 20 |
   | draws per timer query, one-call arms | 512 | 1 pass = 64 frames | warm query 512 frames (8 x 64); cold query 64 frames |
   | live arm per query | 16 draws | 64 frames | warm 512 frames, cold 64 frames |

   Cost: the timing stage runs about 8 times more warm frames. Rough, from the pre-check per-frame means (not measured
   in a run): the full timing near 140 min at warm_cycles 8, near 30 min at 1 (the estimate stage prints the figure
   from the quick run). The owner can lower warm_cycles to trade time for noise.
8. Tests: 31 unit tests (the tool's warm-cycles path, calibration, base rate, prior, quick training on synthetic data,
   the config). Tool rebuilt into `build-variants/x149`; self-check ok; `tool_sha256` re-pinned.

## 15. Fix wave 3 (2026-11-18): the A/A control, the timing setting, the declared gate

Owner decisions of 2026-11-18 (multiple choice): the gate is the best of V1 to V4 per tier; the timing setting starts
at `fast` (64 frames per warm sample), `middle` (256) only as the confirmation if `fast` passes, `careful` (512) the
third named value.

### Control: cause and fix

- The quick run (ended INCOMPLETE, control median 0.9992, half-width 0.820 %) had 6 units and 3 rounds per view. The
  live pair's per-round ratio (live_b / live) varied by 8.6 % (cold) and 6.9 % (warm) in a 108-view probe before the
  fix. The two live arms were shuffled among all arms of a round, so they were often far apart in time.
- Fix, in the tool (`RoundOrder`, `cpp/src/nosp_x149_gpu_visibility.cpp`): the pair stays adjacent in each round, its
  order drawn at random per round; the other arms shuffled around it. `_samples.csv` gains a `position` column.
- Fix, in the config: quick uses all 108 held-out views (36 directions, the gate's units) and 20 rounds, as the full run.
  The control pools over the same units as the gate (directions, bootstrap 10000, seed 20261109, 95 %).
- Probe (T100k_1, 108 views, 20 rounds, fast, scratch analysis with idea 93's `pooled_core`, machine with other
  sessions' load, one pair): before (old tool) half-width 0.549 %, median 0.99488 (fails); after (paired) 0.199 %,
  median 1.00093 (passes). Per-round sd of the ratio: cold 8.6 % to 5.5 %, warm 6.9 % to 3.5 %. The quick-size probes
  (6 units, 3 rounds) stayed at 0.2 % to 1.7 % in both binaries: not a measure of the fix.
- Not done: no frame-level interleaving (one query per frame); no change to the A/A limits (0.25 % and 0.5 %).

### Timing setting

- Config: `frames_per_sample` = `fast`; `frames_per_sample_values` = fast 64, middle 256, careful 512. The cold pass is
  one 64-frame path; the warm query is `frames_per_sample / 64` path cycles (`V.frames_per_sample`, 1, 4, 8).
- Estimate (rough, from the probe's wall time per frame, about 60 microseconds with the untimed audit inside): about 45
  minutes for the full timing at `fast` (9 meshes x 108 views x 15 arms x 25 rounds x 128 frames). The estimate stage
  prints the setting and the minutes from the quick run's rates; T500k draws longer, so the figure may be low.

### Gate (declared)

- Text: `GATE` in `scripts/visibility_core.py`. Verdict on the best of V1 to V4 per tier; best = the lowest worst-seed
  median ratio against live, on the same data; every tier: best variant below the three live GPU culls AND below the
  whole-mesh draw, upper CI end below 1 against each; holes reported only; A/A limits unchanged.
- Selection effect: the best is chosen on the data it is judged on. The report's table lists all four variants per tier
  (median and CI upper, against live and against the whole mesh) with the best marked, so the other three are visible.
- The flow: `summary` decides by `GATE_SPEC` (four criteria, quantifier every tier, 3 tiers). The quick run writes its
  rates and ends INCOMPLETE ("never a verdict"); the full run decides.

## Host work counted (2026-11-18 fix, the plan's record)

The gate's frame time must hold every cost of the method. Before this fix the tool timed only the GPU (one timer query
around the pass), so the host's zone test, cell lookup, cost choice and program lookup sat outside the number.

Rule (one sentence, the rule of idea 145 applied to every arm): the frame time of a view is the GPU time of the path
(cold and warm passes) or the host submit time, whichever is longer, plus the host decision time, both per frame.

The tool times the decisions apart: `Decide` runs the host side of each frame of a pass over `kDecideReps` (16) repeats,
each from the same saved host state, before the timed pass; then `Submit` runs only GL calls inside the timer query.
The decision time is therefore not inside the GPU query, but it is inside the flow's frame time. The clock's tick is
100 ns (`clock_tick_ns` in the header); the repeats average it.

| arm | host decision (counted, per frame) | host submit (inside the pass, counted) |
|---|---|---|
| whole | none | the whole-mesh draw call |
| live, live_b | program lookup (defines string and map) | cull dispatch, indirect draw, pyramid build |
| v1 | program lookup; network-run count | network binding, cull dispatch, indirect draw |
| v2 | zone test (`InsideBall`); program lookup on a network run | binding and cull on a network run; indirect draw |
| v3 | zone key and slot; slot check; on a miss: cell-centre camera and program lookup | cull from the cell centre on a miss; indirect draw of the slot |
| v4 (model or exact) | zone key and slot; hit or miss; verify sample; pyramid choice; program lookup; cache update | pyramid if chosen; binding; uniforms; cull; indirect draw |
| v4_hit (pre-check) | as v4 with one fixed key | as v4 |

The model-or-exact choice of V4 is made once at start-up (calibration, untimed) and is fixed afterwards, so it has no
per-frame cost. Start-up, the priming frame, the hole audit and the camera path are untimed.

Probe (2026-11-18, T100k_1, 6 held-out views, 64-frame paths, untrained stand-in weights for v1 to v3: the host numbers
are the real decision code, the network arms' GPU numbers are not the trained network's): the host decision is about
20 ns for the whole mesh, 200 ns for the live culls, 280 ns for v1, 80 to 125 ns for v2 and v3, 230 ns for v4. The
submit is 70 to 225 ns. Against frames of 13 to 45 microseconds this moves the frames by 0.2 to 1.3 %, and no arm's
ranking against the whole mesh changes (v2 about 5 % below the whole mesh before and after; v3 about 27 % below before,
26 % after).

Next step toward the owner's "the CPU only starts the frame" (not done here): move V2's zone test and V3's cell lookup
into the cull compute shader. The camera eye goes in a uniform; the stored eye and the cell keys live in GPU buffers; the
decision to run the network is written into the indirect command count. V3's miss would still be a host decision (which
list to fill) unless the table fill is also GPU-side, which is a redesign (a miss list read by the next frame) and is
not part of this fix. Each step then needs its own host count again.


## Back-face snapping margin (2026-11-18 labels fix)

Symptom: the full run stopped in the labels stage on T100k_2: "an exact test hides 2 (pose, part) rows that have
pixels". Rows (pose 143, part 1693) and (pose 911, part 1863), one pixel each; the frustum and pyramid tests passed,
the back-face test failed. Idea 160 uses the same tool and stopped the same way.

Cause (found with the labels mode, a temporary diagnostic, removed afterwards):
- Pose 143, part 1693: the part holds zero-area triangles (cross product exactly 0). The normal cone left them out
  (no normal), and the GPU rasterizes them with an undefined screen facing after vertex snapping.
- Pose 911, part 1863: no triangle faces the camera by its own normal in double precision. Two thin triangles
  (sin of the angle 0.0014, screen area about 0.01 px^2) are 1.5 degrees past edge-on; the rasterizer's 1/256 px
  vertex grid flips their screen facing.

Rule (conservative by construction, no tuned epsilon): a part is back-face culled only if every triangle faces away by
more than the snapping error. With f the focal length in pixels, perimeter P and area A of a triangle, and d its
distance from the eye, the facing cosine must exceed sqrt(2)/512 * P * d / (A * f): a vertex moves at most one 1/256 px
step per coordinate (truncation, the worst case), so the screen area is off by at most P * sqrt(2)/512 px.

Implementation: each part stores K = max perimeter / area over its triangles (field `perimPerArea`, formerly `pad`).
A part with a zero-area triangle has no usable cone (cone.w = -2): never culled. The test is
`least > margin * K * (dist + r)^2`, least = the least n.(x - eye) over the part's sphere, margin = sqrt(2)/512 / f,
f = min(P00 W/2, P11 H/2) (uniform `bfMargin`, set per camera). One function in cull.comp and one in x149_math.hpp:
the live baseline, V4's exact path, its verification sample, the labels and the self-check all use it.

Effect (labels on the nine meshes, training and held-out views): rows where an exact test hides a part with pixels: 0
on every mesh. The baseline keeps more parts (all three exact tests): T100k_1 held-out 77.9 % -> 92.8 %, T100k_2 held-out
71.0 % -> 78.5 %. Thin and degenerate parts are now kept. Not timed: no timed run in this wave.

## Execution log

- 2026-11-18 (tools/runq/record_verdict.py): full run PASS 3/3: pooled A/A ratio 0.9997-1.0003. Hardware record VALID. owner_decisions item 134.
- 2026-11-18 (tools/runq/record_verdict.py): full run PASS 3/3: pooled A/A ratio 0.9997-1.0002. Hardware record INVALID: measured under foreign load (load samples #19, 35 over the 8 % limit (8.4-38.1 %, during stage timing); worst sample during #19 38.1 % at 2026-11-19T03:39:04Z: git 532.4 % of a core, GitHubDesktop 29.4 % of a core, GitHubDesktop 28.7 % of a core). owner_decisions item 141.
- 2026-11-19 (tools/runq/record_verdict.py): full run PASS 3/3: pooled A/A ratio 0.9996-0.9999. Hardware record VALID. owner_decisions item 152.
