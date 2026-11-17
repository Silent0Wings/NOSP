# Plan: occlusion live cache, rebuilt (idea 125)

## 1. Idea

Idea 99 failed (a frame about 17 times the full draw) not on the network but on the work around it: a cache miss rebuilt the
whole mesh inside the frame (features for every group, a removal pass over every triangle, an index rebuild, an upload and a
wait). The audit `.ignore/audit/audit_2026-11-14_052023.md` puts 97 % of the frame cost in misses (6 % miss rate x 5.4 ms).

Idea 125 keeps idea 99's camera paths, its ball cache and its timing loop, and changes the miss:

- a miss runs idea 100's 5-feature camera network ONCE (onnxruntime, bound tensors, session opened before the timed loop), walks
  idea 100's tree with its tau to a per-cell keep mask, and writes the kept cells' draw ranges into the slot;
- the one shared mesh of idea 121 (triangles ordered by idea 79's groups, uploaded once) is drawn with one glMultiDrawElements
  over the kept ranges; nothing else is rebuilt or uploaded;
- a hit is a camera inside a stored ball (no same-cell key test, audit CODE-01); eviction is least recently used.

The question for the owner: does a synchronous, cheap miss let a live cache beat the full mesh draw? The answer is a gate, not
a claim: the gate is in section 2 and is PROPOSED.

## 2. Gate (PROPOSED 2026-11-14, [ambigious] [need revision]; the owner confirms before any run)

The gate sentence, as it is coded in `scripts/live_rebuilt_core.py` (GATE):

for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 99's 8 camera paths per mesh at a direction step of 0.03 rad per frame (240 frames each, seed 20261299, frames inside idea 89's far shells and cap), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled per-frame cost (CPU cache work including feature building, inference, mask walk and draw-list upload, plus the GPU draw time) of the live arm / the full mesh's GPU draw time < 1, and the upper end of its 95 % bootstrap CI (10000 resamples, seed 20261109, resampled as idea 99 resamples) < 1. Per tier, a pooled A/A control (full_b / full) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, if the renderer is not the RTX 3080, or if the network decides nothing (on any mesh and seed: the same mask on every miss, every cell kept, or every removable cell dropped), the verdict is INCOMPLETE, recorded BLOCKED. A PASS where the constant ablation is at least as fast as the live arm (worst seed) is recorded unearned with the verdict kept. Holes are reported only.

Choices the owner must confirm (multiple choice, as the memory rule asks):

- **Speed.** The gate uses 0.03 rad per frame (idea 99's step, for comparison). 0.015 and 0.0075 rad per frame (audit INFER-02) are reported only.
- **Constant ablation.** One fixed mask: a cell is kept when at least 0.5 of idea 100's training poses see it, non-removable cells always on. "Training keep share" is read as the visible share of the training labels. [ambigious] [need revision].
- **All-cells ablation.** Every cell through the same multi-draw. It isolates the multi-draw overhead; it is reported, never gated.
- **Cost estimate.** Scaled from idea 99's measured live stage (6679 s, 6 units per mesh) to 7 units per mesh and 3 speeds: about 6.5 h, over the 6 h limit. The full run as written is therefore BLOCKED by its own estimate unless the owner drops the two reported speeds from the full run (about 2.2 h) or raises the limit. [ambigious] [need revision].

## 3. Design and stages

Units per mesh (per speed): `full`, `full_b` (A/A), `net_seed<S>` for idea 100's three seeds (1337, 2024, 7), `constant`,
`all_cells`. The tool draws them in idea 80's order, one std::mt19937 stream seeded by 20261299.

Miss path (one camera, one net arm):

1. lookup: the first used slot whose ball holds the camera (`BallCache::Find`); every frame, timed as `lookup_ns`.
2. miss only, timed as separate phases:
   - `features_ns`: idea 100's five camera features (unit direction, log distance over the unit radius, bias);
   - `infer_ns`: one run of idea 100's graph (input `camera`, output `keep_prob`, one value per tree node);
   - `walk_mask_ns`: idea 100's walk with its tau (a tested node with keep_prob >= tau tests its children; a leaf keeps its
     group), the non-removable cells added, and the draw ranges of the kept cells (`FillRanges`);
   - `upload_ns`: the range table is copied into the slot, then a GL wait closes the miss. glMultiDrawElements takes host
     arrays of counts and offsets, so no GPU buffer is written. [ambigious] [need revision]: the GL wait follows idea 99 and
     may be empty.
3. `cpu_ns` = the sum of the phases of the frame's first timed round. `gpu_ns` = GL_TIME_ELAPSED of 64 draws, divided by 64, as
   ideas 99 and 121.

Ball radius: idea 99's rule, `scale x 2 x distance x sin(covering / 2) x (1 + margin)`, with idea 95's covering radius.

Zero allocation in the timed loop (audit CPP-01): every buffer is sized before the loop; the test
`tests/test_live_rebuilt.py` greps the marked span of the tool for allocating calls.

Warm-up (audit INFER-03): one untimed network run and one untimed miss per net arm, then the cache is cleared.

Guards, written to the frames header per net arm and read by the flow: misses, distinct masks (FNV-1a over the mask), misses that
kept every cell, and misses that dropped every removable cell. Any of them decides the arm INCOMPLETE (section 2).

Stages (`scripts/run_flow.py`, a Pipeline):

| stage | what it does | ends INCOMPLETE when |
|---|---|---|
| source | reads idea 96's inputs, idea 95's prepare and idea 100's labels and networks, pinned | a pin is empty or changed; an ONNX model is not idea 100's |
| early | full mode: idea 121's verdict key metrics (`median_ratio_vs_full_<tier>`) | none exists ("run idea 121 first"), or its multi-draw loses to the full draw in a tier |
| tool | the tool at its pin, then `--self-check` | not built or not pinned |
| estimate | full mode: idea 99's live stage time, scaled (section 2) | over 6 h ("estimated N h") |
| tree | idea 100's tree (node_core.build_tree over idea 79's group centroids), removable flags, constant mask | no |
| weights | (2026-11-16) per mesh and seed: the pinned ONNX as the tool's native weight files (f32 hidden; f32 / f16 / int8 output layer) | the graph is not ReLU layers + one sigmoid layer, or its width is not the tree's node count |
| paths | idea 99's camera paths at each step (`split_camera_paths`, the only random draws) | no |
| infer | (2026-11-16) per mesh: `--bench-infer` on held-out bench paths; ort at 1 / 4 / 8 threads and native f32 / f16 / int8, timed cold, checked against ort at 1 thread; the engine picked and logged | no (ort at 1 thread is always eligible) |
| live | the tool per speed and mesh; header, frame rows and guards checked | renderer not RTX 3080, power, a guard fails at the gate speed |
| score | per speed and tier: pooled A/A, pooled worst-seed medians with joint CIs | a control fails, a tier has under 3 meshes |
| summary | GateSpec over the tiers at the gate speed; unearned note; gate_summary.md | no |

Exit codes follow `playground/PLAYGROUND_RULES.md`: 0 PASS, 4 FAIL, 3 INCOMPLETE, 1 ERROR, 2 environment.

GPU memory: one mesh (9 floats and 3 indices per triangle, 48 bytes per triangle) plus the host range tables (per net arm,
slots x groups x 12 bytes). The header reports both; the flow checks the mesh against the 6 GB limit.

## 3b. Inference rework (2026-11-16, owner request)

Owner verdict: "the ideas look very good, the implementation is bad: no optimisation, no speed-up, no fallback behaviours". The
audit (`inference_audit_2026-11-16.md`) put miss inference at 55-100 % of the time budget. The rework changes only how the miss is
computed and reported. The gate, its arms, seeds, thresholds and the A/A control are unchanged.

What changed (tool `cpp/src/nosp_x125_live_rebuilt.cpp`, new `cpp/src/x125_native_mlp.hpp`, flow, core, config):

1. **Per-phase timing, per frame.** Columns lookup_ns, features_ns, infer_ns, walk_mask_ns, ranges_ns (the index work: FillRanges
   written straight into the slot), upload_ns (the slot record), cpu_ns (their sum, as before), draw_submit_ns (the CPU time of
   issuing the draw; reported, NOT in cpu_ns), gpu_ns. Also hit / fallback flags, units_evaluated and unsure_units.
2. **Inference cut.**
   - onnxruntime: explicit intra-op threads (`--ort-threads`), inter-op 1, sequential, ORT_ENABLE_ALL, fixed (1, 5) -> (1, N)
     bound tensors, a warm session.
   - Native engine (`--engine native`): float32 AVX2/FMA hidden layers (5 -> 256 -> 256 -> 256, about 132 k multiply-adds) and a LAZY
     output layer. Only the rows of the nodes the walk tests are read (idea 136's walks test 42-100 % of the nodes, median about
     88 %). The row is float32, float16 (F16C) or int8 (per-row step).
   - Conservative margin. The weights stage stores each row's largest weight error e_k. With exact float32 hidden values h,
     |logit error| <= e_k ||h||_1, so a node is kept when logit + margin >= logit(tau). The native walk therefore never drops
     a node the float32 network keeps; unsure nodes cost extra drawn cells, never holes.
   - The engine is picked by measurement in the infer stage. Held-out bench paths (seed 20261325, 2 x 120 frames, never the
     timed paths) are run with the caches flushed (64 MB) before every call, because a live miss finds the weights cold. The pick
     is the fastest engine whose extra dropped cells are at most 0.05 % and extra kept cells at most 2 % of the reference's kept
     cells (ort at 1 thread). The table and the pick are logged per mesh.
3. **Idea 99's lesson kept.** There is no per-triangle mask and no index rebuild. A miss writes host count / offset arrays over
   the fixed per-group index ranges of the one shared mesh, drawn by glMultiDrawElements. The glFinish that closed idea 99's miss
   is removed: nothing on the GPU is written, so nothing needs a wait. The tests check that the miss path and the timed loop
   hold no upload, index rebuild, wait or allocation.
4. **Fallback with its share reported.** Each frame adds 0.25 x the full mesh's GPU draw time of credit (measured before the loop,
   9 queries, median), capped at 32 frames. A miss runs the network only when the credit is not negative, then pays its measured
   cost (debt allowed). Otherwise it is a FALLBACK: the arm draws its previous ranges (the previous mask; the full mesh before the
   first miss) and tries again next frame. Fallbacks are counted per arm (header `fallbacks_<arm>`, column `fallback`). The summary
   reports the hit / ran / fallback shares and the fallback share of the misses.
5. **Lookup.** The arm's last slot is tested first (`Find(..., hint)`), so the usual hit costs one ball test instead of a scan of
   512 slots.
6. **Counted ratio beside the gate.** For each mesh and arm, the summary reports (cache work + inference + live draw) / full draw,
   with its CPU and GPU parts and the network time per frame (infer + walk).

Expected effect on the counted ratio (estimate, not measured):

- Idea 136's networks have 2.7 k-13.8 k output units x 256 inputs. The output layer is 3-14 MB in float32, which is the
  whole cost of a cold miss.
- Python onnxruntime took 61-306 us per call, with the weights hot.
- Native float16 lazy halves the bytes and skips the untested rows, about 10-15 % more. Expected cold miss cost: about 25-50 us
  (T100k), 60-110 us (T250k), 120-250 us (T500k). Int8 quarters the bytes, if its margin keeps fewer than 2 % extra cells.
- At about 6 % misses this is about 1.5-3 / 4-7 / 7-15 us per frame against full draws of 21 / 50 / 93 us. The CPU share
  falls from 0.5-1.0 of the full draw (the audit's 55-100 %) to about 0.08-0.16.
- The lookup hint takes 0.5-1 us per frame (512-slot scans) down to about 20 ns. That alone is 2-5 % of the T100k full draw.
- The budget caps the average network spend at 0.25 of the full draw per frame; the fallback share says what it cost.
- Whether the gate passes still depends on idea 121's multi-draw GPU gain (the early stage) and on the multi-draw's per-range
  submit cost, now reported as draw_submit_ns.

Proposals for the owner (the gate is NOT changed here; [ambigious] [need revision]):

- **P1, count the submit.** Count draw_submit_ns in the gated cost. glMultiDrawElements with hundreds of ranges costs CPU that
  the full arm's single draw does not pay; today the gate leaves it out for every arm.
- **P2, check holes on fallback frames.** A fallback frame draws a mask outside its ball. Holes are reported only and not
  measured, so the owner may want a hole check on fallback frames, or the fallback set to the full mesh (no holes, slower)
  instead of the previous mask.
- **P3, the budget value.** 0.25 x full draw per frame, capped at 32 frames, is a design value, not tuned. A larger share means
  fewer fallbacks and more CPU.
- **P4, the time estimate.** The cost estimate does not include the infer stage, about 30 s per mesh (240 frames x up to 6
  engines x 3 seeds, with a 64 MB flush each).

## 4. Work split and files

Folder `playground/125_occlusion_live_cache_rebuilt/`:

- `README.md` (hand-written; no generated idea-card block)
- `run_all.bat`, `configs/live_cache_rebuilt.json` (gate numbers; pins empty until the main session fills them)
- `scripts/run_flow.py` (Pipeline), `scripts/live_rebuilt_core.py` (pure functions)
- `tests/test_live_rebuilt.py` (pure tests and text checks; no GPU, no built tool)
- `cpp/CMakeLists.txt`, `cpp/build_tool.bat` (target `build-variants/x125`)
- `cpp/src/nosp_x125_live_rebuilt.cpp` (tool), `cpp/src/x125_layout.hpp`, `cpp/src/x125_cache.hpp`, `cpp/src/x125_camera_net.hpp`, `cpp/src/x125_native_mlp.hpp` (2026-11-16: the native network)
- `tests/test_rework_inference.py` (2026-11-16: the rework's pure tests and text checks)

Reused, never edited: idea 96's flow and its tiers and pooled core (imported by path); idea 100's `node_core.py` (imported by
path); idea 121's `x121_gl.hpp` and `x121_gl.cpp` (compiled by path into this tool); idea 79's topology, groups, removal and
contract sources (compiled by path); the engine's libraries and `PowerStatus`.

Not reused: idea 99's onion cache (its key test is the audit's CODE-01 finding; a new ball cache is in `x125_cache.hpp`); idea
99's per-group features and removal (the miss no longer does them); idea 121's per-triangle copy of its layout helpers (they sit
in idea 121's anonymous namespace, so the layout is copied into `x125_layout.hpp`).

Main session, before any build or run: fill the pins in `configs/live_cache_rebuilt.json` (state, ONNX, label, group and idea 99
state files; the code pins of this idea's files after the last edit); build with `cpp/build_tool.bat`; pin `tool_sha256`; then
the owner confirms the gate (section 2).

## 5. What this does not say

- It does not say the network is right for a camera far from every trained ball: a live ball outside the training range is not
  measured here (holes are reported only).
- The CPU work and the GPU draw are added, as if they never overlapped; a real frame overlaps them.
- The paths are synthetic, and the bootstrap resamples only 8 of them, so the CI is wide by construction.
- The miss is synchronous. Idea 122 owns the asynchronous version; this idea measures the cheap synchronous miss only.
- The constant ablation is the best fixed answer from the training labels, not a random one.

## 6. Execution log

- 2026-11-14: coded by a haiku worker from ideas 99 and 121; nothing built or run.
- 2026-11-16 (owner goal, owner_decisions items 56-57): now reads idea 136's networks (idea 100's networks with the usable-network rule; T100k_1 seed 1337 is train seed 1340); gate unchanged.
- 2026-11-16 (owner request, inference rework): per-phase timing per frame; explicit onnxruntime threads (1 / 4 / 8 measured in the new infer stage, pick logged) with ENABLE_ALL; a native AVX2 network with a lazy f32 / f16 / int8 output layer and a conservative margin; no GPU wait on a miss; last-slot-first lookup; a per-frame budget with a previous-mask fallback and its share reported; the counted ratio reported beside the gate (section 3b). Gate unchanged. Not built, not run; tool_sha256 and this idea's script pins emptied for the main session.
- 2026-11-16 (owner request, inference rework, self-check fix): the built tool's --self-check failed "LazyWalk with a float32 output layer is idea 100's walk". Cause: NativeMlp::LoadFromBytes was not transactional, and the self-check ran its negative loads (wrong width, truncated) on the network under test, leaving only its hidden layer, so Logit() read the hidden layer as the output layer. Fix: the load parses into a local list and commits only on success; the negative loads use their own object. The walk rule itself was correct.
- 2026-11-17 (tools/runq/record_verdict.py): full run PASS 3/3: median_ratio_vs_full 0.8431 at T100k, 0.8708 at T250k, 0.7471 at T500k; ci_upper_vs_full 0.8588 at T100k, 0.8843 at T250k, 0.7580 at T500k; pooled A/A ratio 1.0000-1.0002, half-width 1.911e-05-0.0001273. Hardware record VALID. owner_decisions item 101.
