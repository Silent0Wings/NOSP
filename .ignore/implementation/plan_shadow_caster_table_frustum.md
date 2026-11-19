# Plan: shadow casters from a pose table AND the light frustum (idea 146, idea 109's fixed variant)

**Plan Status:** BUILT 2026-11-17; REBUILT 2026-11-18 (the box-tree arm, a four-criteria gate, the estimate stage; tests pass, tool pinned); NOT RUN (no quick run, no full run, nothing timed). The gate in section 2 is the text declared 2026-11-17, plus the owner's confirmation of 2026-11-18. Backlog: `shadow-caster-table-frustum`. Folder: `playground/146_shadow_caster_table_frustum/`.

**Lineage:** a variant of idea 109 (`playground/109_shadow_caster_culling/`, FAIL 0/3, audit DROP). Not a root. Idea 109 is not edited and not re-run; its recorded outputs are read and pinned.

## 1. Why idea 109 failed, and what this variant changes

Idea 109's audit (`playground/_output/109_shadow_caster_culling/full/failure_audit.md`, owner_decisions item 109):

| Idea 109's fault | This variant |
|---|---|
| The learned keep list was never intersected with the light frustum; 4-33 % of the drawn groups lay outside it. | The final keep list is always (the table's answer) AND (the light-frustum test). It is so by construction in the tool (`PickTable` tests every listed group's box against the frustum) and the flow checks the groups that were drawn, bit for bit. |
| 512 training light poses per mesh (461 after the split). | 8192 training light poses per mesh and seed (4096 directions x 2 shells): about 16 per table cell. |
| A network (5 inputs, 3 x 256) ran in Python ONNX Runtime on the CPU, FP32. | No network. A precomputed table over light poses, read natively: one cell index from a few float operations, then the cell's group list. |
| Inference cost was not in the gate; with it counted the network lost (T500k_1: frustum pass 49.9 us, saving 13.6 us, inference 26.9 us). | The gate's quantity is the frame cost: GPU pass + CPU decision + CPU hand-off, per frame, for BOTH arms, measured natively in the same rounds. |
| No check of the room before the long stages. | A room pre-check (stage 3) times the oracle against the frustum first and ends the run INCOMPLETE when a tier has under 2 % of room. |

The oracle shows room in counts (it keeps 8.5-26.6 % of the groups against the frustum's 44.6-78.0 %); whether that is room in time, with the decision counted, is what the pre-check measures.

The owner's four failure sources, answered: (1) model fit: a table of measured labels needs no fit; its only error is the cell size, reported as holes; (2) data density: 16 times idea 109's poses, and the held-out hit rate is reported; (3) inference format: native lookup, no Python, no ONNX; (4) CPU inference for GPU work, hand-off: the decision output is two small arrays read by one `glMultiDrawArrays`; nothing is uploaded per frame, and the call's CPU time is counted.

## 2. Gate (declared 2026-11-17, before any run; box-tree baseline confirmed by the owner 2026-11-18)

> for every size tier of idea 95 where a mesh applies (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 109's held-out light poses (split_light_poses, seed 20261114, 64 directions at distance shells 1.25 and 1.75 times the mesh's bounding radius R about its rig centre, field of view 30 degrees), taking each mesh's worst of 3 seeds (a seed draws the training light poses its table is built from): the median over the tier's meshes of the pooled sum over light poses of the frame cost of the shadow-map pass with the pose table (the cell of the light position in a precomputed table lists the groups that own a shadow texel from any training pose of the cell; each listed group's box is tested against the light frustum, so the kept list is the table's answer AND the light frustum's; an empty cell or a pose outside the table runs the light-frustum test alone) / the same sum for light-frustum culling (every group's box tested exactly against the light's view frustum at the pose, the usual engine technique for shadow casters) < 1, and the same ratio against the box-tree light-frustum culling (the light frustum's test walked over a bounding-volume hierarchy of the group boxes, built once per mesh, keeping the same groups as the flat test) < 1, and the upper end of each ratio's 95 % bootstrap CI over whole light directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. The frame cost of a pose counts everything on both sides: the GPU time of one depth-only pass drawing the kept groups as merged ranges of one resident vertex buffer with one multi-draw call, plus the CPU time of the whole decision (the frustum planes, the table lookup, the box tests, merging the kept groups into ranges) and the CPU time of handing the ranges to the GPU (the multi-draw call), all measured natively in the same rounds; no network runs on either side. Per tier, a pooled A/A control (the whole mesh drawn from two uploads, in the same rounds) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, if the renderer is not the RTX 3080, if a table changes nothing beyond the light frustum on a mesh and seed, or if the room pre-check (the frame cost of the exact visible groups, the oracle, against the light frustum's, timed before the long stages) finds under 2 % of room in a tier, the verdict is INCOMPLETE. A PASS is unearned, and recorded with the PASS verdict kept, when a one-cell table (the same groups for every pose, tested against the light frustum) is at least as fast as the pose table. The light-visible groups the table drops on the held-out poses (holes), the table's hit rate, the kept shares, the oracle and the split of the frame cost are reported only, never a reason to stop the run.

DECLARED: confirmed by the owner 2026-11-18 (multiple choice): the table must beat the flat and the box-tree frustum baselines.

Decided by `GateSpec`: every `tier`, minimum 3 units; four criteria: `median_ratio_vs_frustum < 1` and `ci_upper_vs_frustum < 1` (against the flat frustum), `median_ratio_vs_frustum_tree < 1` and `ci_upper_vs_frustum_tree < 1` (against the box-tree frustum, the arm `frustum_tree`). The reports give table / flat, table / tree and tree / flat per tier. Not model-scored: the gated arm is a table of measured labels (the table files' sha256 are still recorded in the verdict's provenance).

INCOMPLETE (never a verdict), from the gate sentence: the pooled A/A control outside its limits; a tier with fewer than 3 meshes; a renderer that is not the RTX 3080; no AC power; a table that changes nothing beyond the light frustum on a mesh and seed (or that no held-out pose hits); the room pre-check under 2 % in a tier; idea 109's baseline guard (the frustum must keep at most 90 % of the groups per shell, 95 % on shell 1.75, owner decision item 40e), read in the room stage.

Reported, never gated, never a reason to stop: the holes on the held-out poses (owner: holes are not a pass/fail criterion), the hit rate, the kept shares of the frustum, the oracle and the table, the oracle's and the one-cell table's frame cost, the GPU-only ratio (what idea 109 gated), the split of the frame cost, the decision time's p95.

Unearned: a PASS in a tier where the one-cell table (the constant ablation: the same groups for every pose, tested against the frustum) is at least as fast as the pose table stays a PASS in the decision and is recorded UNEARNED in the note and in `gate_summary.md` (idea 109's rule, owner round 51 item 8).

## 3. Design

### 3.1 Reused from idea 109 (read, pinned by sha256, never re-run)

- Meshes, tiers, rig centres, mesh arguments, the bounding radius R, the group count: idea 109's `state.json` (full and quick).
- Per mesh: the triangle-to-group map (`03_tree/<mesh>/groups_group_of.bin`, idea 79's groups), the group boxes (`groups_boxes.bin`), the held-out light poses (`04_poses/<mesh>/heldout_lights.csv`: seed 20261114, 64 directions x shells 1.25 R and 1.75 R, field of view 30 degrees) and the held-out labels (`05_labels/<mesh>/labels_heldout_visible.bin`).
- Idea 109's core module, loaded by path: `frustum_keep_mask`, `split_light_poses`, `baseline_reasons`, `shell_keep_limit`, `renderer_problem`.
- Idea 109's seeds 4242, 9001, 31337 (quick: 1337), its draw recipe (64 frames per slot, 5 warm-up rounds, 20 timed rounds, order seed 20261309), its A/A limits, its statistics (idea 93's pooled median and control, idea 56's draws, idea 73's CI constants, through idea 96's flow loaded by path).

### 3.2 The table (`scripts/shadow_table_core.py`, `cpp/src/x146_table.hpp`)

- Cell of a light position: the shell bin of |light - rig| / R (edges 1.0, 1.5, 2.0: two bins, one per light shell), then the octahedral map of the direction onto a 16 x 16 grid. 512 cells per mesh.
- Per cell with at least 4 training poses: the ascending list of the groups that own a shadow texel from ANY training pose of the cell (a conservative union). A thinner cell stays empty and is a miss.
- A seed draws the training poses: idea 109's `split_light_poses` with 4096 directions per shell and the seed as its rotation. Three seeds, three tables per mesh; the gate takes each mesh's worst.
- File `X146TBL1` (layout in `x146_table.hpp`); written by the flow, parsed and checked by the tool. A T500k table is at most a few megabytes.
- The cells the table is built from come from the tool (`--mode cells`, the function the draw's lookup runs), so the table and the lookup cannot disagree; the numpy mirror `cell_of` is cross-checked against it.

### 3.3 The per-frame decision (native, `x146_table.hpp`)

- Baseline `PickFrustum`: the frustum's six planes once, every group's box against them (idea 109's exact test, the same float operations), the kept groups merged into vertex ranges.
- Ours `PickTable`: the planes, the cell lookup, then only the boxes of the groups the cell lists, merged into ranges. Final list = table AND frustum.
- Both use the same box test and the same merge; the table arm simply tests fewer boxes on a hit.

### 3.4 The miss path: the light frustum alone (no network)

A pose outside the shells or in an empty cell runs exactly `PickFrustum`. Chosen over a small INT8 or FP16 network because: (a) a miss then costs what the baseline costs, so a miss can never lose; (b) idea 109 showed a network's inference (26.9 us) eats more than the pass saves (13.6 us), and a miss-only network would still need labels, a threshold and a hole budget; (c) with 16 training poses per cell the expected held-out hit rate is near 100 %, so the miss path carries almost no weight; the hit rate is reported. A network for misses is not built and not reported; if the measured hit rate is low, more poses or coarser cells are the first fix.

### 3.5 The tool `nosp_x146_shadow_table` (`cpp/`, built into `build-variants/x146`)

- `--self-check` (no window): the frustum cases of idea 109, `BoxInside` against idea 109's reference test on 48000 random boxes, the table file round trip and its refusals, known cells, hit = list AND frustum, miss = frustum, the range merge, the mesh sort, the order rule.
- `--mode cells` (no window): the cell of every light row.
- `--mode labels`: idea 109's label definition (a depth prepass, one samples-passed query per group), on one resident buffer.
- `--mode draw`: one resident vertex buffer in group order (a second upload for `full_b`). Per light pose and arm, a timed slot is two phases of 64 frames: the decisions on the CPU (`steady_clock`), then 64 depth-only passes, each one `glMultiDrawArrays` over the ranges, inside one `GL_TIME_ELAPSED` query, with the CPU time of the calls as the hand-off. The phases are apart so the GPU query never holds a decision. Arms: `full`, `full_b`, `frustum`, `table:PATH`, `mask:PATH`. Output: `PREFIX_shadow.csv` (per-frame ns: GPU median and min, decision median and p95, hand-off median; ranges, hit, cell) and `PREFIX_keep_<arm>.bin` (what was drawn).

- `frustum_tree` (added 2026-11-18): the baseline's test walked over a box hierarchy, built ONCE per mesh at setup
  (`BuildBoxTree`: a binary tree, each node split at the median of its groups' box centres on the axis of largest spread,
  leaves of 4 groups). A node whose box fails a plane is dropped with its groups; a node whose box passes every plane keeps
  its groups with no test below it; other leaves test their own boxes with the same six-plane test. The kept groups are
  sorted and merged into ranges as the flat loop's are. Groups with inverted boxes are kept in a small list tested alone
  (`loose`), so the walk is exact for any box. It is timed in the same harness, rounds, warm-up and draw path as `frustum`.
  Its exactness is asserted three ways: the self-check (random frusta, 3000 random boxes including inverted ones), the
  untimed `--mode trees` on every held-out pose of every mesh (the flow's tool stage), and the draw mode on every pose it draws.
- `--mode trees` (added 2026-11-18): no window, not timed. The box tree against the flat loop on every light pose of one
  mesh; prints `equals the flat loop on N poses, differs on M`.
- `--mode labels` and `--mode draw` print their timed loop (`loop_seconds`, poses, pairs or slots) for the estimate stage.

### 3.6 The flow (`scripts/run_flow.py`)

`source` (pins, idea 109's records) -> `tool` (pin, self-check, the box tree against the flat loop on every held-out pose) -> `room` (pre-check: the baseline guard printed per mesh with its margin first, then `full`, `full_b`, `frustum`, `frustum_tree`, `oracle`, 5 rounds; room per tier; the box tree's room reported) -> `estimate` (full run: the labels and draw time scaled from the quick run's timed loops; stops the full run when there is none) -> `poses` (training poses per seed) -> `labels` (held-out labels re-made and compared with idea 109's, at least 99.9 % equal; training labels per seed; the timed loops summed) -> `table` (cells, table files, expected held-out answer = table AND frustum, hit rate, holes, the one-cell table) -> `draw` (all arms, 20 rounds; the groups each table arm drew must equal the expected answer; the box tree must draw the flat frustum's groups) -> `score` (pooled A/A; four gate criteria: table / flat and table / box tree, median and CI upper, plus the reported tree / flat) -> `summary` (GateSpec with four criteria, `gate_summary.md`).

Frame cost of a pose = GPU ns of the pass + CPU ns of the decision + CPU ns of the hand-off, per frame (`frame_cost`). The sum is the conservative reading (a pipelined frame overlaps CPU and GPU); it is the same for both arms.

## 4. Budget (estimates, nothing measured)

- Quick (changed 2026-11-18): ONE real tier mesh, T100k_1 of idea 109's full run (1464 groups; the same OBJ, group map, boxes, held-out labels), 16 held-out directions per shell (32 poses), 1 seed, 512 training poses, 12 timed rounds after 5 warm-up, 64 frames per slot; A/A pair timed side by side, order alternating (idea 148's paired order). Planned about 0.6 min (planning rates, printed at start); the quick run measures it. The retired quick pair was a toy mesh of about 1,160 triangles (a frame of about a microsecond).
- Full, from the 2026-11-18 audit (planning figures, not measured): labels about 42 minutes on the RTX 3080 for about 221,000
  poses, which is about 840 million group queries (34,029 groups over the 9 meshes, one query and one draw call each, plus one
  depth prepass per pose); draw about 10 minutes (9 arms, 25 timed rounds of 64 frames per slot, 128 held-out poses per mesh);
  room about 3 minutes; tables about 3 minutes. Total about 1 hour, on the RTX 3080 laptop, AC power.
- Labels above 30 minutes: the reason is the per-group call count and one GL drain per pose, not the GPU. Batching the
  readbacks or a single id-buffer pass would change the labels; they must agree with idea 109's (checked at 99.9 %), so this
  is not changed here.
- The estimate stage (added 2026-11-18) makes this a figure, not a guess: it scales the labels by the quick run's timed loop
  per unit (pose x (group + 1)), and the draw by the quick run's timed loop per slot (a lower bound, since the scale ignores the
  mesh's triangle count). It needs a quick run made with this tool; until then a full run does not start, and says so.

## 5. Limits

- Synthetic light poses on two distance shells; the table covers those shells. Real light paths are not used.
- The table is built per mesh and per light set-up; a changed mesh needs new labels and a new table (minutes).
- Both frustum baselines are simple: a flat loop over the group boxes, and a median-split box tree built once per mesh. An engine's tuned hierarchy would be a harder baseline; the table must beat both as they are. The table must beat both (the owner's confirmation, 2026-11-18).
- Each timed slot repeats one pose 64 times (hot caches); a light that changes cell every frame pays more for the lookup.
- Holes are reported only. A hole is a missing shadow caster.
- Not verified without a run: the draw mode end to end (its timing loop and its keep files), the hit rate, the room, every number.

## 6. Execution log

2026-11-17 (builder, build only): an earlier builder left `cpp/src/x146_gl.cpp`, `x146_gl.hpp` and `x146_table.hpp`; kept (sound), the pick functions renamed from Decide* to Pick*. Added the tool's main file, CMake and build script; built into `build-variants/x146` and pinned; `--self-check` ok. The labels mode was smoke-tested on idea 109's quick mesh into a scratch folder (128 poses, 29 groups, 1.3 s): byte-identical to idea 109's recorded held-out labels. Core module, flow, config (38 input pins), tests and launcher written; tests pass; static integrity check OK. No flow run, no timing, no training data collected.

2026-11-18 (builder, build and check only; no flow run, no timed run): the owner confirmed the box-tree baseline (multiple choice):
the table must beat the flat and the box-tree frustum baselines. Added `frustum_tree` (the box tree, `PickTree`, built once per
mesh), the untimed `--mode trees`, the four gate criteria (table / flat and table / box tree, median and CI upper), the
estimate stage, the baseline-guard margins printed at the start of the room stage, and the timed-loop lines. Found and fixed
while testing: inverted boxes (an index with no triangles) cannot sit in a node's union box, so they are tested alone; a
test aliased its output buffers onto the scene's arrays. Tool rebuilt (pin in the config); self-check ok; tests pass; the tree
equals the flat loop on every held-out pose of the quick mesh and of T100k_1, T250k_3 and T500k_2 (`--mode trees`).

2026-11-18 (quick mode fix): the quick run read idea 109's quick pair (a toy mesh; the A/A control failed at 0.44 % half-width). Quick now times T100k_1 from idea 109's full run with the paired A/A order; the tool rebuilt and pinned (`tool_sha256` 6b094e9b...). The gate is unchanged. Not run: no quick or full run has been made with this version.
- 2026-11-18 (tools/runq/record_verdict.py): full run PASS 3/3: median_ratio_vs_frustum 0.5133 at T100k, 0.3268 at tree_T100k, 0.4931 at T250k, 0.2919 at tree_T250k, 0.4535 at T500k, 0.1901 at tree_T500k; ci_upper_vs_frustum 0.5478 at T100k, 0.3462 at tree_T100k, 0.5195 at T250k, 0.3069 at tree_T250k, 0.4672 at T500k, 0.1966 at tree_T500k; median_ratio_vs_frustum_tree 0.3268 at T100k, 0.2919 at T250k, 0.1901 at T500k; ci_upper_vs_frustum_tree 0.3462 at T100k, 0.3069 at T250k, 0.1966 at T500k; pooled A/A ratio 1.0000-1.0001, half-width 0.0001266-0.0001552. Hardware record VALID. owner_decisions item 136.
