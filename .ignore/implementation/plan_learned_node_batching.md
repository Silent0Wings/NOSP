# Plan: learned batching of tree nodes per camera region (idea 110)

**Plan Status:** DONE 2026-11-14: BLOCKED 2026-11-14 before any run (owner, multiple choice: record BLOCKED instead of a 4th pass). Third audit: NEEDS REDESIGN; at a realistic draw-call cost the root cut (one batch for the whole mesh) is best on most meshes, so the network has little or nothing to choose and a run would most likely end an honest FAIL; open 4th-pass items (shell index, unearned verdict kept, 5 % qualification margin) were not applied. Was REDESIGNED 2026-11-13 (owner round 51, item 5: a baseline that does real work, the network-must-decide guard, a constant ablation reported, a real way for the learned arm to win). The gate in section 2 is REDESIGNED and tagged [ambigious] [need revision]: the owner reads it before any run. Not built, not run. Backlog: `learned-node-batching` (speculative, untouched). Folder: `playground/110_learned_node_batching/`.

**Source:** the owner's line of 2026-11-13, "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X", with X = draw calls (batching). Picked from the assistant's list in `.ignore/ideas_spatial_x_picks_2026-11-13.md` (pick 5), "Learned batching of tree nodes per camera region", optimised for draw calls, uses camera views.

## 1. Why

Each draw call costs CPU time in the driver and a state change on the GPU. Engines batch the visible geometry of a spatial tree into a few draws, usually at a fixed tree depth. The cut that is best for one camera region (few visible groups in one place, many in another) is not the same everywhere. A network that reads the exact camera position predicts, per tree node, whether the node should be drawn as one batch from there, so batch sizes follow the view instead of a fixed level.

## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5, third redesign after the coordinator's second re-audit; [ambigious] [need revision])

Third redesign. The second re-audit found that under the plan's own model (a call costs 5000 triangles) the best fixed depth is 0 on all 9 meshes and the optimal cut is the root on 108 of 108 held-out views, so the baseline equals the depth-0 ablation and the guard blocks every run. The fix: the draw cost is fitted, not assumed. A calibration stage times the cuts of a grid of depths on a few training views and fits pass time = a draws + b triangles per mesh. The fitted cost chooses the labels and the depth of least cost. The gate covers only the far shells where, on the training views and before any training, the optimal cut costs less than the root. The baseline is the measured best of d-1, d and d+1 on the calibration views.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout) of those distance shells among 2, 4 and 8 on which, on the training views and before any training, the modelled cost of the optimal cut is below that of the root cut (the shells are recorded per mesh), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled frame cost on the RTX 3080 of the learned cut's draws / the pooled frame cost of the best fixed depth's draws < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. A draw is one draw call of one tree node (or leaf) and one synthetic material, and it draws every group under that node with that material, hidden groups included. The learned cut is the topmost node of the walk on the network's per-node keep probabilities (threshold 0.5) from the camera position. The cost of a draw is fitted per mesh on a few training views: the measured pass time is fitted as a draws + b triangles, and a call costs a / b triangles. The best fixed depth is the one of d-1, d and d+1 (d the depth of least fitted cost on the training views) with the least measured frame cost on the calibration views. The frame cost of a view, per pass, is the larger of its CPU submission time and its GPU time (the bound of an overlapped frame). Per tier, a pooled A/A control (the best fixed depth's draws timed twice, from two separate uploads) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. If no shell qualifies on a mesh, the run ends INCOMPLETE, recorded BLOCKED: no shell where a cut beats the root. A learned network whose output is the same on every view, that keeps or drops every node on every view, or whose cut is one constant depth's cut on every view ends the run INCOMPLETE, recorded BLOCKED, never PASS. A PASS is recorded as unearned, not as a verdict, if the best fixed depth is depth 0, or if the depth-0 cut (measured) or the leaf cut (modelled) is at least as fast as the worst seed of the learned cut on a tier. Depth 0 and the leaf cut are reported ablations. Hole shares, image quality and correctness are reported only.

Owner confirmation: pending (multiple choice, after the fable re-audit). No run is allowed until the owner has read this sentence.

## 3. Design (frozen interfaces for the workers)

### 3.1 Shared basis and synthetic content

- Meshes, poses and held-out views: idea 96's 9 merged meshes and their `cap_far_rows` (idea 89's cap_holdout), through idea 96's finished run, read, not re-run (`state.json`, pinned).
- Groups: idea 95's prepare `groups.csv` per mesh (pinned); the tree is idea 100's `build_tree` over them.
- Visibility: idea 100's label files of its finished run, pinned and named as idea 100 names them: `labels_train_visible.bin`, `train_rows.txt`, `labels_cap_visible.bin`, `cap_rows.txt` in each mesh's label folder (36 files for the full run, 4 for the quick run). The flow checks the pinned set equals the set idea 100's state record names. The label folder name (`04_labels`) is assumed; the check fails loudly if it differs.
- Synthetic material: each group gets a material id from `split_materials(G, 4, 20261110)`. A draw never mixes materials.
- Distance shells: a pose's shell is the index of the distance from the rig centre nearest to its distance (the rig distances of idea 96). The far shells are 2, 4 and 8.

### 3.2 The cost model, the fit and the cuts (pure, `scripts/learned_node_batching_core.py`)

- A cut is a set of stop nodes (a mask over the tree). Each stop node draws, per material with a visible group under it, every group of that material under it (hidden included).
- Calibration (stage `calibrate`): on 8 training views spread evenly over the training rows, the cuts of a grid of 8 depths from 0 to the leaves are timed by the tool (warm-up 2, 5 rounds, 64 passes per query). The tool's draw calls and kept triangles must equal the model's for every (view, depth) row (checked). The pass time of a row is the larger of its GPU and CPU medians. A least-squares fit of time = a draws + b triangles (no intercept) gives a and b; the call cost is rho = a / b triangles. The fit must have a > 0 and b > 0, else the run ends BLOCKED.
- Fitted cost of a cut = sum over its stop nodes and materials of (rho + triangles). Labels (`optimal_cut`): per training view, the cut of least fitted cost (bottom-up: a node stops or splits into its children's best; the topmost chosen stops form the cut).
- Best fixed depth d (stage `train`): the depth 0 .. max with least fitted cost summed over the training views (ties take the shallower depth).
- Shells (stage `train`, before any training): on the training views of each far shell, the fitted cost of the optimal cut against the root cut. A shell qualifies when the optimal cut is cheaper. The gate views are the held-out cap views of the qualifying shells. A mesh with no qualifying shell ends the run BLOCKED, with the numbers; `shells.json` holds them.
- Baseline (stage `near`): the measured frame cost of d-1, d and d+1 (those in range) on the same 8 calibration views, with the same timing as the calibration. The baseline is the measured best (the smaller depth on a tie).
- Ablations: `depth0` (the root cut; timed on the gate views) and `leaves` (one draw per visible group; modelled only).
- Learned cut (`learned_seedS`): the network gives `keep_prob` per pose and node (ONNX, input "camera" (batch, 5), output "keep_prob" (batch, N)). `walk_cut(prob, tau)`: a node with prob >= tau is a stop; leaves always stop; the cut is the topmost stops. tau = 0.5.
- The network is idea 100's `train_nodes.train_node_net` (its MLP, 3 hidden layers of 256, early stop on a tenth of the training poses), trained per mesh and per seed (1337, 2024, 7) on the optimal-cut labels of that mesh's training poses.
- Network-must-decide guard (`degenerate_reasons`): on every mesh and seed, the learned output must (i) differ across views, (ii) neither keep every node nor drop every node on every view, (iii) give a cut different from the baseline's cut on at least one view, and (iv) give a cut different from every constant depth's cut on at least one view. Any failure ends the run `Incomplete("BLOCKED: degenerate network ...")`.

### 3.3 The draw files (written by the flow, read by the tool)

- One int32 stream per arm and mesh, read as a whole: for each gate view in order, `ndraws`, then for each draw `count` followed by its `count` group indices. Each draw is one (stop node, material) with a visible group under it, listing every group of that material under the node.
- Timed arms on the gate views: `fixed` (the baseline), `fixed_b` (the same file, a separate upload: the A/A control), `depth0`, `learned_seedS` for S in 1337, 2024, 7. The `leaves` cut is modelled only.

### 3.4 The tool `nosp_x110_learned_node_batching` (C++, standalone; idea 92's draw recipe)

- Per view: each arm's draws are uploaded again, untimed, in a shuffled order. The uploaded triangles are the members of the draws in draw order (hidden included), so each draw is one contiguous vertex range.
- Each draw is one `rlDrawVertexArray` call on its range. The default shader is bound (`rlGetShaderIdDefault`), its `mvp` set and `colDiffuse` set to white after the batch flush, which unbinds the program (audit S0-2; the colour uniform is the S3 note: the image is discarded, the timing does not depend on it).
- Timed unit: one arm's whole set of draw calls, `--draws 64` passes inside ONE `GL_TIME_ELAPSED` query (idea 97's timer by path). The CPU time to submit the same calls is measured on the same span. Both are reported per pass.
- Order: idea 80's rule (no arm twice in a row, also across rounds), seed 20261310.
- The view column is the pose row from the view-row file (audit S1-3). The flow checks the timed rows are exactly the given rows.

### 3.5 The flow (`scripts/run_flow.py`)

- Stages in order: `source`, `tool`, `tree`, `calibrate`, `train` (the fitted cost, the baseline depth, the shells, then the networks), `near` (the measured baseline among d-1, d, d+1), `batches` (the draw files on the gate views; the guard; the modelled costs), `timing`, `score`, `summary`.
- Config `configs/learned_node_batching.json`: tau 0.5, 4 synthetic materials with seed 20261110, calibration of 8 views and 8 depths with 2 warm-up and 5 timed rounds, 64 draws per query, 5 warm-up and 20 timed rounds for the gate, order seed 20261310, idea 100's network settings, empty pins (36 full and 4 quick label files) and `tool_sha256`.
- Pure tests only in `tests/test_learned_node_batching.py`.

## 4. Cost estimate (for the owner; a full run must fit about 6 hours)

- Labels and trees: reused; the optimal-cut labels and the depth search are numpy over the training views, chunked: under 10 minutes per mesh (assumption).
- Calibration: 8 depths x 8 views x 7 rounds x 64 passes per mesh, the leaf cut the largest: about 3 to 5 minutes per mesh, about 30 to 45 minutes in total (assumption).
- Near: 3 arms on the same 8 views: about 1 minute per mesh.
- Training: 27 MLPs of idea 100's size, up to 3000 steps each on 8 CPU threads: about 1 hour in total (assumption).
- Timing: per mesh, the gate views only (about a third of the 108 cap views when the qualifying shells are the near ones; the whole set in the worst case), 6 arms, 25 rounds, 64 passes: about 5 to 10 minutes per mesh (assumption).
- GPU memory: 6 uploaded arm meshes of at most 500k triangles at 84 bytes each, about 0.25 GB.
- Total: about 1.5 hours when the gate views are about a third of the cap views, about 2.5 hours in the worst case. The quick run measures these assumptions.

## 5. Limits

- Visibility is idea 100's label set for both arms and is not timed; a frame also pays to find the visible groups, which both arms share.
- The fitted cost is linear in draws and triangles and was fitted on 8 training views per mesh. Its R^2 is recorded; a poor fit is a finding, not a reason to change the gate. [need revision]
- The shells are chosen on the training views by the fitted cost, not by measured frame cost; the measured baseline choice (d-1, d, d+1) is the only measured selection. [need revision]
- The learned cut is trained on the fitted cost, not on measured frame cost, and sees only the camera. A moving object or a changed mesh needs new labels and training.
- Materials are synthetic. The result depends on the driver's cost per draw call and per state change, which the synthetic materials only approximate.
- The frame cost is the larger of CPU submission and GPU time per pass. A CPU-bound driver makes the CPU term decide; the pass time is then a bound, not the wall time of a frame.
- The leaf ablation is modelled only; the unearned check on leaves uses the model, the one on depth 0 uses the measured time.

## 6. Execution log

2026-11-13: planned; one haiku worker wrote the Python and the C++ in one brief (implementation only: no build, no run, no training, no git). The main session fixes every TODO(main session) below before any build.

Open TODO(main session) items, as left by the worker:
- Idea 79's prepare file for the groups (name and columns) for `read_groups`; the tree stage ends INCOMPLETE until pinned.
- Idea 100's label output folder for `read_visible`, and the camera positions of the held-out views (`view_cameras`).
- The batching network trainer command (`train_cli`); empty ends the train stage INCOMPLETE.
- The per-mesh info keys the flow reads but idea 96 may not provide under these names: `unit_radius`, `train_cameras`, `groups` (the group count), `view_cameras`; and that `G.series` returns the per-view values in view order.
- The C++ mesh upload, draw loop, GPU timer and AC-power check: wired from idea 92's tool and idea 97's timer; until then the tool exits 2.
- All pins and `tool_sha256` are empty; filled only after the source runs are confirmed.

2026-11-13: worker report (verbatim, implementation only, nothing built or run):

> Idea 110 is written (plan plus playground folder); nothing was built, run, trained or tested, and no git was used.
>
> Files:
> - `C:\Users\Gica\Github_Clones\NOSP-\.ignore\implementation\plan_learned_node_batching.md`
> - `C:\Users\Gica\Github_Clones\NOSP-\playground\110_learned_node_batching\` (scripts, configs, cpp, tests, run_all.bat, README.md)
>
> Gate (PROPOSED, in the plan and core): learned-cut batches / fixed-depth-6 batches, pooled per tier, worst of 3 seeds; CI upper < 1; A/A half-width ≤ 0.5 %, ratio within 0.25 % of 1; image quality reported only.
>
> TODO(main session):
> - Groups file for `read_groups` (idea 79 prepare).
> - Idea 100 label reader `read_visible`.
> - Trainer command (`train_cli`).
> - Per-mesh info keys: `unit_radius`, `train_cameras`, `groups`, `view_cameras`; `G.series` order.
> - C++ mesh upload, draw loop, GPU timer and AC check (tool exits 2 until wired).
> - All pins and `tool_sha256` are empty.

2026-11-13: pre-run audit (fable, read-only), verbatim:

> Audit of idea 110 (`playground/110_learned_node_batching/`), read-only.
>
> **S0 (verdict would be unearned)**
>
> 1. The gate rewards "fewer draws", not learning. The walk's trivial outputs are the extremes: all probabilities >= tau stop at the root (4 draws, one per material, the best any arm can do); all < tau fall to the leaves. `learned_node_batching_core.py:176`. Meanwhile the cut labels cap a batch at 64 *visible* groups (`core.py:160`), so on far views the trained cut sits deeper than depth 6 and issues more draws than the baseline. The verdict follows from `max_batch` versus `fixed_depth`, not from the network. There is no degenerate-arm guard (root-only or leaf-only cover, or cover identical to fixed on every view, ends INCOMPLETE), and no non-learned arm at the same draw count (depth 0 per material; the oracle cut from the labels of the held-out views) for the learned arm to beat. Fix: add `depth0` and `oracle` arms, gate learned against oracle-matched draw count or move the gate to draw calls at equal GPU time; add the guard in `batches_stage` (`run_flow.py:239-244`).
> 2. GPU time with the same triangles uploaded in batch order barely moves with draw count; the cost of a draw call is CPU/driver, which the tool records (`cpu_ns_median`) but the gate ignores. Either gate CPU+GPU or state why GPU-only is the right unit.
>
> **S1 (must fix before any run)**
>
> 3. CSV mismatch: tool writes `view,arm,draw_calls,kept_triangles,gpu_ns_median,gpu_ns_min,cpu_ns_median` (`nosp_x110_learned_node_batching.cpp:10`); `G.read_draw_csv` requires `view,entry,arm,kept_triangles,median_ns,min_ns` (`87_gpu_draw_culled_buckets/scripts/gpu_core.py:27`) and `G.series` reads `median_ns` (`:181`). Also `header_problems` needs `adjacent_same_mesh`, `power_start/end`, `order_seed`, `warmup`, `repeats`. Fix: write idea 92's columns plus `draw_calls`, `cpu_ns_median`, and idea 92's header block.
> 4. One network for all meshes: `np.concatenate(cuts)` (`run_flow.py:194`) over `(V, N_mesh)` arrays of different N raises; and `sessions` keyed by seed only (`:213`) feed one ONNX to every tree. Train per mesh and seed as idea 100 does (`100/.../run_flow.py:314-343`).
> 5. Missing info keys: idea 96 provides no `unit_radius`, `train_cameras`, `groups`, `view_cameras` (`96/.../run_flow.py:175-182`); `run_flow.py:192,225,268` KeyError. Take `unit_radius` and `groups.csv` from idea 95's prepare as idea 100's source stage does (`100/.../run_flow.py:211-226`); cameras from `poses.csv` at `train_rows`/`cap_far_rows`.
> 6. `read_visible(mesh)` (`:104`) has no train/cap split; wire to `_output/100_occlusion_node_pruning/full/04_labels/<mesh>/labels_{train,cap}_visible.bin` (uint8, rows x G) with separate arguments, or held-out views leak into training.
> 7. Timing: one query per view and arm with no `--draws N` repeat (plan 3.4; `G.tool_arguments` passes none). Far views draw a few groups in under a millisecond. Add `--draws` (idea 92 uses 512; N >= 64) and the `draws=` header key; reuse idea 92's `DrawOrder` (`nosp_x92_gpu_batched.cpp:575`) and its per-round `glFinish` (`:804`).
> 8. Quick mode trains `CFG["train_seeds"]` (all three) but times `ctx.p["seeds"]` (`:258`, `:306`); make the train and batches stages use `ctx.p["seeds"]`.
>
> **S2**
>
> 9. `tests/...py:140-144` asserts pins and `tool_sha256` are empty; it fails the moment they are filled. Replace with "each pin is empty or 64 hex".
> 10. `labels_root`, `bytes_per_triangle`, `vram_limit_gb`, per-run `mask_pins` in the config are never read; no VRAM estimate (5 arms x 440k x 84 B is about 185 MB, fine, but say so).
> 11. `Z.TIERS` elements are `Tier` namedtuples; `t.name` works, but `tier_names` also appends `QUICK_TIER` in full mode (harmless, empty).
>
> **S3**
>
> 12. `RunTimed` parses `--views`/`--groups` per arm (`:154-155`); CMake links onnxruntime and idea 79's sources that the tool does not use.
>
> Cost: labels reused from idea 100; training 9 meshes x 3 seeds of idea 100's MLP, under 1 h; timing 108 views x 5 arms x 25 rounds x 64 draws, under 30 min per mesh. Feasible.
>
> NEEDS REDESIGN: the gate cannot distinguish learning from the `max_batch`-versus-depth choice, and a root-only arm wins it trivially.

2026-11-13: fixes after the pre-run audit (worker, redesign per owner round 51 item 5)

- Gate rewritten: REDESIGNED heading, [ambigious] [need revision]; the measure is the frame cost (CPU submission plus GPU time per pass); both arms cap batches at 64 visible groups; the degenerate-network guard is in the gate sentence; the depth-0 cut is reported only.
- Added arms `depth0` (constant ablation) and the same cap for every arm; the verdict no longer follows from `max_batch` against depth alone (S0 1).
- Added the network-must-decide guard in the batches stage (`degenerate_reasons`: same output on every view, keeps or drops everything, same batches as fixed); BLOCKED, never PASS (S0 1).
- CPU and GPU both measured and gated as the frame cost (S0 2).
- Tool CSV is now `view,arm,kept_triangles,draw_calls,median_ns,min_ns,cpu_ns_median` with idea 92's header keys and `draws=`; the flow reads it with its own exact column check (S1 3).
- Training per mesh and seed with idea 100's `train_nodes`; the output is named keep_prob; the `train_cli` pin is gone (S1 4).
- Source reads idea 95's groups.csv and unit radius and idea 100's label records (S1 5). Held-out and training labels are separate files, read with their own rows (S1 6).
- Timing: `--draws 64` per timer query, idea 80's order rule, a per-view fresh upload of every arm, one `rlDrawVertexArray` per batch (S1 7).
- Quick mode trains and times `ctx.p["seeds"]` (S1 8).
- Test and config cleanup: pins tested as empty or 64 hex; unused config keys removed (S2 9, 10); tier names no longer append the quick tier in full mode (S2 11). CMake drops onnxruntime and the idea 79 bucket and removal sources (S3 12).
- Not built, not run, no git. Open TODO(main session): all pins and `tool_sha256` (empty until the source runs are final); the tool's C++ is written but not compiled.

2026-11-13: second re-audit fixes (worker, coordinator's message: NEEDS REDESIGN; code only)

- S0-1: the cost model is now subtree draws. A draw is one node and one material and draws every group under it, hidden included; the cut is chosen by modelled cost (optimal-cut labels). The gated baseline is the best fixed depth per mesh, chosen on the training views by the same model. Depth 0 (timed) and the leaf cut (modelled) are reported ablations. The per-group cap is gone.
- S0-2: the tool binds the default shader (`rlGetShaderIdDefault`) and sets its `mvp` after the batch flush, before the draws; the flush unbinds the program.
- S1-3: the tool writes the pose row as the view column; the flow checks that the timed rows are exactly the held-out views.
- S2-4: the guard also blocks when a learned cut equals one constant depth's cut on every view; a PASS on a tier where depth 0 or the leaf cut is at least as fast is recorded unearned (BLOCKED, never a PASS verdict).
- S2-5: the frame cost is max(CPU submission, GPU) per pass, not their sum; the gate sentence and section 5 say so.
- S3-6: idea 100's label `.bin` and row files are pinned (`label_pins`, 36 full, 4 quick); the flow checks the pinned set equals the set idea 100's state names.
- Tests rewritten for the subtree model, the cut rules, the draw-file layout, the guard and the text of the flow and the tool. Cost estimate rewritten (section 4).
- Not built, not run, no git. Open: all pins and `tool_sha256`; the tool's C++ is written but not compiled; the call cost of 5000 triangles is an assumption to calibrate on the quick run.

2026-11-13: third re-audit fixes (worker, coordinator's second re-audit: NEEDS REDESIGN; code only)

- S0: the draw cost is fitted, not assumed. Stage `calibrate` times a grid of 8 depths on 8 training views per mesh and fits pass time = a draws + b triangles (call = a / b triangles); the labels and the fitted best depth use it. Stage `train` decides the far shells where the optimal cut is cheaper than the root on the training views, before any training; a mesh with none ends BLOCKED with the numbers. Stage `near` times d-1, d, d+1 on the calibration views; the baseline is the measured best. The gate covers only the qualifying shells' cap views.
- S1: label pins use idea 100's names: `labels_train_visible.bin`, `train_rows.txt`, `labels_cap_visible.bin`, `cap_rows.txt`.
- S2: the unearned check: a baseline of depth 0 is unearned; the depth-0 and leaf ablations are compared with the worst learned seed.
- S3: the tool sets raylib's `colDiffuse` to white; cost estimate rewritten (about 1.5 hours typical, 2.5 hours worst case).
- Tests: the fit, the shell rule and the new stage order are tested; the gate text checks follow the sentence. Not built, not run, no git.

2026-11-14: BLOCKED 2026-11-14 before any run (owner, multiple choice: record BLOCKED instead of a 4th pass). Third audit: NEEDS REDESIGN; at a realistic draw-call cost the root cut (one batch for the whole mesh) is best on most meshes, so the network has little or nothing to choose and a run would most likely end an honest FAIL; open 4th-pass items (shell index, unearned verdict kept, 5 % qualification margin) were not applied.
