# Plan: a material and state sort learned together with the draw order (idea 112)

**Plan Status:** REDESIGNED 2026-11-13 (owner round 51, item 5: a reduced design of about 6 hours, section 3.0). The gate in section 2 is tagged [ambigious] [need revision] and waits for the owner to read it; no run before a fable re-audit finds no S0 or S1. Backlog: `state-sort-order` (speculative, to be added on the owner's yes). Folder: `playground/112_state_sort_order/`.

**Source:** the owner's request of 2026-11-13 for the line "a tree built once over the mesh plus data from many views (or object motion) trains a small model that cuts X", with X = render-state switches plus overdraw. Ideas 101 to 105 are planned separately; this idea is one of the 15 picks of `.ignore/ideas_spatial_x_picks_2026-11-13.md` (pick 7).

## 1. Why

A renderer sorts its draws to cut state switches (shader and texture binds) and overdraw (a pixel shaded twice, once by a far group and once by a near one). The usual engine sort orders by material first, which removes binds but ignores depth, and front-to-back sorting cuts overdraw but breaks the material runs. This idea learns one sort key per group and view that trades the two, from the camera position and the group's own features, so one network gives the order for a view without a per-frame search.

## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision])

Redesigned by the fix worker on 2026-11-13 after the pre-run audit (owner answer 112: shrink the design to about 6 hours, record it as a reduced design, wire the tool fully). The owner reads this sentence before any run; no run before a fable re-audit finds no S0 or S1. Declared in the core module as `DECLARED` (REDESIGNED, tagged) and copied here word for word.

> for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes (3 per tier), on the synthetic material and texture ids of section 3.2 and on 12 of idea 89's held-out far cap directions (their cap_holdout views at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 64 repeated passes per timer query over the mesh's draw set in the learned order (the network's sort key per view, cut into 3 depth buckets and state-sorted inside each; state switches counted, not timed separately) / that of the state sort (the same draw set sorted by shader, then texture, front to back within each state) < 1, the median over the tier's meshes, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two arms of one view never timed back to back; the network-must-decide guard (plan section 3.6) must pass on every mesh and seed, else the verdict is BLOCKED (degenerate). Per tier, a pooled A/A control (the state sort timed twice, on two separate uploads of the mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. The constant-key and distance-order ablations, the state switches, the ONNX inference time per view, the kept triangles and the pixel differences against the state sort are reported only; holes are reported only, never a demotion or a gate criterion. A PASS is recorded as UNEARNED (verdict kept, the note says so) when the constant-key or the distance-order ablation is at least as fast as the learned order on some tier.

Reported, never gated: the constant-key and distance-order ablations (section 3.6), state switches per view (learned and state sort), the ONNX inference time per view (CPU), kept triangles, and the pixel differences against the state sort on the held-out views, and the hole shares (never a demotion).

## 3. Design (REDUCED 2026-11-13: about 6 hours; frozen interfaces for the workers)

### 3.0 What was cut, and the cost

The first design (25 to 30 hours, audit item 2) timed 512 whole-list passes per query, drawing one call per group, with 108 held-out views, 9 meshes, 5 timed arms, 20 timed rounds and 200 training epochs. The reduced design keeps the question and the gate's shape and cuts the work:

| Item | First design | Reduced design (this section) |
|---|---|---|
| meshes | 9 (3 per tier) | 9 (3 per tier), kept: the owner's minimum |
| held-out views | every far cap view (about 108 per mesh) | 12 directions, evenly spaced over idea 96's shared direction ids, all three far shells (2, 4, 8): at most 36 per mesh |
| seeds | 1337, 2024, 7 | 1337, 2024, 7, kept |
| timed unit | 512 passes of one draw call per group | N = 64 passes per query; a pass draws one call per run of contiguous same-state groups |
| rounds | 5 warm-up, 20 timed | 2 warm-up, 10 timed |
| arms per view | 5 | 7: statesort, statesort_b (A/A), three learned, constant and distance (ablations, reported) |
| training | 200 epochs, up to 20 M rows, all training poses | 40 epochs, patience 5, 200 training poses per mesh (evenly spaced), at most 2 M rows, 64 rays per side for the depth labels |

Cost estimate, recomputed after the owner's re-audit (RTX 3080 laptop, 8 CPU threads). The draw count is now the number of state runs. Statesort and its A/A control have few runs (at most one per shader and texture pair, 192 per view). The learned, constant and distance arms change state almost every group, so they issue about |S(v)| draw calls and binds per pass (700 to 3500). Per-draw CPU cost is taken as 3 microseconds (the re-audit's figure, an assumption to be checked by the quick run before the full run):

- timing: a heavy query (learned, constant, distance) is 64 passes x about 2000 draws, about 0.4 s; a light query (statesort, statesort_b) is about 0.05 s. A round is 5 x 0.4 + 2 x 0.05, about 2.1 s; 12 rounds about 25 s per view; uploads and frames about 1 s. 36 views is about 15 minutes per mesh, 9 meshes about 2.3 hours (about 4 hours at the top of |S(v)|, 3500 draws).
- training: 27 fits of about 1 minute each (1.4 M rows, 40 epochs, CPU torch), about 30 minutes.
- labels: 200 poses x 4096 rays x 9 meshes, under 10 minutes. Orders, score and summary: minutes.
- total: about 3 to 5 hours, inside the 6-hour limit (no further cut). If the quick run shows a heavy query above about 0.8 s, the ablations are the first to cut (one of constant or distance).
- GPU memory: two vertex buffers of at most 440k triangles (about 16 MB each), one index buffer per arm (about 5 MB each), 32 textures of 16 x 16 and 6 programs: far under 6 GB.

### 3.1 The draw set and the orders (per view)

- Draw set `S(v)`: the groups that keep at least one triangle after exact back-face culling at the camera position with the ball veto at radius 0 (idea 92's exact arm, radius 0). Each such group draws its kept triangles. `S(v)` is in ascending group index.
- State sort (the baseline, the usual engine key): `S(v)` sorted by shader id, then texture id, then camera distance front to back; ties by group index. Pure: `state_sort_order` in `scripts/state_sort_order_core.py`.
- The baseline does real work: it orders the culled `S(v)` (never the full mesh), and its runs merge only groups of one state, so it is the usual key on the same culled draw set.
- Learned order (re-audit, second S0-2): the network's key per group, ascending, ties by group index; the draw set is cut by key rank into 3 equal-count depth buckets, and each bucket is state-sorted by (shader, texture, index). Runs of one state stay inside a bucket, so an order has at most 3 x 24 = 72 runs. Ablations use the same rule with a key file: `constant` (all keys zero, so the buckets are index ranges) and `distance` (the camera distance, so buckets of depth), both reported, never gated. The state sort keeps its own key (shader, texture, then distance) with no buckets; it has at most 24 runs.
- Upload: the kept triangles of `S(v)` are uploaded once in group index order (upload A). Every arm but the A/A control draws upload A, so the learned arms share statesort's buffer. The A/A control (`statesort_b`) draws a second upload B of the same triangles.

### 3.2 Synthetic scene content (deterministic)

The meshes have no materials. `split_materials(groups, mesh_index, shaders=6, textures=32, seed)` draws a shader id (6) and a texture id (4) per group from `numpy.random.default_rng([seed, mesh_index])` with `state_seed` 20261112. The tool builds 6 distinct shader programs (the fragment colour constant differs per program) and 4 distinct 16 x 16 textures with rlgl: 24 states. Each fragment takes 256 texture taps (one overdraw layer costs more than the extra binds). A state switch is a change of shader or texture id between consecutive runs; the tool binds the program and the texture at each switch, inside the timed block. Lights, probes, instances and moving objects are not drawn by this idea.

### 3.3 Labels (pure, `scripts/state_sort_order_core.py`; the tool writes the depths)

- The tool's `--mode depth` writes, per training pose (200 per mesh, evenly spaced over idea 79's training split), the closest-hit distance of each group: `labels_depth.bin`, float32 (rows, G), `inf` for a group no ray hits (64 x 64 rays per pose, aimed at the mesh's bounding disc as idea 100's labels). It also writes `labels_groups.bin` (float32, G x 3, the centroids); the flow checks them against idea 95's `groups.csv` (the group order and count).
- `oracle_order(depth, shader, texture, buckets=3)` (re-audit, second S0-2): the visible groups in depth order, cut into 3 equal-count depth buckets, each bucket state-sorted by (shader, texture, index); invisible groups last, in index order. The depth window of the first design is gone.
- Target: `rank / (G - 1)` per (view, group), float32; a regression target.

### 3.4 The network (`scripts/state_sort_order_core.py` for the features, `run_flow.py` for the trainer)

- Features per (view, group), 10 floats, `pair_features`: the unit direction of (camera - rig), log distance to the rig, the bias, log(camera-to-centroid distance / unit radius), the dot of the group normal with the view direction, shader id / (S - 1), texture id / (K - 1), and log1p(triangles) / 10.
- Model: MLP, 3 hidden layers of 128, ReLU, one output (the key), MSE on the target, Adam (lr 0.001, batch 4096), early stop on a held-out tenth of the rows (patience 5, at most 40 epochs); seeds 1337, 2024, 7. Trained on CPU with torch in the same style as idea 100's `train_nodes.py`. The held-out rank correlation between the prediction and the oracle rank is recorded per mesh and seed (the guard reads it).
- ONNX export: input "pairs" (batch, 10), output "key" (batch, 1). Inference per timed view on CPU; time reported.

### 3.5 The tool (`nosp_x112_state_sort_order`, C++; `cpp/src/nosp_x112_state_sort_order.cpp`, `x112_order.hpp`)

Built from the engine libraries (`build/nosp_core.lib`, raylib) with idea 79's topology, groups, removal and kept tree, and idea 97's GL timer, all compiled by path. No onnxruntime link (no inference in the tool).

- `--mode time --mesh OBJ --state BIN --poses CSV --view-rows FILE --max-group N --fovy F --width W --height H --warmup W --repeats R --draws N --order-seed S --arm NAME=statesort --arm NAME=statesort2 --arm NAME=learned:KEYS.bin ... --out PREFIX [--allow-battery] [--no-discrete]`.
- `--arm NAME=statesort` is the baseline on upload A; `NAME=statesort2` is the A/A control on upload B; `NAME=learned:PATH` reads a float32 (rows, G) key file, row k for the k-th row of `--view-rows`, and rejects a key that is not finite.
- `--state BIN`: int32 (G, 2), shader and texture id per group, as section 3.2 writes them. A size that is not 2 G is refused.
- Per view, before its timed rounds: the draw set (3.1), each arm's order, index buffer and runs, and the uploads. No allocation runs inside a timed pass.
- One timer query per arm per round: `--draws N` passes over the arm's runs, depth cleared before every pass (the same in every arm, as owner answer 104). Rounds: warm-up, then timed; the arm order is idea 80's rule (no arm twice in a row, also across rounds, from `--order-seed`).
- Pixels: after each view's timed rounds, one untimed pass per arm; the pixels that differ from the `statesort` frame are counted (reported only).
- Output `PREFIX_order.csv`: `# key=value` header lines (renderer, vendor, power_start, power_end, allow_battery, order_seed, adjacent_same_arm, warmup, repeats, draws, width, height, fovy, triangles, groups, arms, views, seconds), then the columns `view,arm,draws,state_switches,kept_triangles,gpu_ns_median,gpu_ns_min,cpu_ns_median,diff_pixels_vs_statesort,draw_calls` (draw_calls = number of state runs, i.e. indexed draws per pass). The GPU values are per draw (per pass): the query time of N passes divided by N.
- `--mode depth --mesh OBJ --poses CSV --view-rows FILE --rays R --max-group N --out PREFIX`: writes `PREFIX_depth.bin`, `PREFIX_groups.bin`, `PREFIX_rows.txt` (3.3).
- Exit codes: 0 ok, 1 write or GPU failure, 2 usage or input error, 3 not on AC power without `--allow-battery`.
- Index buffers (re-audit S0-1): each arm has its own element buffer, built before the timed block from its order; consecutive same-state groups merge into one run whatever their vertex positions. Each run is one direct `glDrawElements(GL_TRIANGLES, count, GL_UNSIGNED_INT, byte offset)` call, declared as idea 97 declares glFinish (re-audit, second S0-1: raylib's `rlDrawVertexArrayElements` issues GL_UNSIGNED_SHORT and is not used). `--buckets B` (default 3) is passed by the flow.
- Not checked yet: the rlgl calls (`rlLoadShaderCode`, `rlSetUniformMatrix` with `MatrixMultiply(rlGetMatrixModelview(), rlGetMatrixProjection())`, `rlLoadVertexBufferElement`, `rlDrawVertexArrayElements` with a null client pointer and the index offset, `rlSetVertexAttribute` with an integer offset 0 as raylib 5.5 takes it, the `RL_FLOAT` attribute) are written from raylib 5 rlgl and are checked by the main session's build and a render check. `ComputeTriangleBounds` comes from `nosp/spatial/StructureExporters.hpp`.

### 3.6 The flow (`scripts/run_flow.py`) and the network-must-decide guard

Stages: `source` (pins; idea 96's `inputs` and `check` and idea 95's `prepare` and `costs` read, not re-run; the groups.csv of each mesh pinned), `tool` (pin, `--self-check`), `labels` (state ids; the depth mode on 200 training poses; the group order checked), `train` (3 seeds; the held-out Spearman recorded), `orders` (12 held-out directions at the far shells; ONNX keys per seed; the ablation keys; the guard), `timing` (the tool with statesort, statesort_b, the three learned arms, constant and distance; header and rows checked), `score` (per tier: the pooled A/A control and the pooled worst-seed median with its joint CI, idea 93's `pooled_core`; ablations reported), `summary` (the gate and `gate_summary.md`).

The held-out directions: `pick_directions` takes 12 direction ids spread evenly over the sorted shared ids of idea 96's check; `pick_rows` takes every far view of those directions (one per far shell). Idea 96's `direction_id` per far row is the directions' source.

Guard (`key_guard`, applied per mesh and seed over the held-out views; the order checks use every group as the draw set). The run ends `Incomplete("BLOCKED: degenerate network output ...")`, never a verdict, when any of these holds on any mesh and seed:
1. the learned output is the same on every view (no group's key changes across the views);
2. more than 5 % of one view's groups share a key (ties);
3. the learned order is the state sort on every view (it changes nothing beyond the baseline);
4. the learned order is the front-to-back order on every view (it changes nothing beyond the distance rule);
5. a learned key is not finite.

The held-out rank correlation with the oracle (the Spearman of the prediction against the oracle rank, on the held-out tenth of the training pairs) is REPORTED in gate_summary.md, never a guard (owner re-audit S2-4).

Two more checks, in the flow: the distance ablation must differ from the state sort on every mesh (identical sums block the run, so a quick run shows distance != statesort); and a PASS is unearned, and recorded as no PASS, when the constant or the distance ablation is at least as fast as the learned order on some tier.

A PASS where the learned arm made no choice is recorded as unearned, so the guard is checked before any timing.

### 3.7 Second re-audit: the bucketed design, the cost at 256 taps, and why the learned arm can win

What changed (owner's second re-audit): (a) the learned, distance and constant orders are cut into 3 depth buckets, each state-sorted, so binds are bounded by 3 x 24 = 72 per pass (the state sort has at most 24); (b) 6 shaders x 4 textures = 24 states; (c) 256 texture taps per fragment, so a full-screen overdraw layer costs milliseconds, not microseconds; (d) direct `glDrawElements` with 32-bit indices.

Cost, all arms (7 per view: statesort, statesort_b, three learned, constant, distance). Assumptions, to be measured by the quick run: about 50 GTexel/s on the laptop's RTX 3080 (the lower figure, 25 GTexel/s, doubles the GPU time). One full-screen layer at 1280 x 720 is about 0.92 M pixels x 256 taps = 236 M taps, about 4.7 ms; a mesh covering about 30 % of the screen with about 2 layers costs about 3 ms per pass. A query is 64 passes, about 0.2 s; a round is 7 queries, about 1.3 s; 12 rounds about 16 s per view; uploads and frames about 1 s. 36 views is about 10 minutes per mesh, 9 meshes about 1.5 hours; training about 0.5 hours. Total about 2 hours at 50 GTexel/s and about 4.5 hours at 25 GTexel/s, inside the 6-hour limit. GPU memory is unchanged (under 1 GB).

Why the learned arm can win (estimate, not a measurement). Binds cost about 3 microseconds of CPU each and are hidden behind the GPU when the GPU is the bottleneck. The learned order has at most 72 runs per pass, the state sort at most 24, so it pays at most 48 extra binds, about 0.15 ms per pass. The state sort draws in state order, which is depth-random, so a far group is often shaded before a near one covering it; with 256-tap fragments that shading costs about 4.7 ms per full-screen layer, and the early depth test rejects only the fragments drawn after their occluder. Front-to-back buckets draw the near bucket first, so most far fragments are rejected before they shade. If the state sort averages about 2.5 shaded layers per pixel and the bucketed order about 1.3, the saving is about 1.2 layers x 1.4 ms (a mesh covering 30 % of the screen) = 1.7 ms per pass, about ten times the extra bind cost. So the learned arm wins by about 10 % to 30 % in GPU time if the network's buckets follow depth; the gate measures it, and the quick run must show it first.

Quick-run checks (flow, before the full run): the distance ablation (buckets of true depth) must beat the state sort on at least one view of each quick mesh, and its draw calls and state switches must differ from the state sort's on at least one view. The flow ends BLOCKED if either fails. Both are per-view checks on draw calls, switches and per-view GPU medians (not float sums).

Unearned PASS: a PASS is kept as the verdict, and the gate's note records UNEARNED when the constant or distance ablation is at least as fast as the learned order on some tier.

## 4. Work split (implementation only; the fix worker of 2026-11-13 wrote the reduced design; nothing is built, run, trained, tested with a binary, or committed)

| Worker | Files (only these), in `playground/112_state_sort_order/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x112_state_sort_order.cpp`, `cpp/src/x112_order.hpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/state_sort_order_core.py`, `scripts/run_flow.py`, `configs/state_sort_order.json`, `tests/test_state_sort_order.py`, `run_all.bat`, `README.md` |

The main session then fills the pins and `tool_sha256`, wires the rest of the TODO(main session) items, builds the tool, runs the quick run (it also checks the cost estimate of 3.0), reviews, asks the fable audit, and only then runs the full flow. The owner reads section 2 (tagged) before any run.

## 5. Limits

- The state ids are synthetic (section 3.2); a real scene's material count and bind cost are not measured here.
- The baseline is the usual engine key, but a renderer that already batches by material may see little gain; the gain must come from the learned trade-off with depth.
- The network sees the camera and one group's features, not the other groups in the view, so it cannot see a run it would have to build.
- The reduced design (3.0): 12 held-out directions, 2 warm-up and 10 timed rounds, 200 training poses per mesh. Its variance is larger than the first design's; the A/A control and the worst-of-3-seeds rule carry the noise check.
- Each pass clears the depth buffer (the same in every arm), so the clear cost is a constant that brings every ratio closer to 1.
- Overdraw is measured through GPU time and the pixel count only; no per-pixel overdraw counter is read.
- One laptop (RTX 3080 Laptop), the timing is hot, as in ideas 92 and 97. The CPU submission cost per draw is reported (cpu_ns_median), and a learned arm with many runs may be CPU-bound; the CPU column is the check.
- GL back-face culling stays on in every arm (the state of the context is the same in every arm, so it does not bias the ratio); the draw set is already culled to the camera's visible back faces (3.1).
- The guard checks the output shape, not its use: a network that passes the guard can still lose to the state sort, which is a FAIL, not an error.

## 6. Execution log

2026-11-13: planned; implementation files written by two workers (C++ and Python) on implementation only (no build, no run, no training, no tests, no git). Every TODO(main session) is open until the main session reviews the files.

2026-11-13: worker report (verbatim, implementation only, nothing built or run):

> Idea 112 is written as implementation only. Nothing was built, run, trained or tested.
> 
> Files:
> - `C:\Users\Gica\Github_Clones\NOSP-\.ignore\implementation\plan_state_sort_order.md`
> - `C:\Users\Gica\Github_Clones\NOSP-\playground\112_state_sort_order\` (`scripts/state_sort_order_core.py`, `scripts/run_flow.py`, `configs/state_sort_order.json`, `tests/test_state_sort_order.py`, `cpp/src/nosp_x112_state_sort_order.cpp`, `cpp/src/x112_order.hpp`, `cpp/CMakeLists.txt`, `cpp/build_tool.bat`, `run_all.bat`, `README.md`)
> 
> Gate (PROPOSED): per size tier, the median over meshes of learned-order GPU time divided by state-sort GPU time is below 1, with the 95 % CI upper below 1, and the A/A half-width at most 0.5 %.
> 
> TODOs (main session):
> - The tool's draw path and depth mode are stubs; wire them from idea 92 and idea 97.
> - Idea 96's outputs lack the per-mesh inputs the flow reads: groups, training and held-out camera positions, unit radius, mesh index.
> - Check the trainer against idea 100's `train_nodes.py`.
> - Check that `F93.mesh_sums` and `G.check_rows` accept the new arm names.
> - Pins and `tool_sha256` are empty, so the flow ends INCOMPLETE until filled.

2026-11-13: pre-run audit (fable, read-only), verbatim:

> **Audit: idea 112 `state_sort_order` (read-only)**
> 
> **S0**
> 1. `scripts/run_flow.py:200-281` + `state_sort_order_core.py:96` — no degenerate-arm guard. A collapsed net (constant keys) gives pure index order (idea 79's groups.csv order, spatially coherent) which is a real third ordering and could beat `statesort` by accident; a PASS would be unearned. Fix: in `orders_stage` end INCOMPLETE if tied-key share > 5 % or Spearman(key, oracle rank) on the held-out training tenth < 0.5; add reported arms `index` and `depthonly` (front-to-back only) so any gain is attributable.
> 2. Timing cost/validity, plan 3.5 and `nosp_x112_state_sort_order.cpp:197` — "512 repeated draws of the ordered list" = 512 × |S(v)| draw calls per query (|S(v)| ≈ 700-3500 from 1372-6889 groups). T500k: 1.7 M calls ≈ 1.7 s per query × 108 views × 5 arms × 20 rounds ≈ 5 h per mesh, ≈ 25-30 h total, and CPU-submission-bound so the GPU timer reads idle bubbles. Fix: one query = 1 pass over the list (already ≥ 64 draws), `--draws` = passes (1-4), merge consecutive same-state groups into one `glDrawElements` via a per-view index buffer built before the timed block.
> 
> **S1**
> 3. `nosp_x112_state_sort_order.cpp:196-208` — both modes are stubs returning 1; every stage after `tool` fails. Nothing to run.
> 4. `run_flow.py:323-329` — `G.tool_arguments` emits `--target --shell-distances --directions --max-group --margin`; `ParseArgs` (cpp:115) rejects unknown flags → exit 2. Accept or drop them.
> 5. `run_flow.py:348,385,387` — `G.read_draw_csv` requires `DRAW_COLUMNS (view,entry,arm,kept_triangles,median_ns,min_ns)`; the tool's CSV (plan 3.5) has `gpu_ns_median`/`state_switches` and no `entry`; `G.series` defaults to `median_ns`; `r["state_switches"]` KeyError. Also header must carry `HEADER_KEYS` + `draws`. Fix: write idea 92's columns plus extras, or a local reader.
> 6. `run_flow.py:384` — `F93.mesh_sums` (93/run_flow.py:123) hardcodes arms `full, full_b, backface, net_seedS`; `G.series` raises on `statesort`. Write a local `mesh_sums` over `P.direction_sums`.
> 7. `run_flow.py:106-114,182,187,265,296,302` — idea 96's `inputs` lacks `groups, mesh_index, train_poses, train_cameras, poses_of_views, unit_radius`. Wire as idea 100 does (100/run_flow.py:196-231: `prep95[m]["unit_radius"]`, `groups.csv`, `MS.load_mesh(m).train_rows`, `read_poses`); depth mode needs `--view-rows` with train rows, not a `train_poses` CSV.
> 8. Training cost `run_flow.py:225`: 1224 × 6889 = 8.4 M rows, 200 epochs at batch 4096 ≈ 2060 steps/epoch on CPU ≈ 15 s/epoch → ~50 min/seed worst; 27 fits ≈ 8-15 h. Cap epochs at 40 or subsample rows to 2 M.
> 
> **S2**
> 9. `x112_order.hpp:72` — NaN keys break strict weak ordering (UB in `std::sort`); reject non-finite keys on load (Python `learned_order` already does).
> 10. `tests/test_state_sort_order.py:51-61,34-36` — assert pins empty and gate PROPOSED; both fail the moment the run is legal. Replace with "non-empty sha256 pattern" and declared-line checks.
> 11. Plan 3.5 / cpp — unspecified which upload the learned arms draw; must share `statesort`'s upload (first-object bias, idea 103). Shaders must be 6 distinct programs, or the driver elides the rebind and "switches" cost nothing.
> 12. Group indexing: tool rebuilds groups from the OBJ via x79; must match `groups.csv` order (state.bin and keys are indexed by it); add a count/centroid check.
> 
> **S3**
> 13. `CMakeLists.txt:71,92` links onnxruntime though the tool never infers; `ReadBinary` unused; `PowerStatusWin.cpp` compiled but uncalled in the stub.
> 14. Quick mode `expected_units=1` vs `min_units=3` — fine only because quick is never a verdict; say so in `summary`.
> 
> GPU memory: ≤ 2 uploads of 440k tris + 32 16×16 textures, well under 6 GB. Leakage: none (cap views never touched before `orders`). Gate text matches plan section 2 verbatim; GateSpec consistent.
> 
> **NEEDS REDESIGN** — the timed unit (512 × full list of per-group draw calls) is both infeasible (~25 h) and CPU-bound, and the learned arm has no degeneracy guard; the tool is also entirely unwired.

2026-11-13: fixes after the pre-run audit (worker). The owner's answer 112 applied: the design is shrunk to about 6 hours (section 3.0, 12 held-out directions, 2 warm-up and 10 timed rounds, N = 64 passes per query, 200 training poses per mesh; 9 meshes and 3 seeds kept) and recorded as a reduced design. Changes:
> - S0 1 (no degenerate guard): `key_guard` in the core module and `orders_stage` end the run `BLOCKED: degenerate` on a constant output, tied keys, the state sort or the front-to-back order on every view, or a held-out rank correlation below 0.5. Ablations `constant` and `distance` are added as reported arms.
> - S0 2 (timing cost): one query is 64 passes over the arm's runs (one draw call per run of contiguous same-state groups), not 512 draws per group; cost estimate in section 3.0.
> - S1 3 (unwired tool): the time mode (draw set, uploads, runs, rlgl draws, timer, pixels, CSV) and the depth mode are written; no build yet.
> - S1 4 (CLI): the flow passes exactly the tool's flags (`--mode time|depth`, `--state`, `--view-rows`, `--max-group`, `--width`, `--height`, `--warmup`, `--repeats`, `--draws`, `--order-seed`, `--arm`, `--out`).
> - S1 5 (CSV): the tool writes idea 112's own columns (`view,arm,draws,state_switches,kept_triangles,gpu_ns_median,gpu_ns_min,cpu_ns_median,diff_pixels_vs_statesort`) with one header key per line; the flow reads them with `read_order_csv`.
> - S1 6 (mesh_sums): a local `mesh_sums` over idea 93's `direction_sums` takes the arm names of this idea.
> - S1 7 (inputs): groups (idea 95's groups.csv: centroid, normal, triangles), unit radius (idea 95's prepare), training and held-out poses (idea 95's mesh source, bound as idea 100 does) are wired; the depth mode takes `--view-rows`.
> - S1 8 (training cost): 40 epochs, patience 5, 200 training poses, a row limit of 2 M.
> - S2 9 (NaN keys): the tool rejects non-finite keys on load (`AllFinite`).
> - S2 10 (stale tests): the tests check the redesigned gate, non-empty pins by shape, and the guard; no test pins "PROPOSED".
> - S2 11 (upload and program): the learned arms share statesort's upload; the six shader programs differ by their fragment constant, and the 32 textures are distinct.
> - S2 12 (group index): the tool's group centroids are written and the flow checks them against groups.csv.
> - S3 13 (CMake): onnxruntime is no longer linked or copied.
> - S3 14 (quick): `summary` says quick runs are never a verdict (unchanged).
> - Gate rewritten (section 2, REDESIGNED, tagged [ambigious] [need revision]); the core `GATE` string equals section 2 word for word.
> - Not done: the pins, `tool_sha256` and the build are for the main session; nothing was built, compiled with the C++ toolchain, trained or run; the quick run is the first check of the cost estimate.

2026-11-13: re-audit fixes (worker, owner's coordinator message). Changes:
> - S0-1 (draw count): each arm has an index buffer built before the timed block; consecutive same-state groups merge into one indexed draw whatever their vertex positions (draw calls = state runs, reported as `draw_calls`). The fragment shader takes 16 texture taps per pixel, so overdraw is measurable. Cost recomputed in section 3.0: about 3 to 5 hours at 3 us per draw, under 6 hours, no further cut. The quick run must show distance != statesort; the flow now blocks when they are identical.
> - S1-2: `rlSetVertexAttribute` takes an integer offset (0).
> - S1-3: `ComputeTriangleBounds` from `nosp/spatial/StructureExporters.hpp`.
> - S2-4: the held-out Spearman with the oracle is report-only; the guard is four checks plus finite keys.
> - S2-5: the pin test accepts an empty pin or a 64-hex sha256.
> - Summary: a PASS is marked unearned and ends the run without a PASS when the constant or distance ablation is at least as fast as the learned order on a tier. Gate sentence updated to say so; section 2 resynced.
> - S3-8: README run paths rewritten with forward slashes relative to the idea folder.
> - Tests: 48 pass (pure); the tool is still not built or run.

2026-11-13: second re-audit fixes (worker, coordinator message). Changes:
> - S0-1: the draw is a direct `glDrawElements(GL_TRIANGLES, count, GL_UNSIGNED_INT, byte offset)` (declared as idea 97 declares glFinish); `rlDrawVertexArrayElements` (GL_UNSIGNED_SHORT) is no longer used.
> - S0-2: the learned, distance and constant orders are cut into 3 depth buckets, state-sorted inside each (runs <= 3 x 24); the oracle target uses the same buckets; 6 shaders x 4 textures; 256 taps per fragment; the win estimate is section 3.7.
> - S1-3: an unearned PASS keeps the verdict and the gate note records UNEARNED (the core gate sentence says so).
> - S2-4: the distance-vs-statesort checks compare draw calls and state switches per view, and require distance to beat statesort on some view (quick-run check); no float-sum comparison.
> - S3-5: the README card is updated by hand to the current gate and status (the generator is not run; doc/ is not edited).
> - Tests: 52 pure tests (see the test file); the tool is still not built or run.

2026-11-13: third audit fixes (worker, coordinator message). Changes:
> - S1-1: the shader program is built with `rlLoadShaderProgram`, not `rlLoadShaderCode`.
> - S1-2: a program id equal to `rlGetShaderIdDefault()` or a repeat is rejected; six distinct programs are required.
> - S2-3: the summary reports the learned / state sort ratio per distance shell and the CPU submission means.
> - S2-4: the distance-beats-statesort check runs in quick mode only; the distinct-arms check runs in both.
> - S2-5: plan section 5 states that back-face culling stays on in every arm.
> - S3: the test needles name `glDrawElements` and `rlLoadShaderProgram`; the glDrawElements declaration carries `__declspec(dllimport)`; the README gate section is resynced.
> - Tests: 52 pure tests; the tool is still not built or run.

2026-11-15 (main session): built into build-variants/x112 after renaming its self-check (x79::RunSelfCheck made the call ambiguous); fixes inside the idea: the pin test now accepts filled pins; stage outputs were read against the repo root instead of the run root (8 reads: depth, state, ONNX, keys, rows); the rule-9 rename left a module-end alias that main() never reached (calls now use train_one); the per-shell ratio (reported) passed a shell's subset of views to G.series, which needs all of an arm's rows: filtered first. 19 pins, --self-check ok, 52 tests pass, rule-9 clean. Quick run (fourth, never a verdict): every stage ran on the RTX 3080; the distance arm beat the state sort on at least one view (the S2-4 check held); INCOMPLETE on the quick A/A (0.9945, half-width 3.0 %); quick figure: learned / state sort 1.31 (CI upper 1.36). Full run next.

2026-11-15 (main session): full run 1 INCOMPLETE: the pooled A/A control failed at T250k (median 1.0005, half-width 0.624 %, limit 0.50 %); T100k 0.464 %, T500k 0.111 %. Reported, not a verdict: learned / state sort 1.3231 (CI upper 1.3577) at T100k, 1.3632 (1.3902) at T250k, 1.1312 (1.1423) at T500k (13-36 % slower). Foreign load in the run 2.2-3.6 % (under the 8 % limit; the record is INVALID only on the end sample, the desktop app's git). Fix inside the idea (the one re-run of an INCOMPLETE, round 50 item 3; the A/A limit is never loosened): timed rounds 10 -> 25 (the half-width should fall by about sqrt(10/25) = 0.63, to about 0.39 %); re-run from the timing stage (labels and training unchanged).

2026-11-15 (main session): re-run (25 timed rounds) FAIL 0/3. learned / state sort (pooled, worst seed) 1.3302 (CI upper 1.3663) at T100k, 1.3647 (1.3929) at T250k, 1.1309 (1.1424) at T500k, i.e. 13-36 % slower; the constant key (1.11-1.34) and the distance order (1.08-1.32) are also slower than the state sort; the learned order makes about 71 state switches against 23 (the 3 x 24 bucketing); pooled A/A 1.0003-1.0014, half-width 0.08-0.46 %. Record INVALID (load samples 6 and 8, the owner's conversation); recorded as FAIL, not re-timed, because the A/A passed under the same load and the margin is 13-36 % (owner_decisions item 35, [ambigious] [need revision]). Follow-up stays `112b-cost-aware-split`.
