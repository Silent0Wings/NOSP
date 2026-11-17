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
| paths | idea 99's camera paths at each step (`split_camera_paths`, the only random draws) | no |
| live | the tool per speed and mesh; header, frame rows and guards checked | renderer not RTX 3080, power, a guard fails at the gate speed |
| score | per speed and tier: pooled A/A, pooled worst-seed medians with joint CIs | a control fails, a tier has under 3 meshes |
| summary | GateSpec over the tiers at the gate speed; unearned note; gate_summary.md | no |

Exit codes follow `playground/PLAYGROUND_RULES.md`: 0 PASS, 4 FAIL, 3 INCOMPLETE, 1 ERROR, 2 environment.

GPU memory: one mesh (9 floats and 3 indices per triangle, 48 bytes per triangle) plus the host range tables (per net arm,
slots x groups x 12 bytes). The header reports both; the flow checks the mesh against the 6 GB limit.

## 4. Work split and files

Folder `playground/125_occlusion_live_cache_rebuilt/`:

- `README.md` (hand-written; no generated idea-card block)
- `run_all.bat`, `configs/live_cache_rebuilt.json` (gate numbers; pins empty until the main session fills them)
- `scripts/run_flow.py` (Pipeline), `scripts/live_rebuilt_core.py` (pure functions)
- `tests/test_live_rebuilt.py` (pure tests and text checks; no GPU, no built tool)
- `cpp/CMakeLists.txt`, `cpp/build_tool.bat` (target `build-variants/x125`)
- `cpp/src/nosp_x125_live_rebuilt.cpp` (tool), `cpp/src/x125_layout.hpp`, `cpp/src/x125_cache.hpp`, `cpp/src/x125_camera_net.hpp`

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
