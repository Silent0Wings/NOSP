# Plan: a learned draw order for early depth rejection (idea 104)

**Plan Status:** DONE 2026-11-13: FAIL (learned order no faster than front-to-back, more overdraw). Was PLANNED 2026-11-13. Implementation only (owner, 2026-11-13: "no running, just coding"). The gate was declared by the owner in round 50 and redesigned in round 51 (item 5): the depth buffer is cleared before each draw, in every arm. Fixes after the pre-run audit applied 2026-11-13 (worker). Not built, not run. Backlog: `occlusion-draw-order`. Folder: `playground/104_occlusion_draw_order/`.

**Source:** the owner's request of 2026-11-13: ideas that use spatial-partition data plus views from the camera to optimise X (occlusion queries, level of detail, ray tracing, draw order, streaming); "same flow, new sub agents, wire the new ideas, no running, just coding".

## 1. Why

With the depth test on, pixels behind what is already drawn are rejected before shading. Drawing the biggest occluders first rejects the most. A network that reads the camera position ranks tree nodes by how much they hide, and the groups are drawn in that order.

## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision])

Round 50 gate, redesigned by the owner in round 51 (item 5, the answer for idea 104: clear the depth buffer before each of the 512 draws, in every arm, so every draw sees the order effect; the clear is timed equally in all arms). The sentence below is the new gate, written before any run, for the owner to read.

> for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU time (N = 512 draws per timer query, the depth buffer cleared before each draw in every arm) of drawing all of the mesh's groups in the network's node order / in front-to-back order of the node boxes' nearest points, with a fragment shader of fixed cost (64 dependent arithmetic steps per pixel, so rejected pixels matter), < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (front-to-back drawn from two uploads) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. Overdraw is reported.

Network-must-decide guard (owner round 51 item 3; re-audit item 4, 2026-11-13; not a gate criterion): the run ends BLOCKED (INCOMPLETE, never a verdict) when, on any mesh and seed, more than 90 % of the views share one learned order, or more than 90 % of the views have the learned order equal to front_to_back. An order draws every group, so "keeps or drops everything" does not apply. The mean rank distance of the learned order from front-to-back is reported per seed.

Reported ablations (never gated): the `constant` arm is order_groups(zeros, tree), the leaf order, one order for every view: the network with a constant output. The distance rule the network replaces is the `front_to_back` arm itself. A PASS is marked UNEARNED in the summary where the constant arm is at least as fast as the learned arm in some tier (main-session rule). The clear-only query (N depth clears per view, no draw) reports the clears' share.

## 3. Design (frozen interfaces for the workers)

Shared basis (frozen): idea 96's 9 merged meshes (T100k, T250k, T500k) and their poses through idea 96's flow, loaded by path as idea 97 does; idea 100's tree over idea 79's groups (`playground/100_occlusion_node_pruning/scripts/node_core.py`: `build_tree`, `node_labels`, `walk`, `camera_features`) and its per-pose ray-visibility labels (its tool's `--mode labels`); idea 93's pooled_core for the per-tier pooled median and joint CI; the RTX 3080 with idea 92's power, renderer and order-rule checks. Holes are reported only.

- Labels (`--mode labels`): per training pose, render the full mesh with a group-id attachment (a second colour attachment of the offscreen target, R32UI) and count per idea 100 tree node the final visible pixels of its groups (its occluder score); write (views, N) float32.
- Network: input idea 100's camera_features, output N scores (MSE on log1p(pixels)), trained like idea 100's trainer; scripts/train_mse.py, ONNX input "camera", output "score", one network per seed.
- Order: the flow computes per view a group order with a pure `order_groups(scores, tree)` (children by descending score, groups in leaf order); the baseline `front_to_back(tree, camera)` sorts by distance to each node box's nearest point, the same tree walk.
- Draw (`--mode draw`): per view and arm one index buffer holding every group in the arm's order (fresh upload per view as idea 92), a fixed-cost fragment shader (a GLSL loop of `shader_steps` dependent steps), GL_TIME_ELAPSED around N = 512 draws; arms `front_to_back`, `front_to_back_b`, `learned_seedS`; group orders per view as (views, G) int32 files from the flow (`--order NAME=PATH`); output idea 92's draw.csv columns (read by idea 87's gpu_core) and PREFIX_overdraw.csv (view,arm,overdraw: GL_SAMPLES_PASSED of a depth-only pass divided by covered pixels). Each draw in the timed query is preceded by a depth-buffer clear, the same in every arm.
- Flow (`scripts/run_flow.py`): stages `source` (pins), `tool` (pin, `--self-check`), the idea's data stages, `train` where a network is trained (seeds 1337, 2024, 7, idea 100's trainer style), the timing stage, `score` (per tier, idea 93's pooled_core), `summary` (GateSpec decide). Config `configs/draw_order.json` with empty pins. Pure tests only in `tests/`.

## 4. Work split (pure implementation; no worker builds, runs, trains, tests or uses git)

| Worker | Files (only these), in `playground/104_occlusion_draw_order/` |
|---|---|
| A: C++ tool | `cpp/src/nosp_x104_draw_order.cpp` (plus any `cpp/src/x104_*.hpp/.cpp` it needs), `cpp/CMakeLists.txt`, `cpp/build_tool.bat` |
| B: Python | `scripts/order_core.py`, `scripts/run_flow.py`, `configs/draw_order.json`, `tests/test_draw_order.py`, `run_all.bat`, `README.md` |

The main session then builds, reviews, has a fable audit, asks the owner to confirm the gate (multiple choice), and only then runs.

## 5. Execution log

2026-11-13: implemented by two haiku workers (C++ and Python); nothing built, run or tested. The main session fixes every TODO(main session) and assumption below before any build (round 50).

Worker report (verbatim):

> Worker B wrote the six files for idea 104 in `C:\Users\Gica\Github_Clones\NOSP-\playground\104_occlusion_draw_order\`. Nothing was built, run, or tested. Files:
> - `scripts/order_core.py`
> - `scripts/run_flow.py`
> - `configs/draw_order.json`
> - `tests/test_draw_order.py`
> - `run_all.bat`
> - `README.md`
> 
> Stage list: `source, tool, tree, labels, train, orders, draw, score, summary`. `orders` is an extra stage between the data stages and `draw`.
> 
> Open items marked `TODO(main session)`:
> - **`train`**: the MSE regression trainer is not written. Idea 100's `train_nodes.py` is BCE, so it is not reused. This stage always ends INCOMPLETE, so no run gets past it.
> - **C++ CLI names** (guessed, not confirmed against the C++ worker): labels file `*_node_pixels.f32`, ONNX output name `score`, `--shader-steps`, and the `--mode labels` flags (no `--rays`).
> - **Draw output**: `*_draw.csv` (idea 96's naming), and `G.check_rows` is assumed to accept the new arm names and the extra `overdraw` column.
> - **Config values not fixed by the plan**: `order_seed` 20261104, the network settings copied from idea 100's trainer, and N = 512 (not passed to the tool; `draws` is recorded only).
> - **Pins**: all empty, and `tool_sha256` is empty.

Worker report (verbatim):

> Worker A is done: the C++ tool for idea 104 is written. Nothing was built, compiled or run.
> 
> **Files** (all under `playground/104_occlusion_draw_order/cpp/`):
> - `src/nosp_x104_draw_order.cpp`
> - `src/x104_draw_order.hpp` and `src/x104_draw_order.cpp` (pure helpers)
> - `src/x104_gl_timer.hpp` and `src/x104_gl_timer.cpp` (query objects for time and samples)
> - `CMakeLists.txt`, `build_tool.bat`
> 
> **CLI flags** (exact names):
> - Draw mode: `--mode draw` (default), `--mesh`, `--poses`, `--view-rows`, `--out`, `--width`, `--height`, `--fovy`, `--warmup`, `--repeats`, `--draws`, `--order-seed`, `--max-group`, `--shader-steps` (default 64), `--order NAME=PATH` (at least two), `--no-discrete`, `--allow-battery`.
> - Labels mode: `--mode labels`, with `--mesh`, `--poses`, `--view-rows`, `--out`, `--width`, `--height`, `--max-group`, `--node-of-group PATH`, `--nodes N`.
> - `--self-check`. Exit codes 0, 1, 2, 3 as idea 92.
> 
> **Output:**
> - `PREFIX_draw.csv`: `view,entry,arm,kept_triangles,median_ns,min_ns,overdraw`
> - `PREFIX_upload.csv`: `entry,arm,kept_triangles,upload_ns`
> - `PREFIX_cpu.csv`: `view,arm,cpu_ns`
> - `PREFIX_cover.csv`: `view,covered_pixels`
> - Labels: `PREFIX_group_pixels.bin` (float32, rows x G), `PREFIX_labels.bin` (float32, rows x N), `PREFIX_rows.txt`.
> 
> **Interface notes for the Python worker:**
> - Each `--order` file is int32 little-endian, shape rows x G, aligned to `--view-rows`.
> - Each per-view arm reports entry -2.
> - `--node-of-group` is G int32 values, each a node index or -1. The flow must write it from idea 100's tree with the same `--max-group`.
> 
> **Deviations from the plan:**
> - Labels use an RGB stamp in the RGBA8 target, not an R32UI attachment. This limits groups to 16,777,215.
> - `--order` arms do not use the bucket or back-face removal flags from idea 92.
> 
> **TODOs:** none left in code. The overdraw colour-mask path and the shader's loop unrolling are unverified until the first build.

2026-11-13: planned; workers started on implementation only (no build, no run, no training).

2026-11-13: CLI alignment by a haiku worker (flow side only; nothing built or run), report verbatim:

> Idea 104 flow edited to match the C++ tool's flags. Nothing built or run.
> 
> **Mismatches fixed (flow -> tool):**
> - Draw call used `G.tool_arguments` (idea 92). Replaced with an explicit list: `--poses`, `--view-rows`, `--out`, `--width`, `--height`, `--fovy`, `--warmup`, `--repeats`, `--draws 512` (was missing, required), `--order-seed`, `--max-group`, `--shader-steps`, `--order NAME=PATH`. `--allow-battery` only if config says so.
> - Labels call lacked `--node-of-group` and `--nodes` (both required). Added, plus `--width`/`--height`.
> - Labels output name `_node_pixels.f32` -> tool writes `_group_pixels.bin` (rows x G). The flow now sums per tree node itself (new `order_core.subtree_pixel_sums`), since the tool sums per leaf only.
> - `--mesh`: new `mesh_flags` guard. Idea 96's `mesh_args` must be exactly `--mesh PATH`, else the run stops.
> 
> **Not resolved:**
> - Idea 96's `mesh_args` shape is unverified (other idea's folder).
> - Draw CSV columns and header keys are checked by idea 87's `gpu_core`, which I could not read.
> - The flow's group count (groups.csv) must equal the tool's (max-group capped). Size checks catch a mismatch.
> - README "PROPOSED" wording not changed: it is outside the allowed folders.
> - I read the C++ source, read-only, to get the parser; I did not edit it.
> 
> **Config:** `order_seed` is 20261104, not null, so left as is.
> 
> **TODOs:** README wording; `train` stage still unwritten; main session to verify header keys and mesh_args on first run.

2026-11-13: pre-run audit (fable, read-only), verbatim:

> **Audit of idea 104 (`playground/104_occlusion_draw_order/`)**
> 
> **S0 (verdict would be wrong or unearned)**
> 
> 1. `cpp/src/nosp_x104_draw_order.cpp:491-506` — `DrawUnit` clears once, then issues 512 draws of the same full mesh into one depth buffer (raylib sets `GL_LEQUAL`, `rlgl.h:2322`). Only draw 1 of 512 has any order-dependent overdraw; draws 2–512 see a final depth buffer and cost the same in both arms. The measured ratio is diluted ~512x toward 1, so the gate `< 1` with CI upper `< 1` cannot be earned by any order. Fix: `glClear(GL_DEPTH_BUFFER_BIT)` (same cost in both arms) between every draw inside the query, or measure overdraw-sensitive work differently; document that the A/A control bounds the clear's noise.
> 2. `scripts/run_flow.py:427` — `P.UNITS_EXPECTED` is idea 93's **35** (`93_pooled_gpu_draw/scripts/pooled_core.py:36`). Every full run with 9 meshes ends INCOMPLETE. Use `Q.UNITS_EXPECTED`/`Z.UNITS_EXPECTED` (3 tiers) with `Z.tier_shortfalls`, which is already called at line 471.
> 
> **S1 (must fix before any run)**
> 
> 3. `scripts/run_flow.py:408,437` — `G.read_draw_csv` (`87_gpu_draw_culled_buckets/scripts/gpu_core.py:81-86`) requires columns exactly `view,entry,arm,kept_triangles,median_ns,min_ns`; the tool writes an extra `overdraw` column (`nosp_x104_draw_order.cpp:839`) → `ValueError`, draw stage fails. Even with a local reader, `G.series(..., value="overdraw")` (line 441) rejects `nan` (series requires finite > 0). Fix: write overdraw to a separate `PREFIX_overdraw.csv` and read it with the idea's own reader, or add a local CSV reader for the 7-column file.
> 4. `scripts/run_flow.py:312-333` — `train` stage is a stub raising `Incomplete`; no run gets past it. Write the MSE trainer (export input `camera`, output `score`) before any run.
> 5. `configs/draw_order.json:6,30-58` — every pin and `tool_sha256` empty → `source` stage INCOMPLETE. Fill after build.
> 6. `scripts/run_flow.py:289-293` passes `--fovy` in labels mode; tool accepts it, fine. But `mesh_flags` (line 82) is correct only because idea 95's merged meshes always have a path; keep the guard.
> 
> **S2**
> 
> 7. No degenerate-arm guard. If the network scores are constant (or the ONNX collapses), `order_groups` returns pure leaf order, identical on every view; the run would then FAIL rather than pass, but the result would be uninformative. Add in `orders_stage`: fraction of views where `learned == front_to_back` and a per-view rank distance; end INCOMPLETE above a threshold (e.g. identical on > 90 % of views).
> 8. `nosp_x104_draw_order.cpp:700-711` — `LoadMaterialDefault()` is never unloaded; `costMaterial` and `stampMaterial` share `base.maps`. Harmless leak but per idea 92's RAII rule, wrap it.
> 9. Cost estimate: labels ~1224 poses × 9 meshes × (render + 4 MB readback + count) ≈ 5–10 min/mesh, fine. Draw: 108 views × 25 rounds × 5 arms × 512 draws of up to 440k tris non-indexed (~0.5 ms each) ≈ 1 h for a T500k mesh, ~4–5 h total; under 6 h but close. Training 1224 × ~14k nodes output layer (256×14k) is small. GPU memory 5 × ~37 MB, fine.
> 
> **S3**
> 
> 10. `README.md:37,65` and `tests/test_draw_order.py:220-222` assert "gate proposed, not confirmed" while the plan section 2 and `order_core.DECLARED` say owner-declared (round 50). Fix README, drop the stale assertion.
> 11. `scripts/run_flow.py:518` — summary text says "One draw per timer query"; it is 512.
> 12. `configs/draw_order.json:57` pins `train_nodes.py`, which the flow never imports.
> 13. `nosp_x104_draw_order.cpp:246,255` — brace-init `for` over `{"--poses", ...}` needs `<initializer_list>` (idea 92 includes it explicitly); add the include.
> 14. Timing hygiene otherwise matches idea 92 (N = 512, order rule with `previous` across rounds, warm-up per view, shuffled per-view uploads, glFinish per round, allocation outside queries). Leakage: training on `data.train_rows`, orders/draw on `cap_far_rows` only; fine.
> 
> **NEEDS REDESIGN** — the timed unit (512 draws without a depth clear) cannot show a draw-order effect, so even after the S1 fixes the gate is unreachable; fix item 1 and item 2 before any build.

2026-11-13: fixes after the pre-run audit (worker), in playground/104_occlusion_draw_order/ and this plan only; nothing built, run or trained.
- Tool (S0 1, owner round 51): the depth buffer is cleared before each of the N draws inside the timed query, in every arm (GlClearDepth in x104_gl_timer). draw.csv records `# depth_clear=per_draw`.
- Tool and flow (S1 3): overdraw is no longer a draw.csv column; PREFIX_overdraw.csv (view,arm,overdraw) is read by the flow's own reader. draw.csv keeps idea 92's six columns, which idea 87's gpu_core requires.
- Flow (S0 2): the score stage checks the 9 merged meshes; the 35 of idea 93's UNITS_EXPECTED is gone. Tier shortfalls are still checked.
- Flow (S1 4): the MSE trainer is written (scripts/train_mse.py, one network per seed, ONNX input camera, output score). The train stage no longer stops.
- Flow (round 51 item 3): order_core.degenerate_problems in the orders stage; BLOCKED when a learned order is the same on every view or equals front-to-back on every view. Checked before any draw.
- Gate (round 51 item 5): the sentence in section 2 now names the depth clear; order_core.GATE and DECLARED match it, tagged [ambigious] [need revision].
- Config (S3 12): train_nodes.py pin removed (the flow never imports it).
- Tool (S2 8, S3 13): <initializer_list> included; the default material is not unloaded, as in idea 92 (raylib owns it), and the code says so.
- Summary text (S3 11): 512 draws per timer query, the depth clear stated. README and tests: the stale "gate proposed" wording is gone.
- Still open (main session): the pins (source state and group files, node_core.py, tool_sha256) stay empty until the tool is built and the files are final (S1 5). The C++ tool is not compiled yet.
- Cost estimate (assumption, not measured: the audit's 0.5 ms per draw at 440k triangles): 108 views x 25 rounds x 5 arms x 512 draws over the 9 meshes (2.17 million triangles in all) is about 4.7 h; the per-draw clears add about 6 %; labels and training under 0.5 h. Total about 5.3 h, under the 6 h limit. GPU memory: the 5 arm meshes of one view, at about 84 bytes per non-indexed triangle, about 185 MB at most, plus the 1024 x 1024 target; far under 6 GB.

2026-11-13: re-audit fixes (worker), after the coordinator's re-audit (ready after fixes); nothing built, run or trained.
- Config (S1): threads 1 -> 8, as idea 100's trainer.
- Tool: a reported clear-only query per view (N depth clears, no draw), written to PREFIX_clear.csv (view, median_ns, min_ns). Reported, never gated.
- Flow: a reported `constant` arm (order_groups(zeros, tree), the leaf order, one order for every view) drawn beside the others; its pooled ratio to front-to-back is reported per tier and never gated.
- Guard: order_core.degenerate_problems blocks when more than 90 % of views share one learned order, or more than 90 % match front-to-back. The mean rank distance from front-to-back is reported per seed (order_core.mean_rank_distance).
- Summary (main-session rule): a PASS is marked UNEARNED when the constant arm is at least as fast as the learned arm in some tier; the mark is in the decision text and the decide note.
- run_all.bat: the stale "proposed" status is replaced. README: the run paths are repaired.
- Cost (corrected): idea 96 measured 15 to 31 us per full-mesh draw for 90k to 120k triangles. Scaled to the 2.17 million triangles of the 9 meshes, one draw of each mesh takes about 0.55 ms, so about 1.3 h of draws for 108 views x 25 rounds x 6 arms x 512 draws; clears about +10 %; idea 96 overhead about +20 %; labels, training and orders under 0.5 h. Central about 2.2 h (range 1.8 to 2.9 h; the top assumes 100 us per draw on every mesh). Well under the 6 h limit; this is below the 2.5 to 3.5 h the coordinator suggested, because the measured per-draw times give less.
- GPU memory: 6 arm meshes of one view, about 225 MB at most.

2026-11-13, full run: **FAIL**. Full run 2026-11-13 FAIL, 0/3 tiers: pooled learned order / front-to-back 1.0001 (CI 0.9998-1.0005) at T100k, 1.0005 (1.0000-1.0009) at T250k, 1.0005 (1.0002-1.0010) at T500k; pooled A/A 1.0000-1.0001, half-width 0.03-0.05 %; the constant order 0.9995-1.0003 (reported). The learned orders drew more overdraw than front-to-back on every mesh (1.32-1.55 vs 1.25-1.48), so the network learned an order no better than sorting by distance. Hardware record INVALID: the flagged foreign load was the run's own python training process at sample 1 (117 % of a core); kept as FAIL because the A/A holds and the ratios sit at 1 with tight CIs. Reporting bug, not gated: the summary's 'clears' share' column divides one clear by one draw set wrongly (a clear is 0.45-0.52 us against 17-91 us per draw, about 0.5-3 %).

2026-11-14: Re-time 2026-11-14 (draw stage, one clean chain, no commits or agents from this session during the timing): FAIL again, learned / front-to-back 1.0002 (CI upper 1.0006) at T100k, 1.0002 (1.0007) at T250k, 0.9999 (1.0006) at T500k; the constant order 0.9996-0.9997; pooled A/A 1.0001-1.0003, half-width 0.038-0.054 %. Hardware record INVALID: foreign load at 3 of 31 samples (8.7 %, 7.1 %, 9.1 % against an 8 % limit) from a `git` process at about 110 % of a core that this session did not start (source being traced). The verdict stays FAIL with an INVALID record.

2026-11-14: Re-time 3 (2026-11-14, draw stage, silent watcher): FAIL, now on a VALID hardware record: learned / front-to-back 1.0003 (CI upper 1.0006) at T100k, 1.0003 (1.0008) at T250k, 1.0001 (1.0007) at T500k; the constant order 0.9995-1.0002; pooled A/A 1.0000-1.0002, half-width 0.028-0.049 %. The VALID record replaces the INVALID one (owner round 51 item 12); the verdict FAIL stands.
