# Plan: idea 140's tile light lists with the network evaluated on the GPU (idea 153)

**Plan Status:** IMPLEMENTED 2026-11-18 (owner request, todo `gpu-infer-rerun-140`), build only: the tool is built and pinned, its self-check passes on the RTX 3080 (every compute pass equals the CPU reference), 31 unit tests pass, the static integrity check is OK. **Nothing is run, trained, timed or measured.** Folder: `playground/153_tiled_lights_gpu_network/`. Variant of idea 140 (parent), not a root; idea 148 is its sibling (the table fix). The gate in section 2 is PROPOSED, not declared: the owner confirms.

## 1. What it is

Idea 140 passed a gate copied from idea 106 that left the inference out. Counted, it loses (owner_decisions item 97), and its baseline was brute force. Two fixes were ordered:

- idea 148: a strong binned baseline and a pose table (no live network);
- **idea 153 (this one): keep the live network, fix where it runs.**

What changes against idea 140:

| | idea 140 | idea 153 |
|---|---|---|
| where the network runs | CPU (ONNX Runtime, or a hand-written AVX2 MLP) | GPU: one compute pass, all 256 tiles of the frame as one batch, weights in a GPU buffer |
| where its answer goes | CPU list, then uploaded | the same pass tests each candidate exactly and writes the per-tile lists into the GPU buffers the shading reads; no read-back |
| training | CPU | GPU (`playground/_shared/gpu_train.py`) |
| inference in the gate | no (reported beside it) | yes: the gated time is the whole call |
| baseline | brute force on the CPU | idea 148's binned assignment on the GPU, and the plain exact pass on the GPU |
| network inputs | 7: eye direction about the light ball, log distance, tile u, v, 1 | 8: the same direction and distance, **the ball's position on the image** (2), tile u, v |
| training views per mesh | 1024 | 8192 (labels exact, by this idea's tool) |

## 2. Gate (PROPOSED 2026-11-18; the owner confirms)

> for every size tier of idea 95 (T100k, T250k, T500k), on each of idea 96's 9 merged meshes with idea 106's synthetic light set (128 point lights), on that mesh's held-out far cap views with idea 106's seeded per-view light offsets (the scenes, lights, views and offsets idea 140 ran, read from its recorded run and pinned), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the time per view of the network arm (the frame's camera data built and uploaded, then one compute pass on the GPU: the network evaluated for all 256 tiles from weights in a GPU buffer, each candidate light tested exactly, the per-tile lists written to the GPU buffers the shading reads; outside the trained range the exact pass; wall time of the calls up to glFinish, so the inference, the submission and the GPU work are all inside) / the same of the binned light assignment on the GPU (idea 148's boundary planes and bit sets, one compute pass, the same camera upload and the same buffers) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, and the same two conditions against the plain exact tile-light pass on the GPU (every light against every tile). Per tier, a pooled A/A control (the binned pass timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, if the renderer is not the RTX 3080, if there is no GL 4.3 context, or if a network decides nothing (the same list on every held-out view, or every exact pair kept or every exact pair dropped on every view), the verdict is INCOMPLETE, recorded BLOCKED. A pre-check runs first, before any training: the exact pass, the binned pass and an oracle pass (the finished lists only copied on the GPU) are timed on the same views; if the room, 1 - oracle / the faster baseline pooled per tier, is under 2 % in any tier, the flow ends INCOMPLETE with that reading. A PASS is recorded unearned when a tier's network arm, timed as single calls each followed by glFinish (p50), is not faster than both baselines timed the same way, or when the network pass serves fewer than half of the tier's held-out views. The holes (pairs of the exact list the network's list misses), the time per decision as p50 / p95 / p99, the GPU timer-query times, the CPU submission time and the oracle are reported only, never gated.

`GateSpec`: every `tier`, criteria `median_ratio_vs_binned < 1`, `ci_upper_vs_binned < 1`, `median_ratio_vs_exact < 1`, `ci_upper_vs_exact < 1`, minimum 3 units, `model_scored=True` (each network file is recorded with its sha256 in `prediction_provenance`). Code text: `gpu_net_core.GATE`.

Choices the owner may want to change (each is one config value or one sentence):

1. **The gated number is wall time** (CPU submission + GPU work, up to `glFinish`), per call from batches of 64 calls. The GPU timer query of the same calls is reported beside it. Alternative: gate on the timer query.
2. **Two baselines, both must be beaten.** The binned pass is the strong one; the exact pass is kept because idea 140's gate was against it.
3. **Holes are not a criterion** (owner's rule). They are counted against the exact pass's lists and reported.
4. **The A/A limits are idea 106's** (0.5 % half-width, 0.25 % from 1). They were set for CPU timings; at GPU microsecond scale they may end the run BLOCKED. If so, that is reported, and the limits are the owner's to loosen.
5. **Shading is not timed** (ideas 106, 140, 148 do not time it either). Every arm writes the same list format.

Settings: seeds 1337, 2024, 7; warm-up 5, repeats 20, 64 calls per sample, 16 single calls per view and unit in the profile pass, order seed 20261118; CI as idea 73.

## 3. Pre-check (done on paper here; the flow's `precheck` stage measures it)

### 3.1 The room, with the parent's numbers

From idea 140's full run (`playground/_output/140_tiled_light_lists_counted/full/11_summary/gate_summary.md`), CPU, per view:

| quantity | measured |
|---|---|
| exact build (brute force, 32 768 pairs) | 60.6 to 61.0 us |
| learned build alone (idea 106's network's list, inference not counted) | 22.9 to 25.3 us (ratio 0.386 / 0.399 / 0.403) |
| saving if the inference were free | about 36 to 38 us |
| small network 7-32-128, AVX2: inference | 29.8 to 30.5 us |
| small network: inference + build over exact | 1.03 / 1.05 / 1.05 (3 to 5 % slower) |
| ONNX Runtime FP32: inference | 177 to 181 us (3.35 to 3.41 x exact); INT8 2.45 x |

So on the CPU the cheapest inference alone cost about 80 % of the whole saving, and the build after it got slower too.

From idea 148: **no number exists.** It is built, not run (`playground/_output/148_tiled_lights_binned_baseline/` does not exist on 2026-11-18). What its code fixes is the test count: 34 boundary planes x 128 lights = 4 352 plane tests, against 4 x 256 x 128 = 131 072 for brute force (3.3 %). The audit's note (item 97, not measured) is that such a build is likely faster than even the uncounted learned build.

### 3.2 The same count on the GPU (arithmetic per frame; counts, not timings)

| pass | work per frame |
|---|---|
| exact | 131 072 plane tests, about 0.39 million multiply-adds |
| binned | 4 352 plane tests (about 13 000 multiply-adds), then 256 tiles x 4 words of AND and bit scan |
| network, hidden 32 | 256 x (32 x 6 + 128 x 32) = about 1.10 million multiply-adds, then the exact test of its candidates |
| oracle | 256 counts and the kept indices copied |

**Plain reading: the network does about 2.8 times the arithmetic of the exact pass and about 84 times that of the binned pass, and then still tests its candidates.** Exact tiled light culling on a GPU is cheap; there is no arithmetic to save. A hidden width under about 11 would match the exact pass's count; no width matches the binned pass.

What the count does not tell: on a GPU all four passes are one small upload (608 bytes), one dispatch and one barrier, and that fixed cost may dominate. Then every ratio sits near 1.00, and "near 1.00" is not "< 1". **Expected result: FAIL, or INCOMPLETE at the pre-check (room under 2 %).** The honest value of the run is a measured close of the live-network line for tiled lights, in a few minutes, before any training.

The `precheck` stage runs before `views` and `train` for that reason. It costs about 9 meshes x 108 views x 25 rounds x 4 units x 64 calls (an estimate of a few minutes, not measured).

### 3.3 The four failure sources

| source | idea 140 | idea 153 |
|---|---|---|
| model fits the data? | Its 7 inputs do not say where the light ball is on the image (the per-view offset moves the ball while the camera aims at the rig centre), so the network had to guess. | The ball's image position is an input (2 numbers): direction, distance and image position fix the pose (5 degrees of freedom). The output is still a sharp set boundary learned by one hidden layer of 32; the candidates are tested exactly, so an error is a hole, never a wrong light. Risk: still many holes or many candidates. Reported: holes, candidate share. |
| data dense and good? | 1024 training views per mesh. | 8192 training and 1024 calibration views per mesh, on the mesh's own far shells with seeded offsets (idea 106's draws, new seeds); labels are the exact lists, written by this idea's tool. Still thin for 5 dimensions (about 6 per axis). |
| inference format fast? | ONNX Runtime FP32 / FP16 / INT8, or AVX2 MLP, on the CPU. | FP32 compute shader, weights in one storage buffer, the tile part of layer 1 folded into a per-tile bias at load, logit threshold (no sigmoid), the candidate test and the list write in the same invocation, one dispatch for 256 tiles. Not done: FP16 weights, vec4 dot products, a narrower layer. |
| CPU inference for GPU work, hand-off included? | Yes: CPU inference, CPU list, upload. | None. The CPU builds the frame's camera data (34 planes, eye, offset, 6 view inputs: the same upload for every arm) and issues the dispatch. The lists never leave the GPU. No ONNX Runtime is linked. |

### 3.4 Network stages (rule section 14)

| stage | network rows, full run | device | seconds |
|---|---|---|---|
| `train` | 9 meshes x 3 seeds x 8192 views x 256 tiles x 20 epochs = 1.13 billion | GPU (torch, CUDA; loud error without it) | not measured; the `estimate` stage scales the quick run |
| `calibrate` | 9 x 3 x 1024 x 256 = 7.1 million | GPU, batches of 256 views; checked against the CPU forward on 32 views per network | not measured |
| `time` | 9 x 3 x 108 views x 256 tiles x (25 x 64 + 18 calls) = 1.21 billion | GPU compute shader | not measured |
| `verify` | 9 x 3 x 108 x 256 = 0.7 million | CPU (numpy): cheap, not live, used on the CPU as the check of the GPU path | seconds |

The `estimate` stage writes these rows and, in a full run, the seconds scaled from the quick run's measured stage seconds; a stage over 30 min ends the run INCOMPLETE. A full run needs a quick run that reached its `time` stage.

## 4. Design

### 4.1 Reuse (read only; nothing of another idea is edited)

- Idea 140's finished run of the same mode (`state.json`, pinned): idea 106's scene as recorded (lights, held-out cameras and offsets, rig centre, region radius, tier, cap rows, direction ids). 27 scene files pinned for the full run, 3 for the quick run.
- Idea 106's flow loaded by path for the shared statistics (`P`, `K`, `BAR`, `Z`, `G`); its core for the view draws, the file writers and the header and row checks.
- Compiled by path: idea 106's `x106_tiles.cpp`, `src/tools/PowerStatusWin.cpp`.
- Copied into the folder: idea 148's boundary planes and bit-set rule (`x153_lists.cpp`, scalar), idea 123's GL helpers (`x153_gl.*`, renamed), idea 140's threshold rule (`gpu_net_core.choose_logit_threshold`).

### 4.2 The tool `nosp_x153_gpu_light_lists` (`build-variants/x153`)

raylib is built at OpenGL 4.3 inside the tool's own build folder (as idea 123). Five shader files (`cpp/shaders/`), embedded at configure time:

- `common.glsl`: the buffers and the exact tile test (`precise`, the CPU reference's order of operations).
- `exact.comp`: one invocation per tile, every light tested.
- `binned.comp`: one work group of 256 invocations. Phase 1: 34 invocations each test all lights against one boundary plane and write two bit sets into shared memory. Barrier. Phase 2: each tile ANDs four sets and writes its list. One dispatch.
- `net.comp`: one invocation per tile: hidden layer, then per light a logit; a logit at or above the threshold makes the light a candidate, which is tested exactly and written.
- `oracle.comp`: copies the finished lists from a buffer.

Hand-off: `grid[2 t] = t * 128`, `grid[2 t + 1] = count`, `idx[slot + k]` = light index (uint32, increasing). Fixed slots; every arm writes the same format.

Timing: a sample is 64 calls then `glFinish` (wall, gated; GPU timer query, reported). The profile pass times 16 single calls per view and unit, each with its own `glFinish` (p50 / p95 / p99 per decision) and the CPU submission alone. Untimed per view and unit: the lists are read back once and compared with the exact pass's lists; exact against binned must be equal; GPU against the CPU reference is counted.

Modes: `--self-check`, `--mode label` (no window), `--mode time`. Exit 5 = no GL 4.3 context (BLOCKED).

### 4.3 The flow

`source`, `tool`, `precheck`, `estimate`, `views`, `train`, `calibrate`, `time`, `verify`, `score`, `summary` (see `scripts/run_flow.py`).

## 5. What is verified, what is not

Verified 2026-11-18:

- Tool self-check on the RTX 3080 (GL 4.3): the separable rule equals idea 106's per-tile test on 690 560 random pairs (CPU); on the GPU, over 817 152 pairs, the exact pass equals the CPU reference bit for bit (0 differing pairs), the binned and oracle passes equal the exact pass, the network pass equals the CPU forward (9 pairs within 0.001 of the threshold excused, none outside).
- 31 unit tests, among them: the Python exact lists equal idea 106's reference test; the trainer learns a made-up scene and is repeatable; the tool's label mode equals Python; a two-view smoke of the time mode writes the files the flow reads and its network lists match Python's forward.
- `python playground/_shared/integrity.py --static 153_tiled_lights_gpu_network`: OK.

Not verified (no run was allowed):

- No flow stage has executed. `precheck`, `estimate`, `views`, `train`, `calibrate`, `time`, `verify`, `score`, `summary` are untested end to end.
- No timing exists. The room in 3.2 is arithmetic, not a measurement.
- Training on CUDA has not run (the trainer ran on the CPU in a unit test only). The learning rate and batch size (0.002, 16 384) are not tuned.
- Whether the A/A control holds at GPU scale is unknown.

## 6. Open items (main session)

- Catalog entry (id 153, family culling, parent idea 140), lineage graph, `todo.md` and `queue.md` entries.
- The owner confirms the gate (section 2).
- Quick run, then full run. A rebuild of the tool needs a new `tool_sha256`.
