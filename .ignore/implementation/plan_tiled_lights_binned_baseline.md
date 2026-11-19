# Plan: idea 140's tile light lists against a binned baseline, with a table that covers the views (idea 148)

**Plan Status:** IMPLEMENTED 2026-11-17 (owner request), implementation only: the tool is built and pinned, its self-check and the unit tests pass; nothing is run, timed or measured. Folder: `playground/148_tiled_lights_binned_baseline/`. Variant of idea 140 (parent), not a root. The gate in section 2 is declared here before any run and is the owner's to confirm.

## 1. Why

Idea 140 (`playground/140_tiled_light_lists_counted/`) PASSED by the rule (3/3 on the gate copied from idea 106, ratios 0.386 / 0.399 / 0.403), but its audit says DROP:

- inference counted: FP32 179 us, INT8 118 us against the 61 us exact build (counted ratios 3.35 to 3.41 and 2.45); the small 7-32-128 AVX2 network 1.03 to 1.05;
- its 288-mask table served 5 to 18 % of the views and fell back to exact on the rest (0.93 to 0.97, CI upper 1.013 at T250k);
- the exact baseline is brute force (every light x every tile), weaker than what an engine uses.

Idea 148 asks the question again with both ends fixed: (A) how much room is left over a strong classical baseline, and (B) does a table that really covers the views beat that baseline with everything counted.

## 2. Gate (declared 2026-11-17, before any run; the owner's to confirm)

> for every size tier of idea 95 (T100k, T250k, T500k), on each of idea 96's 9 merged meshes with idea 106's synthetic light set (128 point lights), on that mesh's held-out far cap views with idea 106's seeded per-view light offsets (the scenes, lights, views and offsets idea 140 ran, read from its recorded run and pinned): the median over the tier's meshes of the pooled sum over views of the CPU time per view of the table arm (the pose key of the view, then the cell's conservative per-tile light lists copied to the hand-off buffers; on a miss the binned build; then the upload of the tile grid and the light index list to two GL buffers) / the same of the binned build (the view's boundary planes, every light tested against them, the per-tile lists from column and row bit sets, the same upload; its own time counted) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, and the table arm misses no (tile, light) pair of the exact lists on any held-out view of the tier. The table has no seed (one per mesh); the second arm (a miss runs idea 140's small native network) takes each mesh's worst of 3 seeds and is reported, never gated. Per tier, a pooled A/A control (the binned build timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, if the renderer is not the RTX 3080, if the table serves fewer than half of a tier's held-out views, or if a table passes its memory limit, the verdict is INCOMPLETE, recorded BLOCKED. A pre-check runs first: the brute-force build (idea 140's baseline), the binned build and an oracle (the finished lists only copied and uploaded) are timed on the same views; if the room, 1 - oracle / binned pooled per tier, is under 2 % in any tier, the flow ends INCOMPLETE with that reading. A PASS is recorded unearned when a tier's table lists hold more than 10 % more pairs than the exact lists (the shading of the extra pairs is not timed), or when its table arm, timed as single calls with the cell evicted from the CPU cache before each call, is not faster than the binned build timed as single calls. The hit rate, the table memory, the list growth, the phases, the brute-force ratio and the second arm are reported only.

`GateSpec`: every `tier`, criteria `median_ratio_vs_binned < 1`, `ci_upper_vs_binned < 1`, `missed_pairs <= 0`, minimum 3 units, `model_scored=False` (the gated arm is a table built by geometry, not a trained model). The code text is `binned_core.GATE`; a test checks that the config thresholds equal the sentence's.

Choices the owner may want to change (each is one config value or one sentence):

1. The room limit applies to **any** tier (the gate needs every tier, so one tier without room already rules a PASS out).
2. The table has no seed, so "worst seed" applies to the second arm only.
3. Shading is not timed (idea 140 did not time it). Instead: list growth reported, PASS above 10 % growth recorded unearned.
4. The upload is the CPU time of two `glBufferSubData` calls, in every unit, including the oracle.
5. "Covers the views" = serves at least half of a tier's held-out views; under that the run is BLOCKED.

Settings: seeds 1337, 2024, 7 (idea 140's), warm-up 5, repeats 20, 256 calls per sample (`inner`; idea 140 used 64, the units here are much shorter), 16 profile calls, order seed 20261117, CI as idea 73 (10000 resamples, seed 20261109, 95 %).

## 3. Design

### 3.1 Reuse (read-only; nothing of another idea is edited)

- Idea 140's finished run of the same mode (`playground/_output/140_tiled_light_lists_counted/{full,quick}/state.json`, pinned): idea 106's scene as idea 140 recorded it (per mesh: lights, held-out and training cameras and per-view offsets, rig centre, region radius, tier, cap rows, direction ids) and idea 140's small networks (`04_export/<mesh>/small_seedS.mlp`), thresholds and trained range. 72 files pinned for the full run, 6 for the quick run. Idea 140 is never re-run.
- Idea 106's flow loaded by path for the statistics every later idea uses: idea 93's pooled statistic (`P`), idea 56's draws (`K`), idea 73's CI constants (`BAR`), idea 95's tiers (`Z`), idea 92's renderer and disk checks (`G`). Idea 106's core for its CSV header and row checks, its reference tile test and `CAP_Y_MAX`.
- Compiled by path into the tool: idea 106's `x106_tiles.cpp` (MakeView, BuildFrusta, CullBaseline, ListHash), idea 140's `x140_infer.cpp` (the native MLP; it also holds idea 140's ONNX Runtime runner, so the DLL is linked, never used), idea 97's `x97_gl_timer.cpp` (GlString), `src/tools/PowerStatusWin.cpp`. All ten source files are pinned.

### 3.2 Part A: the binned build (`x148_binned`)

- The tile test is idea 106's (four side planes through the eye, sphere test, no near or far plane). Column i's tiles share the planes x[i], x[i + 1]; row j's tiles share y[j], y[j + 1]. So a light's tile set is (its columns) x (its rows).
- `BuildPlanes`: 17 + 17 unit normals per view. `BinnedLists`: lights to arrays (d = centre - eye, r), per plane the two comparisons n.d >= -r and n.d <= r over all lights (AVX2, 8 lights per step; mul and add only, no FMA, so the sums are bit for bit the scalar path's and idea 106's `Dot`), column set i = ge[i] AND le[i + 1], row set likewise, tile (i, j) = column AND row, indices written by bit scan in increasing order.
- Output = the hand-off format: `grid` (uint32 offset, count per tile) and `idx` (uint16 light indices, tile-major).
- Brute force = idea 106's `CullBaseline` on frusta materialised from the same planes, so the two lists are equal pair for pair. The tool checks this on every timed view (a difference is exit 1). Idea 106's own frusta (normals from each tile's corner rays) can differ in the last bit; the differing pairs are counted and reported (`x106_diff_pairs`; 0 in the self-check).
- Oracle = `CopyLists`: the finished lists copied to the hand-off buffers.
- Depth bins / clustered slices: not built (idea 106's test has no depth planes; adding them would change the reference lists).

### 3.3 Part B: the pose table

- Key (`PoseKey`, mirrored by `binned_core.pose_key`): u = unit(eye - ball) -> cube-map cell (idea 140's formula); logr = log(|eye - ball| / region radius) -> band in [lo, hi]; the view axis about -u in the tangent frame (t1 = unit(worldUp x u), t2 = u x t1), scaled to region radii at the ball (a, b) -> cells over [-amax, amax]. `ball` is the light set centre of the view (rig centre + the view's offset). Ranges per mesh from its training views (log margin 0.02, shift margin 5 %). Miss: outside a range, at a pole, another field of view, an empty cell.
- These five numbers fix every light's camera-space position (world up is fixed), so one cell = one small set of relative poses.
- Value (`FillTable`, tool `--mode fill`): for each cell, the lights' camera-space positions at the centre pose; over a lattice of poses of the cell (3 per axis, corners included: 243 poses) the largest |k d_s - d_c| + max(0, k r - r) per light, k = |e_c| / |e_s| (the test is scale free, so poses are compared at the centre's eye distance; this keeps a distance band from growing the radius by the whole depth change). Radius growth = 1.1 x that + 0.001 region radii. Lists = binned build in camera space with the grown radii. Stored per cell: uint16 count per tile + uint16 indices.
- Why conservative: a plane test is 1-Lipschitz in the light position, so any pose whose light stays within the growth of the centre position cannot keep a pair the cell drops. The bound is the lattice maximum (times 1.1), not a proof over the continuum; the missed pairs are counted on the held-out views and gated at zero. Self-check: 0 missed on 4000 random poses.
- Cells whose every lattice direction is above idea 106's cap (y > 0.7) stay empty; cells holding a pole stay empty.
- Size: default 8 per side x 6 bands x 6 x 6 = 82 944 cells, limit 512 MB per mesh; quick 4 x 3 x 4 x 4 = 4 608 cells. A table over its limit ends the run INCOMPLETE. The table file is deleted after its mesh is timed (`keep_table_files` false); its sha256, bytes and fill seconds are recorded.
- Lookup (`TableLists`): prefix sum of the 256 counts into the grid, one copy of the indices.
- Second arm (`table_net_seedS`): on a miss inside the network's trained range, idea 140's small MLP (FP32, AVX2 + FMA) runs and only the pairs with logit >= its calibrated threshold are tested; else the binned build. Not conservative; its missed pairs are reported. INT8 and FP16 native variants are NOT built (open item).

### 3.4 The timed pass (tool `nosp_x148_binned_light_lists --mode time`)

- Per held-out view: lights moved by the view's offset (untimed), the exact lists (untimed), the brute-force equality check, then every unit's untimed counts (kept, missed, extra, hash, path, key, upload bytes), then the gated rounds (idea 80's order rule, warm-up dropped, `inner` calls per sample, per-call median), then the profile pass (lookup / build / upload stamps; single calls; single calls with the table cell evicted by `clflush` first).
- Units: `brute` (pre-check only), `binned`, `binned_b`, `oracle`, `table`, `table_net_seedS`.
- Every call ends with the upload of grid and indices (`rlUpdateVertexBuffer`, i.e. `glBufferSubData`) unless `--upload none`.
- No allocation in the timed body.

### 3.5 Flow stages

`source` (pins, idea 140's run) -> `tool` (pin, self-check) -> `precheck` (brute, binned, binned_b, oracle; room per tier; INCOMPLETE under 2 % or on a failed A/A) -> `time` (per mesh: fill, then the timed run) -> `verify` (tool keys vs Python keys; profile vs gated) -> `score` (A/A, gate statistic, hits, memory, growth, missed pairs, cold ratio, second arm; BLOCKED rules) -> `summary` (GateSpec, `gate_summary.md`).

### 3.6 Inference-speed pass (the four failure sources)

- Wrong model for the data: the gated arm has no model. The list is a pure function of the pose; a table by geometry replaces the learned predictor.
- Thin data: none needed; every cell of the range is filled exactly.
- Slow inference format: native C++ lookup, O(1), no Python, no runtime session on the timed path.
- CPU inference for GPU work: the baseline itself is CPU work (list build), so CPU against CPU is the fair match; the upload is counted on both sides.
- Fallbacks: binned build on a miss (default); small native network as a reported second arm. Lookup, miss path and upload are inside the timed number; phases are split in the profile pass.

## 4. Verified without a run / not verified

Verified (2026-11-17): the tool compiles (`cpp/build_tool.bat`, MSVC, /W4 clean); `--self-check` passes (binned = brute force on 10 862 400 random pairs, AVX2 = scalar, 0 pairs differ from idea 106's own frusta, table conservative on 4000 random poses, file round trip, learned miss path, order rule); 19 unit tests pass; the static integrity check is OK; all pins are filled and current.

NOT verified (needs a run): the tool's `--mode time` (hidden window, GL buffers, the upload calls, the profile and cold passes) has never been executed; the A/A control at these short unit times (about 1 to 3 us expected) may fail and end the run INCOMPLETE; the default table's memory, list growth and hit rate on the real scenes are estimates (about 200 MB per mesh; growth possibly several times the exact lists, which would make a PASS unearned).

## 5. Run estimates

- Quick: about 1 to 2 minutes (one mesh, pre-check with brute force about 15 s, small table, 3 rounds).
- Full: about 25 to 35 minutes (pre-check about 7 minutes: 9 meshes, brute force 61 us x 256 calls x 25 rounds x 108 views; fill about 30 s per mesh; timed pass under 1 minute per mesh), plus cooldowns.

## 6. Open items

- Owner: confirm the gate (section 2) and the five choices under it.
- Main session: catalog entry (id 148, family culling, one-line starting "Idea 140's ..."), lineage graph, `todo.md` and `queue.md`; quick run, then the full run as a high-priority todo.
- Not built: INT8 / FP16 variants of the native network (second arm); a depth-sliced baseline; a timed shading pass.

## Execution log

- 2026-11-18 (tools/runq/record_verdict.py): full run INCOMPLETE, BLOCKED (T100k: the table serves 33.02 % of the held-out views, under 50 % (it does not cover the views)): room 0.7336 at T100k, 1.9815 at us_T100k, 0.7344 at T250k, 2.0090 at us_T250k, 0.7332 at T500k, 2.0256 at us_T500k; brute_vs_binned 22.94 at T100k, 22.63 at T250k, 22.88 at T500k; pooled A/A ratio 1.0002-1.0004, half-width 0.0011-0.0013. Hardware record VALID. owner_decisions item 132.
