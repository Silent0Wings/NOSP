# Plan: one mesh on the GPU, a predicted on/off mask per spatial cell (idea 121)

**Plan Status:** DONE 2026-11-14: BLOCKED (idea 100's seed-1337 network keeps everything on T100k_1). Was: REDESIGNED 2026-11-13 (owner round 51, items 5 and 6). The gate in section 2 is the redesigned sentence, tagged [ambigious] [need revision] for the owner to read; nothing is run. Backlog: `occlusion-cell-mask-one-mesh`. Folder: `playground/121_occlusion_cell_mask_one_mesh/`.

**Source:** the owner, 2026-11-13: "a variant that predicts a mask, binary 1/0 for whether each spatial partitioning cell should be rendered, so that one mesh exists and the model just predicts the mask, merging culling into spatial partitioning".

## 1. Why

Ideas 96 to 98 draw 31-52 % faster than exact back-face culling (idea 98: 4 % on a real scan), but each camera region keeps its own trimmed copy of the mesh resident on the GPU: 2.24 GB for idea 98's 290k-triangle scan, against about 24 MB for the mesh once. Here the mesh is uploaded once, its triangles ordered so that each spatial cell (idea 79's groups, the leaves of idea 100's tree) is one contiguous index range, and a network predicts per view a 1/0 mask over the cells; the frame draws only the cells marked 1, as ranges of the one shared buffer (glMultiDrawElements). The partition and the culling are the same structure: a cell is either drawn or not.

## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision])

> for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU time on the RTX 3080 (N = 512 repeated draws per timer query) of drawing the predicted cells of the one shared mesh (one glMultiDrawElements over the cells marked 1, the network's mask) / that of exact back-face culling at the camera point alone (idea 100's backface_point arm, drawn in the same rounds on the same views) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one mesh never timed back to back; per tier, a pooled A/A control (two separate uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes are reported; the run ends INCOMPLETE, recorded BLOCKED, when on any mesh and seed the pooled hole share on the cap views exceeds 10 x idea 100's hole budget, or more than 90 % of the views share one mask, keeps or drops everything, or equals the complement of the removable cells. The ratio to the full mesh, the resident GPU bytes of the masked arm against the full mesh (against 1.10 x, reported only), the copies, the cells arm, full over full_copy, the draw ranges, the inference time and the ablations are reported, never gated.

Common rules kept: worst of 3 seeds, the 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109) resampled jointly across a tier's meshes, a pooled A/A control or INCOMPLETE, holes reported (the hole guard above is a guard, not a demotion). Reported, never gated: the ratio to the full mesh (the figure the first version gated), full over full_copy (the first-upload effect), the cells arm (the cell mask against the back-face removal), the resident bytes against 1.10 x (they hold by construction: the masked arm uploads nothing beyond the full mesh and a range table of G x 8 bytes), idea 96's per-region copies, the multi-draw count per view, the mask's inference time, the share of cells drawn, and two ablations of the network (a distance rule and a constant), each with its own tau from idea 100's rule.

## 3. Design

- **The mesh:** one upload per mesh: vertices once, indices reordered by idea 79's group (cell), with a table of (first index, count) per cell. A frame's draw is glMultiDrawElements with the ranges of the cells marked 1, adjacent kept cells merged into one range (fewer draws). No per-view upload.
- **The mask:** idea 100's trained node networks (read from idea 100's run, pinned), the walk with its tau, per view: kept groups -> a (views, G) uint8 mask, computed offline per view by the flow; the inference time per view is reported (idea 100 measured 80-370 microseconds).
- **Arms:** `full`, `full_b` (A/A; the tool always draws them, no '--arm' token), `mask_seedS` (the predicted cells of the one buffer), and reported `copies_seedS` (idea 96-style per-view uploaded copy of the same kept cells, for the time comparison) and `backface_point` (idea 100's baseline, the gate's denominator).
- **Open design point (for the owner):** the masked arm draws every triangle of its kept cells with no per-triangle back-face test, while `backface_point` culls per triangle at the camera point, so on equal cells the masked arm draws more triangles. The gate compares them as the owner chose; the summary shows the kept triangles of both. A hardware-culling variant on the shared buffer would be a different test and needs the owner's word.
- **Memory:** the tool reads back nothing; it adds up the bytes it uploads per arm (vertex and index buffers, the range table) and writes them per arm in the header; the flow reports the 1.10 x figure (not a gate criterion).
- **Tool:** a copy of idea 100's draw tool (`playground/100_occlusion_node_pruning/cpp/`), with an indexed shared buffer and a multi-draw arm. Output as idea 92's draw.csv plus a `ranges` column (the number of draw ranges per view and arm, an integer).
- **Flow:** loads idea 96's flow and idea 100's run by path (as idea 101 does); stages source, tool, tree, mask, draw, score, summary. The mask stage reads idea 100's recorded tau and asserts it against its own recomputation, runs an ONNX warm-up before the timed per-view calls, and ends INCOMPLETE (BLOCKED) before any draw on a degenerate mask or a pooled hole share above 10 x idea 100's hole budget.

## 4. Work split

Haiku workers write the code; nothing is built, run or trained by them. The main session then builds, audits, asks the owner to confirm the gate, and runs.

## 5. Execution log

2026-11-13: planned (owner request).

2026-11-13: implemented by two haiku workers (C++ and Python); nothing built, run or tested. Reports verbatim:

> Files written in `playground/121_occlusion_cell_mask_one_mesh/`: `scripts/mask_core.py`, `scripts/run_flow.py`, `configs/cell_mask.json`, `tests/test_cell_mask.py`, `run_all.bat`, `README.md`. Nothing was built, run or tested.
> 
> **Stages:** source, tool, tree, mask, draw, score, summary.
> 
> **Assumptions to confirm:**
> - Gate has three criteria: the two ratio criteria, plus `memory_ratio_worst_vs_full <= 1.10` so an over-budget mesh fails its tier.
> - Full arms use `full=full` and `full_b=full` (flagged TODO; the brief names no token).
> - Draw ranges are written as `start:count;start:count`.
> - Mask tau uses idea 100's `choose_tau` with its `hole_budget` and `val_fraction`, read from its config.
> - Non-removable cells are always drawn, as in idea 100.
> - Tool name `nosp_x121_cell_mask.exe` and `build-variants/x121/` are placeholders.
> - `--mesh` is assumed to sit inside each mesh's `mesh_args`, as in idea 101.
> - The cpp folder and `build_tool.bat` belong to the other worker.
> - The mask file is one uint8 (views, G) file per seed, shared by the mask and copies arms.
> 
> **Pins:** config pins and `tool_sha256` are empty, so the run stops at source.

> Worker A is done: the tool source, GL helper, CMake project and build script are written under `playground/121_occlusion_cell_mask_one_mesh/cpp/`. Nothing was built or run.
> 
> **Files**
> - `.../cpp/src/nosp_x121_cell_mask.cpp`
> - `.../cpp/src/x121_gl.hpp` and `x121_gl.cpp` (idea 99's GL helper plus `glMultiDrawElements`)
> - `.../cpp/CMakeLists.txt`, `.../cpp/build_tool.bat` (output `build-variants/x121`)
> 
> **CLI**
> `nosp_x121_cell_mask --max-group N --poses CSV --view-rows FILE --out PREFIX --fovy F --warmup W --repeats R --draws N --order-seed S --arm NAME=mask:PATH --arm NAME=copies:PATH --arm NAME=backface_point [--mesh OBJ] [--width --height] [--no-discrete] [--allow-battery]`, plus `--self-check`.
> 
> **Output**
> - `PREFIX_draw.csv`: `view,entry,arm,kept_triangles,median_ns,min_ns,ranges`. Header lines carry `bytes_ARM` and `peak_bytes_ARM` per arm.
> - `PREFIX_upload.csv`: `entry,arm,kept_triangles,upload_ns`.
> - `PREFIX_cpu.csv`.
> 
> **Dropped from idea 100:** bucket arms, net and viewmask arms, labels mode, and the bucket flags.
> 
> **TODOs**
> - TODO(main session): confirm `glfwGetProcAddress("glMultiDrawElements")` loads at run time.
> - The flow must set non-removable (open) groups to 1 in the mask files; the tool draws exactly what the mask says.
> - The order rule is per unit, not per buffer: mask arms share `full`'s buffer but are not kept apart from it, because that is infeasible with several mask arms.
> - `backface_point` with nothing removed uploads a full copy, where idea 100 reused the full mesh.
> - Vertices are welded positions only, as idea 99; the raylib default-shader uniforms are copied from idea 99 and untested.

2026-11-13: pre-run audit (fable, read-only), verbatim:

> **Idea 121 audit (read-only)**
> 
> **S0 — verdict unearned or wrong**
> 
> 1. Gate baseline is the full mesh, not culling. Idea 100's own run already shows net / full = 0.50-0.60 on every tier (`playground/_output/100_occlusion_node_pruning/full/09_summary/gate_summary.md:19-23`). Any mask that drops anything passes "< 1"; the real question (one-buffer multi-draw vs idea 96 copies, vs backface_point) is "reported only" (`mask_core.py:36-45`). Fix: gate against `backface_point` (as idea 100) or against `copies_seedS`, with full-mesh ratio reported.
> 2. No degenerate-arm guard. A mask that is 0 on every removable cell makes the ratio tiny and passes; holes are reported only (`run_flow.py:380-388`). Fix: in `mask_stage`, end INCOMPLETE when pooled hole share on the cap views exceeds idea 100's `hole_budget` by a factor (say 10x), or when `share_drawn` is 0/1 on all views, or when the mask equals `~removable` row-for-row.
> 3. Memory criterion is a tautology: `totalBytes[mask] = fullBytes + G*8` by construction (`nosp_x121_cell_mask.cpp:845`), so `memory_ratio_worst_vs_full <= 1.10` can never fail. Keep it reported, drop it from `GATE_SPEC` (`mask_core.py:53-54`), or the GateSpec counts a criterion that carries no information.
> 
> **S1 — must fix before any run**
> 
> 4. `arm_tokens` emits `--arm full=full` and `--arm full_b=full` (`mask_core.py:97`); the tool rejects the reserved names `full`/`full_b` in `NameIsValid` (`nosp_x121_cell_mask.cpp:263-269`) → exit 2 on every mesh. Fix: drop the two tokens (the tool always draws the full units); update `test_arm_tokens` (`tests/test_cell_mask.py:59-64`).
> 5. `ranges` column mismatch: the tool writes an integer count (`%zu`, `.cpp:1022`); the flow parses `start:count;...` (`mask_core.py:172-187`, `run_flow.py:205`) → ValueError → StepFailed. Score uses `len(r["ranges"])` (`run_flow.py:480`). Fix: parse an int, use it directly as `queries_per_view`; delete `parse_ranges`/`merged_ranges` or mark them unused.
> 6. Idea 101's lesson repeated in `arm_tokens` docstring "TODO(main session)" and `parse_ranges` "assumption"; both were wrong. Also README line 39 and plan line 42-43 document the wrong CLI.
> 
> **S2**
> 
> 7. No ONNX warm-up before the timed per-view loop (`run_flow.py:370-374`); idea 100 added one (`100/run_flow.py:373`). First view's time includes session build; `inference_us_mean` inflated.
> 8. `tau` is recomputed (`run_flow.py:364-368`) instead of read from idea 100's `trained[m][s]["tau"]`; deterministic, but any drift in `predict_keep` makes the mask differ from idea 100's pinned result silently. Read and assert equal.
> 9. Timing fairness: mask arms draw the same VAO as `full` (vboA, first-allocated); copies are fresh per-view uploads. Idea 103's first-object bias applies to the mask-vs-copies comparison (reported only). Note in summary, or alternate the shared buffer between A and B per seed.
> 10. `PARAMS.common.pinned_sha256` covers only `CFG["pins"]` + tool, not `group_pins`/`idea100_pins`/state pins (`run_flow.py:593`); a resumed run can skip `source` onto changed label/ONNX files. Add them.
> 
> **S3**
> 
> 11. Cost: idea 100's draw was 2930 s for 4 arms; here 9 units (7 partial) ≈ 1.5-2 h, mask stage minutes. Feasible.
> 12. GPU memory ≈ 3 x full mesh (two fulls + one per-view copy at a time) < 60 MB. Fine.
> 13. CLI, header keys (`renderer`, `adjacent_same_mesh`, `power_*`, `order_seed`, `warmup`, `repeats`), `bytes_ARM`, pins file names, x79 API, `--fovy` check, order rule, N=512, glFinish placement, no allocation in timed loop: all verified correct. Gate text matches plan verbatim. Leakage: tau on held tenth of training poses only; cap views untouched. Quick mode uses `quick_seeds`.
> 14. `GateSpec` quick `expected_units=1` vs `min_units=3` → quick is always INCOMPLETE (intended, never a verdict).
> 15. `TODO(main session)`: `glMultiDrawElements` loading (`x121_gl.cpp:72`) is fine (GLFW loader, GL 1.4 core).
> 
> **NEEDS REDESIGN** — the gate as written passes by construction (S0 1-3: full-mesh baseline already known to lose by 40-50 %, no hole guard, tautological memory rule); S1 4-5 would crash the draw stage on the first mesh.

2026-11-13: fixes after the pre-run audit (worker)

- Gate redesigned (owner round 51 item 5): the baseline is exact back-face culling at the camera point (`backface_point`), not the full mesh; the full-mesh ratio, the 1.10 x memory figure, the copies and the ablations are reported only; the memory criterion is dropped from GATE_SPEC (it holds by construction).
- Guards added in the mask stage (S0 2): a pooled hole share above 10 x idea 100's hole budget, and a degenerate mask (same on every view, keeps or drops everything, or the complement of the removable cells) each end INCOMPLETE, recorded BLOCKED, before any draw.
- Distance-rule and constant ablations added, reported only, with idea 100's tau rule on the same calibration poses.
- S1 4: the `full=full` and `full_b=full` tokens are dropped (the tool draws the full arms itself); `arm_tokens` emits per-view arms only.
- S1 5: the `ranges` column is read as an integer count; `parse_ranges` and `merged_ranges` are deleted with their tests.
- S2 7: ONNX warm-up before the timed per-view loop. S2 8: tau read from idea 100's trained record and asserted equal to the recomputed value.
- S2 10: the params digest now covers the source runs' state.json, groups.csv and idea 100 label and network files, both modes.
- S3 6: README and plan text corrected to the tool's CLI. Stale PROPOSED wording removed from the README, run_all.bat and the config comment.
- Not fixed, with reasons: S2 9 (the shared buffer is the first-allocated VAO for every mask arm; alternating it needs a tool change, left as a noted bias); the tool's `glMultiDrawElements` loading and the raylib uniforms are unbuilt (TODO(main session)); the config pins stay empty until the main session fills them.
- Open for the owner: the masked arm has no per-triangle back-face test (see section 3); the gate as chosen compares it with one that has.
- Cost estimate: about 2 hours of GPU time for the draw stage (9 arms per mesh, 9 meshes, 25 rounds of 512 draws per arm per view, idea 100's draw was 2930 s for 4 arms), the mask stage minutes on the CPU; resident GPU memory about 3 x the full mesh, under 100 MB.

2026-11-13: fixes after the re-audit (worker)

- S1-1 (first-upload bias): backface_point now draws from a resident index buffer on the full vertex buffer; the kept indices are written with glBufferSubData before each view's timing (untimed). New reported unit `full_copy` (a fresh upload of the full mesh per view), so full / full_copy shows the first-upload effect.
- S2-2: new reported arm `cells_backface_seedS` (kept cells plus exact per-triangle back-face removal, idea 100's net arm), drawn the same way; the summary splits masked / cells and cells / backface_point.
- S2-3: a view where a mask draws nothing (counted per mesh in the mask stage, left out of every arm), or where the tool finds an arm empty (header skipped_rows, skipped in every arm equally), no longer reaches an empty query. A mesh with no usable view is BLOCKED.
- S2-7: the degenerate guard also BLOCKs when more than 90 % of the views share one mask; the gate sentence and section 2 say so.
- The summary marks a PASS UNEARNED when the distance rule or the constant draws no more cells than the network (medians over the tier's meshes); the ablations are not timed, so 'as fast' is read as cells drawn. The verdict string is unchanged; the label and the note carry UNEARNED.
- Tool: kind `cells:` added, reserved name `full_copy`, unit numbering moved (kFirstArm = 3). Not compiled (brief: no build); the C++ is read by the main session's build and audit.
- Cost estimate revised: 13 units per view instead of 9 (about 3 hours of draw time); resident GPU memory still under 100 MB.

2026-11-14 (main session): built clean into build-variants/x121 (10 s); 90 pins filled (tool, idea 96/95/100 states, 9 groups.csv, idea 100 labels and ONNX models, code pins); --self-check ok; 43 tests pass. Quick run (wiring only, never a verdict): every stage ran; INCOMPLETE on the quick A/A (median 1.0543, half-width 8.7 %, 1 mesh x 3 rounds), hardware record INVALID; reported quick figures: masked / backface_point 1.98, masked / full 1.91 (a warning, not a result). Full run next (about 3 h).

2026-11-14: BLOCKED 2026-11-14 (full run, hardware record VALID): the network-must-decide guard ended the run INCOMPLETE before the draw: on T100k_1, idea 100's seed-1337 network keeps every cell (share drawn 1), the same degenerate network that blocked idea 103 and that idea 100's own record notes. Other meshes decide (e.g. T100k_3: 41-47 % of cells drawn, holes 0.05-0.27 %). No fix inside idea 121 exists short of loosening the guard (owner round 51 item 9 forbids it) or changing the gate's worst-of-3-seeds rule, and an unchanged re-run is deterministic, so it is recorded BLOCKED [ambigious] [need revision]. The quick run had shown masked / full 1.91 and masked / backface_point 1.98 (3 rounds, never a verdict).

2026-11-16 (owner goal, owner_decisions items 56-57): now reads idea 136's networks (idea 100's networks with the usable-network rule; T100k_1 seed 1337 is train seed 1340); gate unchanged.
- 2026-11-17 (tools/runq/record_verdict.py): full run FAIL 0/3: median_ratio_vs_backface 1.0897 at T100k, 1.1764 at T250k, 1.1213 at T500k; ci_upper_vs_backface 1.0946 at T100k, 1.1880 at T250k, 1.1407 at T500k; pooled A/A ratio 1.0000-1.0001, half-width 0.0001033-0.0002256. Hardware record VALID. owner_decisions item 98.
