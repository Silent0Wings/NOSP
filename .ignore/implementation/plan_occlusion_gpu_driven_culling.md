# Plan: learned culling delegated to the GPU (idea 123)

**Plan Status:** DECLARED 2026-11-13 by the owner (round 51 item 6): the gate in section 2 is tagged [ambigious] [need revision] for the owner to read. Not built, not run; the pre-run audit's S0 and S1 are fixed in the code (section 5). Backlog: `occlusion-gpu-driven-culling`. Folder: `playground/123_occlusion_gpu_driven_culling/`.

**Source:** the owner, 2026-11-13: "on the GPU: a global camera variable, the model, the mesh and the mask; model -> mask; mesh + mask -> the improvement; would we reduce the overhead of communication between CPU and GPU? Fully delegated learned culling."

## 1. Why

Idea 100's network decides which tree nodes to drop (PASS, 3-18 % faster than exact back-face culling), but it runs on the CPU and its mask reaches the GPU as data. Idea 99 showed that per-frame CPU work and uploads can erase the gain. Here the whole decision stays on the GPU: the CPU writes only the camera uniform (12 bytes) and a counter reset (4 bytes) each frame; a compute shader runs idea 100's network, a second pass turns node decisions into a cell mask and an indirect draw list, and one indirect multi-draw draws the kept cells of the one shared mesh (idea 121's layout). No mask, index or readback crosses the bus.

## 2. Gate (DECLARED 2026-11-13, owner round 51 item 6; [ambigious] [need revision])

> for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU time on the RTX 3080 of the GPU-driven pass (the network's compute dispatch, the mask and draw-list pass and the indirect multi-draw of the kept cells of the one shared mesh, all inside one GL_TIME_ELAPSED query, N = 64 repeats per query) / that of exact back-face culling at the camera point (backface_point, timed on the same cap views in the same rounds) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1; on every mesh the resident GPU bytes at most 1.10 x the full mesh's plus the network's weights; and the CPU-to-GPU bytes per frame at most 256. Per tier, a pooled A/A control (the full mesh drawn twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes, the renderer is not the RTX 3080, the GL context is below 4.3 (BLOCKED: no GL 4.3), the network decides nothing (on any mesh and seed its mask is the same on every view, keeps or drops every removable cell, or removes nothing beyond what a constant mask removes), or the hole guard trips (on any mesh and seed the pooled share of ray-visible cells that the GPU mask does not draw is above 10 times idea 100's hole budget). The ratio to the full mesh, the other arms and the holes within the guard are reported only.

Guards, each ends the run INCOMPLETE and is never a gate criterion: (a) no GL 4.3 context: the tool exits 5 and the flow records "BLOCKED: no GL 4.3"; (b) the network decides nothing (degenerate, on any mesh and seed); (c) the hole guard: the pooled share of ray-visible cells that the GPU mask does not draw, on the cap views of any mesh and seed, above 10 times idea 100's hole budget (0.001, so 0.01).

Reported, never gated: the GPU-driven pass against the full mesh, the CPU-mask arm (idea 121's, uploaded as data) against backface_point and against the full mesh, the GPU time of the compute passes alone, the distance rule and the constant mask (both ablations), the per-view kept-cell share and its spread, the GPU network's agreement with idea 100's CPU ONNX output (max abs difference, mask mismatches), and the holes within the guard.

[need revision] for the owner: the GPU-driven arm draws whole kept cells and applies no per-triangle back-face test, while the gate's denominator (backface_point) does. The gate can pass only where the network's cell removal beats the back-face savings. A GPU arm that includes the back-face test would be a new design (a per-triangle compute test and the ball veto on the GPU) and a new gate sentence.

## 3. Design

- **Mesh:** idea 121's layout: one indexed upload, triangles ordered by idea 79's group (cell), a (first index, count) table per cell in a GPU buffer.
- **Network on the GPU:** idea 100's trained MLP (5 inputs -> 3 x 256 ReLU -> N sigmoid), exported by the flow to float32 (uint32 L, L pairs (in, out), then W and b per layer). One compute dispatch per layer (mlp.comp, a barrier between layers). The keep probabilities of the first view are read back once, untimed, and compared with onnxruntime (max abs difference reported).
- **Mask and draw list:** one cell pass (cells.comp, one invocation per cell): kept = not removable, or every node on its path from the root has keep_prob >= tau (idea 100's walk rule; the ancestor lists are precomputed per leaf). A kept cell writes one indirect command through an atomic counter. The cell's decision is also written per cell, and read back untimed after each view: `PREFIX_gpu_mask_<arm>.bin`, read by the degeneracy and hole guards and by the agreement check against the CPU mask.
- **Draw:** one glMultiDrawElementsIndirectCount (or, without it, glMultiDrawElementsIndirect with dropped cells at count 0) of the kept cells of the shared mesh; no CPU readback in the timed path.
- **CPU-to-GPU traffic:** per frame the camera uniform (12 bytes) and the counter reset (4 bytes), counted by the tool as upload_bytes (16 bytes; the limit is 256).
- **Arms (labels are the names the flow passes):** `full`, `full_b` (A/A); per seed `gpu_net_seedS` (gated), `compute_seedS` (compute passes alone, no draw), `cpu_mask_seedS` (idea 121's, reported), `distance_rule_seedS` (reported; keeps the same number of removable cells as the CPU mask on the calibration poses); `constant_mask` (reported; one row uploaded once); `backface_point` (exact back-face at the camera point with the ball veto, per view uploaded outside the query; the gate's denominator).
- **Tool:** idea 121's tool layout with the GPU pass. The window and its GL context open first: raylib is built from the engine's source at OPENGL_VERSION 4.3 into `build-variants/x123` (the engine's raylib.lib is 3.3). A context below 4.3 exits 5 before any timing (BLOCKED). **Flow:** loads idea 96's flow and idea 100's node_core and train_nodes by path, exports the weights, builds the ancestor lists and removable flags, runs the tool, scores per tier against backface_point.
- **Cost estimate (not timed):** 15 units, 25 rounds (5 warm-up, 20 timed), 64 frames per query, 108 cap views, 9 meshes: about 2 to 4 hours on the RTX 3080 laptop, the masks stage about idea 100's. Resident GPU memory beyond the mesh: under 100 MB (the cell buffers hold a few words per group, the weights a few MB), far below 6 GB.

## 4. Work split

Haiku workers write the code; nothing is built, run or trained by them. The main session builds, audits, asks the owner to confirm the gate, then runs.

## 5. Execution log

2026-11-13: planned (owner request).

2026-11-13: implemented by two haiku workers (C++/GLSL and Python); nothing built, run or tested. Open before any build: the compute passes need an OpenGL 4.3 context, while the engine's raylib may be built for OpenGL 3.3 (the tool then refuses to run); the distance-rule ablation is missing on the C++ side; the flow's tool tokens are guesses. Reports verbatim:

> Wrote the worker B (Python) files in `C:\Users\Gica\Github_Clones\NOSP-\playground\123_occlusion_gpu_driven_culling\`: `scripts/gpu_core.py`, `scripts/run_flow.py`, `configs/gpu_culling.json`, `tests/test_gpu_culling.py`, `run_all.bat`, `README.md`. Nothing was built, run or tested.
> 
> **Stages:** source, tool, tree, weights, masks, draw, score, summary.
> 
> **Assumptions:**
> - The gate is the plan's section 2 sentence verbatim; the four GateSpec criteria are median, CI upper, memory and upload. Memory is (GPU pass bytes minus weights) over full, which matches "1.10 x full plus weights".
> - Weights export assumes idea 100's ONNX is Gemm/Relu/Gemm/Sigmoid.
> - The ablations are my choices: the constant mask keeps the groups carrying all but 0.1 % of training visibility, and the distance rule keeps the same removable-cell count as the CPU mask.
> - An extra `compute_seedS` arm times the compute passes alone.
> - The C++ CLI is unbuilt, so the tool tokens, `--ancestors`/`--removable` flags, header keys and readback file names are guesses, marked `TODO(main session)`.
> - `degenerate` takes a third `removable` argument beyond the plan's signature.

> Worker A files are written under `playground/123_occlusion_gpu_driven_culling/cpp/`. Nothing was built or run.
> 
> **Files:** `src/nosp_x123_gpu_culling.cpp`, `src/x123_gl.hpp/.cpp`, `src/x123_net.hpp/.cpp`, `shaders/mlp.comp`, `shaders/cells.comp`, `CMakeLists.txt`, `build_tool.bat`. CMake embeds the shaders at configure time.
> 
> **CLI:** `nosp_x123_gpu_culling [--mesh OBJ] --max-group N --poses CSV --view-rows FILE --out PREFIX --fovy F --warmup W --repeats R --draws N --order-seed S [--paths FILE --removable FILE] [--rig X,Y,Z --unit R] [--net-arm NAME=WEIGHTS:TAU]... [--mask-arm NAME=PATH]... [--constant FILE] [--backface-point] [--draw-path auto|count|zero]`. `--self-check` runs the parsers, the forward pass and the cell rule.
> 
> **File layouts (little-endian):**
> - Weights: uint32 L, then L pairs (in, out), then float32 per layer: W (out x in, row-major), then b.
> - Paths: per cell, uint32 n, then n node ids, root first.
> - Removable, constant, and mask rows: one uint8 per cell, 0 or 1 (masks are views x cells).
> 
> **Outputs:** `PREFIX_draw.csv` (view, arm, cells_drawn, median_ns, min_ns, upload_bytes), `PREFIX_upload.csv`, and `PREFIX_gpu_keep_NAME.bin` for the first view.
> 
> **TODOs for the main session:**
> 1. The compute passes need a GL 4.3 context. The engine's raylib is probably built with GRAPHICS_API_OPENGL_33, and the tool refuses to run below 4.3.
> 2. Check the camera feature function against idea 100's training code.
> 3. The distance_rule ablation is not implemented.
> 4. The flow must write the weight, path and removable files in these layouts.

2026-11-13: pre-run audit (fable, read-only), verbatim:

> **S0 (verdict unearned)**
> 1. `scripts/run_flow.py:553,603` — the degeneracy guard reads `_gpu_mask_seedS.bin` (per-view GPU mask), but the tool never writes it (`nosp_x123_gpu_culling.cpp:1270-1276` writes only `_gpu_keep_NAME.bin`, first view). The guard the gate hangs on has no input. Fix: tool reads the counter/command buffer per view per net arm (untimed, after the view) and writes `PREFIX_gpu_mask_<arm>.bin` (views × cells uint8); flow reads that name.
> 2. `scripts/gpu_core.py:95-97,129-133`, `run_flow.py:615,645` — the `compute_seedS` arm (compute passes alone) does not exist in the tool; `distance_rule_seedS` is passed as a mask arm, which the tool labels `cpu_mask_<name>` (`nosp_x123_gpu_culling.cpp:928`). `_bytes_of(header, arm)` and `check_rows` fail on every arm name. Fix: tool adds a `--compute-arm` kind (NetCells without Draw) and a `--mask-arm` label without the prefix; or drop both from `arm_names`.
> 
> **S1 (crash / mismatch before any timing)**
> 3. Weight file header: flow writes `L, then L+1 sizes` (`gpu_core.py:182`); tool expects `L, then L pairs (in,out)` (`x123_net.cpp:49-57`). Every weight file is rejected. Fix one side (pairs is simplest: `header = [L] + [in,out per layer]`).
> 4. CLI: flow passes `--arm NAME=kind:PATH@TAU`, `--ancestors`, no `--rig`/`--unit`, no `--backface-point`, no `--constant` (`run_flow.py:523-529`, `gpu_core.py:124-134`); tool wants `--net-arm NAME=WEIGHTS:TAU`, `--mask-arm`, `--constant FILE`, `--paths`, `--rig X,Y,Z --unit R`, `--backface-point`. Tool exits 2 on "unknown argument". Rewrite `arm_tokens` to the tool's syntax; NAME for net arms must be `seed1337` (tool prefixes `gpu_net_`).
> 5. CSV columns: flow expects `(view, entry, arm, kept_triangles, median_ns, min_ns, ranges)` (`gpu_core.py:82`, `run_flow.py:231`); tool writes `view,arm,cells_drawn,median_ns,min_ns,upload_bytes` (`:1344`). Flow also reads header key `upload_bytes_per_frame_<arm>` (`run_flow.py:545`); the tool puts it in the row column. Align `DRAW_COLUMNS` and take upload from the row.
> 6. `x123_net.hpp:73` — `WordsForCells` is a non-inline function defined in a header included by two TUs: LNK2005. Add `inline`.
> 7. GL context: raylib.lib is built OPENGL_33 (`rcore_desktop_glfw.c:1588-1590` requests 3.3 core); NVIDIA returns the requested version for core requests, so `Run` refuses at `:965`. Fix: CMake `add_subdirectory(${NOSP_BUILD}/_deps/raylib-src)` with `OPENGL_VERSION=4.3` into build-variants/x123 instead of linking the engine's raylib.lib.
> 8. Tests lock in the wrong CLI (`tests/test_gpu_culling.py:70-86,254-258` assert `"--ancestors"`, `gpu:PATH@TAU`); rewrite with items 2, 4, 5.
> 
> **S2**
> 9. `cells.comp`/`mlp.comp` `const LayerDesc d = desc[NET_LAYER]` and `const` locals with non-constant initialisers: legal in GLSL 4.3 but drop `const` to be safe across drivers.
> 10. Distance-rule `keep_count` is derived from the CPU mask on the held-out cap views (`run_flow.py:478`): mild held-out use in a reported ablation; derive from the calibration poses instead.
> 11. Memory criterion subtracts the file blob size (header included) while the tool's `bytes_` counts `data.size()*4` (`:1140`); harmless but document, or subtract `arm.weights->Bytes()` reported in a header key.
> 12. Plan says camera 64 bytes; tool counts 12 + 4 (`:106-107`). Fine for the gate; note it in the summary.
> 
> **S3**
> 13. Cost: 13 units × 64 frames × 25 rounds × 108 views × 9 meshes ≈ 2-4 h on the RTX 3080; masks stage ≈ idea 100's; GPU memory < 100 MB. Feasible.
> 14. `README.md:40,43` and plan open items still say the C++ tool "is not written" and names are placeholders; refresh after fixes.
> 15. Timing design is sound: N = 64, idea 80 order with per-unit keys, warm-up, `GlFinish` per round, shared `fullA` for full and net arms, no allocation in the timed loop, `backface_point` uploaded per view outside the query.
> 
> Gate text matches the plan verbatim; GateSpec consistent; stages complete; pins and resume fingerprint present; quick mode uses its own seeds; no leakage into tau or the constant mask.
> 
> READY AFTER FIXES (items 1-8 are mechanical alignment, not a design flaw).

2026-11-13: fixes after the pre-run audit (worker). Nothing built, run or timed; the unit tests pass (49). What changed:
- Gate: section 2 redeclared (owner round 51 item 6): the time ratio is against backface_point, not the full mesh (the full-mesh ratio is reported). Guards added: the GL 4.3 check (tool exit 5, flow INCOMPLETE "BLOCKED: no GL 4.3") and the hole guard (pooled hole share above 10 x idea 100's hole budget, INCOMPLETE). The network-decides-nothing guard is kept. `gpu_core.GATE`, `DECLARED` and `GATE_SPEC` match the plan.
- S0 1: the tool writes `PREFIX_gpu_mask_<arm>.bin` (views x cells, uint8) from a per-cell flag buffer (binding 10 of cells.comp), read back untimed after each view. The flow reads it for the degeneracy and hole guards.
- S0 2: the compute-only arm exists (`--compute-arm`); mask arms are labelled by their NAME verbatim, so `distance_rule_seedS` is no longer labelled `cpu_mask_`.
- S1 3: the weight header is L, then L pairs (in, out), written by `gpu_core.pack_layers`; the tool's parser is unchanged.
- S1 4: the flow's tool tokens follow the tool's Usage: `--net-arm`, `--compute-arm`, `--mask-arm`, `--constant` (one row), `--backface-point`, `--paths`, `--removable`, `--rig`, `--unit`. Net arm names are `gpu_net_seedS`, the labels the flow reads.
- S1 5: the draw CSV is read with the tool's columns (`view,arm,cells_drawn,median_ns,min_ns,upload_bytes`); the upload per arm comes from the row column.
- S1 6: `WordsForCells` is `inline`.
- S1 7: CMakeLists builds raylib from the engine's source (read only) at OPENGL_VERSION 4.3 into `build-variants/x123/raylib43`, and links that raylib instead of the engine's raylib.lib. The tool defines GRAPHICS_API_OPENGL_43, opens its window first and exits 5 below GL 4.3.
- S1 8: tests rewritten to the new CLI and gate.
- S2 9: `const` dropped from the shader locals.
- S2 10: the distance rule's keep count is the walk's removable count on the calibration rows, not the cap views.
- S2 11: the memory criterion subtracts the weights' data bytes (W and b), the same count the tool reports.
- S2 12: the camera is 12 bytes and the counter reset 4 bytes, 16 bytes a frame (plan section 1 corrected).
- S3 14: README (below its generated card) and run_all.bat refreshed. The card is generated from the catalog and still shows the older gate.
- Checked: the tool's camera features match idea 100's `camera_features` (unit direction, log(distance / unit), 1).
- Open: the GPU arm has no per-triangle back-face test (section 2, [need revision]); the pins and `tool_sha256` are empty; cost estimate 2 to 4 hours and under 100 MB beyond the mesh (section 3).

2026-11-13: re-audit fixes (worker). Nothing built or run; unit tests pass (51). What changed:
- S1-1: backface_point no longer uploads per view. Its kept indices are written into a resident index buffer on vboA (`GpuIndexBuffer::Upload`, untimed) before each view, and it draws from that buffer, as idea 121. A new `full_copy` unit (a fresh whole-mesh upload per view, untimed, reported) shows the first-upload effect.
- S2-2: a compute-only arm stops after the cell pass (no draw).
- S2-3: the resume fingerprint covers the source runs' state, group and idea 100 files, and idea 96's and 95's pins.
- S2-4: idea 100's recorded tau is read per network; the flow fails if its recomputed tau differs.
- S2-5: unearned mark: a gate PASS is blocked when the distance rule or the constant mask is at least as fast against backface_point.
- S3-6: `const` dropped from `xi` in mlp.comp. S3-7: one ONNX warm-up before the timed inference loop. S3-8: README score row updated.

2026-11-14: unearned fix (owner round 51 item 8): a PASS that the distance rule or the constant mask matches is recorded as unearned with the verdict kept (summary section and verdict note), no longer BLOCKED; 51 pure tests pass; not built or run.

2026-11-15 (main session): the network-must-decide guard now also runs on the CPU masks in the masks stage, before the draw (the same Q.degenerate rule as the score stage's GPU-mask check, which stays): idea 100's seed-1337 network is constant on T100k_1 and blocked ideas 103, 121 and 122, the last only after 3 h of timing. 51 tests pass; not built or run.

2026-11-16 (owner goal, owner_decisions items 56-57, worker): now reads idea 136's networks (idea 100's networks with the usable-network rule; T100k_1 seed 1337 is train seed 1340); gate unchanged.
